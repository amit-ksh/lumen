from contextlib import contextmanager

from alembic import command
from sqlalchemy import inspect

from tests.conftest import migration_config


@contextmanager
def legacy_input(env, monkeypatch):
    """Exercise the pre-admission producer in an owned isolated test schema."""
    with env.auth.engine.begin() as connection:
        command.downgrade(migration_config(connection), "0011_network_evaluation")
        assert not inspect(connection).has_table("retention_runs")
    with monkeypatch.context() as patch:
        patch.setattr("mediguard_api.ingestion.service.admit", lambda session, item: None)
        # The historical producer predates retention and cannot query its tables.
        patch.setattr("mediguard_api.sources.service.require_active_source", lambda *args: None)
        yield
    with env.auth.engine.begin() as connection:
        command.upgrade(migration_config(connection), "head")
        command.check(migration_config(connection))
