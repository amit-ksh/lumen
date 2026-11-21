import secrets
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from mediguard_api.audit.service import verify_chain
from mediguard_api.auth.models import Role
from mediguard_api.auth.passwords import Passwords
from mediguard_api.db import transaction
from mediguard_api.demo.bundle import TENANT_ID, TENANT_SLUG, decode_bundle
from mediguard_api.demo.private_files import read_private
from mediguard_api.demo.service import seed_with_delivery
from mediguard_api.detection.gap_models import SensorGapAlert, SensorGapIncident
from mediguard_api.detection.models import NetworkAlert, NetworkIncident, RuleTask
from mediguard_api.detection.temporal_models import FailureWindowWitness
from mediguard_api.factory import create_app
from mediguard_api.ingestion.models import NetworkEvent
from mediguard_api.sensors.proofs import SensorProofs
from mediguard_api.sources.models import SourceCompletion, SourceSession
from mediguard_api.tenancy.repository import TenantScope
from sqlalchemy import func, select

from scripts.app_scenarios import prepare
from scripts.export_openapi import SchemaSettings

pytestmark = pytest.mark.postgres


@pytest.mark.parametrize("volume", [False, True])
@pytest.mark.parametrize("clock", ["fixed", "advancing"])
def test_owned_browser_scenarios_have_actual_rules_replay_evidence_and_visibility(
    pg_engine, tmp_path, clock, volume
):
    now = datetime.now(UTC) if clock == "advancing" else datetime(2026, 11, 6, 12, tzinfo=UTC)
    settings = SchemaSettings(
        app_env="test",
        database_url=None,
        session_secret=secrets.token_hex(32),
        sensor_token_pepper=secrets.token_hex(32),
        session_cookie_secure=False,
        api_allowed_hosts=["127.0.0.1"],
    )
    private = tmp_path / "private" / "scenario.json"
    proofs = SensorProofs(settings.sensor_token_pepper.get_secret_value())
    with transaction(pg_engine) as session:
        seed_with_delivery(
            session,
            private,
            proofs,
            Passwords(),
            secrets.token_hex(32),
            now - timedelta(seconds=181),
        )
    bundle = decode_bundle(read_private(private))
    app = create_app(settings, engine=pg_engine)
    if clock == "fixed":
        app.state.auth.clock = lambda: now
    result = prepare(app, pg_engine, bundle, volume=volume)
    assert (result.events, result.replayed, result.completed_sources) == (
        (18, 18, 3) if volume else (11, 11, 2)
    )
    assert result.worker_actions > 0
    assert set(result.authorities) == {"desktop", "mobile"}
    assert (
        len({account.password.get_secret_value() for account in result.authorities.values()}) == 2
    )
    assert all(
        account.password.get_secret_value() not in repr(result)
        for account in result.authorities.values()
    )
    with transaction(pg_engine) as session:
        for model, expected in [
            (NetworkEvent, 18 if volume else 11),
            (NetworkAlert, 8 if volume else 7),
            (NetworkIncident, 5),
            (SensorGapAlert, 1),
            (SensorGapIncident, 1),
            (SourceSession, 3 if volume else 2),
            (SourceCompletion, 3 if volume else 2),
            (FailureWindowWitness, 10),
        ]:
            assert (
                session.scalar(
                    select(func.count()).select_from(model).where(model.tenant_id == TENANT_ID)
                )
                == expected
            )
        assert list(
            session.execute(
                select(NetworkAlert.rule_id, func.count(), func.sum(NetworkAlert.match_count))
                .where(NetworkAlert.tenant_id == TENANT_ID)
                .group_by(NetworkAlert.rule_id)
                .order_by(NetworkAlert.rule_id)
            )
        ) == [
            ("NET-001", 2, 2),
            ("NET-002", 4, 5),
            ("NET-003", 1, 2),
            *([("NET-004", 1, 2)] if volume else []),
        ]
        assert list(
            session.scalars(
                select(NetworkEvent.stable_record_key)
                .join(
                    RuleTask,
                    (RuleTask.tenant_id == NetworkEvent.tenant_id)
                    & (RuleTask.event_id == NetworkEvent.id),
                )
                .where(
                    NetworkEvent.tenant_id == TENANT_ID,
                    RuleTask.tenant_id == TENANT_ID,
                    RuleTask.rule_id == "NET-004",
                )
                .order_by(NetworkEvent.stable_record_key)
            )
        ) == ([f"volume-{index:03d}" for index in range(1, 7)] if volume else [])
        assert verify_chain(session, TenantScope(TENANT_ID)).valid
    with TestClient(app, base_url="http://127.0.0.1") as client:
        for account in result.authorities.values():
            client.cookies.clear()
            login = client.post(
                "/api/v1/auth/login",
                headers={"Origin": settings.web_origin},
                json={
                    "tenant_slug": TENANT_SLUG,
                    "username": account.username,
                    "password": account.password.get_secret_value(),
                },
            )
            assert login.status_code == 200
            assert login.json()["user"]["role"] == "admin"
        for role in Role:
            client.cookies.clear()
            response = client.post(
                "/api/v1/auth/login",
                headers={"Origin": settings.web_origin},
                json={
                    "tenant_slug": TENANT_SLUG,
                    "username": role.value,
                    "password": bundle.passwords[role].get_secret_value(),
                },
            )
            assert response.status_code == 200
            summary = client.get("/api/v1/dashboard/summary")
            assert summary.status_code == 200
            value = summary.json()
            assert (
                value["events"]["retained"],
                value["alerts"]["total"],
                value["incidents"]["total"],
                value["sensors"]["stale_contact"],
            ) == (("18", "9", "6", "1") if volume else ("11", "8", "6", "1"))
            assert client.get("/api/v1/events").status_code == (403 if role is Role.VIEWER else 200)
    # The helper cannot prepare an unrelated/production app or an unowned engine.
    other = create_app(settings, engine=pg_engine)
    other.state.owns_engine = True
    with pytest.raises(ValueError, match="owned_application_test_required"):
        prepare(other, pg_engine, bundle)
