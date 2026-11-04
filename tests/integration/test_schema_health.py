import pytest
from fastapi.testclient import TestClient
from mediguard_api.main import app
from mediguard_api.settings import Settings
from sqlalchemy import text
from sqlalchemy.engine import Engine

pytestmark = pytest.mark.postgres


def test_readiness_requires_current_schema_and_hides_revision_details(
    pg_engine: Engine,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        "mediguard_api.main.get_settings", lambda: Settings(_env_file=None, database_url=None)
    )
    with TestClient(app) as client:
        app.state.engine = pg_engine
        assert client.get("/health/ready").json() == {"status": "ok", "stage": "schema"}
        with pg_engine.begin() as connection:
            connection.execute(
                text("UPDATE alembic_version SET version_num = :revision"),
                {"revision": "unexpected-test-revision"},
            )
        response = client.get("/health/ready")
        assert response.status_code == 503
        assert response.json() == {"status": "not_ready", "stage": "schema"}
        assert "unexpected-test-revision" not in response.text
        assert client.get("/health/live").status_code == 200
