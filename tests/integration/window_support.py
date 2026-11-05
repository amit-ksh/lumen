from contextlib import contextmanager

from alembic import command

from tests.conftest import migration_config


@contextmanager
def legacy_input(env, monkeypatch):
    """Exercise the pre-admission producer in an owned isolated test schema."""
    with env.auth.engine.begin() as connection:
        command.downgrade(migration_config(connection), "0011_network_evaluation")
    with monkeypatch.context() as patch:
        patch.setattr("mediguard_api.ingestion.service.admit", lambda session, item: None)
        yield
    with env.auth.engine.begin() as connection:
        command.upgrade(migration_config(connection), "head")
        command.check(migration_config(connection))
