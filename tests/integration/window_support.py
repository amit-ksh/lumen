from contextlib import contextmanager

from alembic import command
from lumen_api.baselines.models import BaselineRevision
from lumen_api.detection import worker
from lumen_api.inventory.models import MappingRevision
from lumen_api.sources.models import SourceSession
from sqlalchemy import false, inspect, true
from sqlalchemy.orm import registry

from tests.conftest import legacy_columns, legacy_segment_reads, migration_config


@contextmanager
def legacy_input(env, monkeypatch):
    """Exercise the pre-admission producer in an owned isolated test schema."""
    with env.auth.engine.begin() as connection:
        command.downgrade(migration_config(connection), "0011_network_evaluation")
        assert not inspect(connection).has_table("retention_runs")

    class OriginalRevision:
        connection_byte_limit = None
        erasure_id = None
        domain_count = 0

        def __init__(self, **values):
            assert values.pop("connection_byte_limit", None) is None
            for name, value in values.items():
                setattr(self, name, value)

    class OriginalMappingRevision:
        pass

    class OriginalSourceSession:
        pcap_sha256 = None
        zeek_runtime_digest = None
        tap_packet_count = None
        tap_payload_bytes = None

        def __init__(self, **values):
            for name, value in values.items():
                setattr(self, name, value)

    original = registry()
    original.map_imperatively(
        OriginalRevision,
        BaselineRevision.__table__,
        exclude_properties=["connection_byte_limit", "erasure_id", "domain_count"],
    )
    original.map_imperatively(
        OriginalMappingRevision,
        MappingRevision.__table__,
        exclude_properties=["erasure_id"],
    )
    original.map_imperatively(
        OriginalSourceSession,
        SourceSession.__table__,
        exclude_properties=[
            "pcap_sha256",
            "zeek_runtime_digest",
            "tap_packet_count",
            "tap_payload_bytes",
        ],
    )
    with monkeypatch.context() as patch:
        legacy_segment_reads(patch)
        for module in ("sources.service", "sources.completion", "ingestion.service"):
            patch.setattr(f"lumen_api.{module}.SourceSession", OriginalSourceSession)
        patch.setattr("lumen_api.baselines.service.BaselineRevision", OriginalRevision)
        patch.setattr("lumen_api.inventory.service.MappingRevision", OriginalMappingRevision)
        patch.setattr("lumen_api.inventory.resolver.MappingRevision", OriginalMappingRevision)
        patch.setattr(
            "tests.integration.test_event_snapshots.MappingRevision", OriginalMappingRevision
        )
        patch.setattr("lumen_api.ingestion.service.admit", lambda session, item, clock: None)
        # The historical producer predates retention and cannot query its tables.
        patch.setattr("lumen_api.sources.service.require_active_source", lambda *args: None)
        patch.setattr("lumen_api.sources.service.require_configuration_window", lambda *args: None)
        # The tenant lifecycle column was added after this schema revision.
        patch.setattr("lumen_api.sensors.service.require_active", lambda *args: None)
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
            # Devices gained erasure_id at 0043, after this schema revision.
            with (
                legacy_columns(env.auth.engine, "devices", "erasure_id"),
                legacy_columns(env.auth.engine, "capture_segments", "updated_at"),
            ):
                yield
        finally:
            for statement in cached_statements:
                statement.cache_clear()
            original.dispose()
    with env.auth.engine.begin() as connection:
        command.upgrade(migration_config(connection), "head")
        command.check(migration_config(connection))
