"""Schema-level tenant ownership and additive migration evidence."""

from uuid import uuid4

import pytest
from alembic import command
from mediguard_api.audit.models import AuditEvent, AuditHead
from mediguard_api.auth.models import User
from mediguard_api.db import transaction
from mediguard_api.saved_filters.models import SavedFilter
from mediguard_api.workspace.models import WorkspaceSettings
from sqlalchemy import inspect, select
from sqlalchemy.exc import DBAPIError

from tests.conftest import migration_config
from tests.integration.auth_support import mutation_headers, signin

pytestmark = pytest.mark.postgres


@pytest.mark.parametrize(
    "changes,code",
    [
        ({"version": 0}, "23514"),
        ({"version": -1}, "23514"),
        ({"schema_version": 2}, "23514"),
        ({"resource": "users"}, "23514"),
        ({"name": ""}, "23514"),
        ({"name": " x "}, "23514"),
        ({"name": "x" * 65}, "22001"),
        ({"name": "line\nbreak"}, "23514"),
        ({"name": "line\u0085break"}, "23514"),
        ({"name": "Cafe\u0301"}, "23514"),
        ({"filters": []}, "23514"),
        ({"filters": {"after": "cursor"}}, "23514"),
        ({"filters": {"origin_ip": "x" * 4096}}, "23514"),
        ({"resource": "alerts", "filters": {"status": "open"}}, "23514"),
        ({"resource": "incidents", "filters": {"origin_port": 443}}, "23514"),
        ({"owner_id": "foreign"}, "23503"),
        ({"owner_id": "missing"}, "23503"),
        ({"created_at": None}, "23502"),
    ],
)
def test_database_rejects_foreign_owner_or_unbounded_predicates(auth_env, changes, code):
    env = auth_env
    values = {
        "id": uuid4(),
        "tenant_id": env.scope.tenant_id,
        "owner_id": env.ids["analyst"],
        "name": "Fictional preference",
        "resource": "events",
        "schema_version": 1,
        "version": 1,
        "filters": {},
        "created_at": env.clock(),
        "updated_at": env.clock(),
        **changes,
    }
    if values["owner_id"] == "foreign":
        values["owner_id"] = env.ids["foreign"]
    if values["owner_id"] == "missing":
        values["owner_id"] = uuid4()
    with pytest.raises(DBAPIError) as failure, transaction(env.engine) as session:
        session.add(SavedFilter(**values))
        session.flush()
    assert failure.value.orig.sqlstate == code


def test_empty_0019_downgrade_and_prior_upgrade_preserve_actual_owned_data(auth_env):
    env = auth_env
    headers = mutation_headers(signin(env))
    response = env.client.patch(
        "/api/v1/settings",
        headers=headers,
        json={"version": 0, "display_label": "Fictional preserved workspace"},
    )
    assert response.status_code == 200
    models = [User, AuditEvent, AuditHead, WorkspaceSettings]

    def snapshot():
        with transaction(env.engine) as session:
            return {
                model.__tablename__: session.execute(
                    select(model.__table__)
                    .where(model.tenant_id == env.scope.tenant_id)
                    .order_by(*model.__table__.primary_key.columns)
                ).all()
                for model in models
            }

    before = snapshot()
    assert all(before.values())
    with env.engine.begin() as connection:
        command.downgrade(migration_config(connection), "0018_workspace_settings")
        assert "saved_filters" not in inspect(connection).get_table_names()
        assert (
            connection.scalar(select(WorkspaceSettings.display_label))
            == "Fictional preserved workspace"
        )
        command.upgrade(migration_config(connection), "head")
        command.check(migration_config(connection))
        assert not connection.execute(select(SavedFilter.id)).first()
    assert snapshot() == before
