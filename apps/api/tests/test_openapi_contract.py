import json

from fastapi import APIRouter
from mediguard_api.auth.dependencies import Authenticated
from mediguard_api.openapi import (
    PUBLIC_BROWSER_ROUTES,
    PUBLIC_REDIRECT_PATHS,
    mark_client_operations,
)

from scripts import export_openapi


def test_checked_schema_matches_current_factory_and_all_operations_classified() -> None:
    schema = json.loads(export_openapi.schema_bytes())
    assert export_openapi.TARGET.read_bytes() == export_openapi.schema_bytes()
    operations = [op for entry in schema["paths"].values() for op in entry.values()]
    assert len(operations) == 192
    assert sum(op["x-mediguard-client"]["browser"] for op in operations) == 180
    bundle = schema["paths"]["/api/v1/incidents/{incident_id}/evidence-bundle"]["get"]
    assert bundle["x-mediguard-client"] == {"browser": True, "csrf": False, "session": "none"}
    assert "requestBody" not in bundle
    assistance = schema["paths"]["/api/v1/incidents/{incident_id}/assistance"]["post"]
    assert assistance["x-mediguard-client"] == {
        "browser": True,
        "csrf": True,
        "session": "none",
    }
    assert "requestBody" not in assistance
    polled = schema["paths"]["/api/v1/incidents/{incident_id}/assistance"]["get"]
    assert polled["x-mediguard-client"] == {"browser": True, "csrf": False, "session": "none"}
    assert "requestBody" not in polled
    export = schema["paths"]["/api/v1/exports"]["post"]
    assert export["x-mediguard-client"] == {"browser": True, "csrf": True, "session": "none"}
    for path, entries in schema["paths"].items():
        for method, operation in entries.items():
            policy = operation["x-mediguard-client"]
            if (
                path.startswith(("/health/", "/api/v1/sensor/", "/api/v1/ingest/"))
                or path in PUBLIC_REDIRECT_PATHS
            ):
                assert policy == {"browser": False, "csrf": False, "session": "none"}
            else:
                assert policy["browser"]
                # Pre-session routes carry no cookie, so no CSRF token; they are Origin-checked.
                pre_session = (path, method.upper()) in PUBLIC_BROWSER_ROUTES
                assert policy["csrf"] == (method != "get" and not pre_session)
                assert (
                    "application/json"
                    in next(
                        response
                        for status, response in operation["responses"].items()
                        if status.startswith("2")
                    )["content"]
                )


def test_export_ignores_hostile_environment_and_never_constructs_engine(monkeypatch) -> None:
    before = export_openapi.schema_bytes()
    for key, value in {
        "APP_ENV": "production",
        "DATABASE_URL": "invalid-private-dsn",
        "AI_ENABLED": "true",
        "SESSION_SECRET": "invalid-private-key",  # pragma: allowlist secret -- invalid fixture
        "API_ALLOWED_HOSTS": "malformed-json",
        "WEB_ORIGIN": "invalid-origin",
    }.items():
        monkeypatch.setenv(key, value)

    def forbidden(*args):
        raise AssertionError("Schema export must not construct a DB engine")

    monkeypatch.setattr("mediguard_api.factory.database_engine", forbidden)
    monkeypatch.setattr(
        "pydantic_settings.sources.providers.dotenv.DotEnvSettingsSource._read_env_file", forbidden
    )
    after = export_openapi.schema_bytes()
    assert before == after
    for marker in (b"invalid-private-dsn", b"invalid-private-key", b"malformed-json"):
        assert marker not in after


def test_drift_check_is_read_only_and_fails_missing_or_stale_schema(tmp_path, monkeypatch, capsys):
    target = tmp_path / "openapi.json"
    monkeypatch.setattr(export_openapi, "TARGET", target)
    monkeypatch.setattr("sys.argv", ["export_openapi.py", "--check"])
    assert export_openapi.main() == 1 and not target.exists()
    target.write_bytes(b"{}")
    assert export_openapi.main() == 1 and target.read_bytes() == b"{}"
    target.write_bytes(export_openapi.schema_bytes())
    assert export_openapi.main() == 0
    assert "contract_drift" in capsys.readouterr().out


def test_new_anonymous_or_sensor_routes_do_not_become_browser_authority():
    router = APIRouter()

    @router.get("/api/v1/future-anonymous")
    def anonymous():
        return {}

    @router.get("/api/v1/future-cookie")
    def cookie(context: Authenticated):
        return {}

    mark_client_operations(router)
    assert router.routes[0].openapi_extra["x-mediguard-client"]["browser"] is False
    assert router.routes[1].openapi_extra["x-mediguard-client"]["browser"] is True


def test_gone_contract_covers_exact_source_and_retained_configuration_operations():
    schema = json.loads(export_openapi.schema_bytes())
    expected = {
        ("/api/v1/sensor/source-sessions", "post"),
        ("/api/v1/sensor/source-sessions/{source_id}", "get"),
        ("/api/v1/sensor/source-sessions/{source_id}/complete", "post"),
        ("/api/v1/sensor/source-sessions/{source_id}/completion", "get"),
        ("/api/v1/ingest/zeek/connections", "post"),
    }
    # Administrator-read operations that answer 410 once reviewed configuration content has
    # been erased (configuration_revision_erased / source_configuration_erased). They are not
    # machine-facing and are pinned separately so machine expiry stays source-bound only.
    configuration_erasure = {
        ("/api/v1/baselines/{baseline_id}/revisions/{revision_id}", "get"),
        ("/api/v1/devices/{device_id}/baseline", "get"),
        ("/api/v1/retention-configuration-approvals/{operation_id}/erasure", "get"),
        ("/api/v1/retention-configuration-approvals/{operation_id}/erasure", "post"),
        ("/api/v1/retention-configuration-revisions/{kind}/{revision_id}", "get"),
        ("/api/v1/retention-configuration-revisions/{kind}/{revision_id}/approval", "post"),
    }
    actual = {
        (path, method)
        for path, entries in schema["paths"].items()
        for method, operation in entries.items()
        if "410" in operation["responses"]
    }
    assert actual == expected | configuration_erasure
    assert all(
        schema["paths"][path][method]["x-mediguard-client"]["browser"]
        for path, method in configuration_erasure
    )
    assert not any(
        schema["paths"][path][method]["x-mediguard-client"]["browser"] for path, method in expected
    )
    for path, method in expected | configuration_erasure:
        response = schema["paths"][path][method]["responses"]["410"]
        assert response["content"]["application/json"]["schema"] == {
            "$ref": "#/components/schemas/ErrorEnvelope"
        }
