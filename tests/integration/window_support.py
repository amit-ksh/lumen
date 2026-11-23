from contextlib import contextmanager

from alembic import command
from mediguard_api.baselines.models import BaselineRevision
from mediguard_api.detection import worker
from mediguard_api.inventory.models import MappingRevision
from sqlalchemy import false, inspect, true
from sqlalchemy.orm import registry

from tests.conftest import migration_config


@contextmanager
def legacy_input(env, monkeypatch):
    """Exercise the pre-admission producer in an owned isolated test schema."""
    with env.auth.engine.begin() as connection:
        command.downgrade(migration_config(connection), "0011_network_evaluation")
        assert not inspect(connection).has_table("retention_runs")

    class OriginalRevision:
        connection_byte_limit = None
        erasure_id = None

        def __init__(self, **values):
            assert values.pop("connection_byte_limit", None) is None
            for name, value in values.items():
                setattr(self, name, value)

    class OriginalMappingRevision:
        pass

    original = registry()
    original.map_imperatively(
        OriginalRevision,
        BaselineRevision.__table__,
        exclude_properties=["connection_byte_limit", "erasure_id"],
    )
    original.map_imperatively(
        OriginalMappingRevision,
        MappingRevision.__table__,
        exclude_properties=["erasure_id"],
    )
    with monkeypatch.context() as patch:
        patch.setattr("mediguard_api.baselines.service.BaselineRevision", OriginalRevision)
        patch.setattr("mediguard_api.inventory.service.MappingRevision", OriginalMappingRevision)
        patch.setattr("mediguard_api.inventory.resolver.MappingRevision", OriginalMappingRevision)
        patch.setattr(
            "tests.integration.test_event_snapshots.MappingRevision", OriginalMappingRevision
        )
        patch.setattr("mediguard_api.ingestion.service.admit", lambda session, item, clock: None)
        # The historical producer predates retention and cannot query its tables.
        patch.setattr("mediguard_api.sources.service.require_active_source", lambda *args: None)
        patch.setattr(
            "mediguard_api.sources.service.require_configuration_window", lambda *args: None
        )
        patch.setattr(worker, "source_is_active", lambda *_: true())
        patch.setattr(worker, "volume_configured", lambda: false())
        cached_statements = (
            worker._available_statement,
            worker._claim_statement,
            worker._candidate_statement,
        )
        for statement in cached_statements:
            statement.cache_clear()
        try:
            yield
        finally:
            for statement in cached_statements:
                statement.cache_clear()
            original.dispose()
    with env.auth.engine.begin() as connection:
        command.upgrade(migration_config(connection), "head")
        command.check(migration_config(connection))
