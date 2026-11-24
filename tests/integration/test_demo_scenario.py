"""Demo scenario seed against the real API on PostgreSQL: idempotent, tenant-safe, synthetic."""

import pytest
from fastapi.testclient import TestClient
from mediguard_api.db import transaction
from sqlalchemy import text

from scripts import demo_scenario
from scripts.demo_scenario import Context, Effects, SecondTenant, run_scenario
from tests.integration.auth_support import ORIGIN, mutation_headers

pytestmark = pytest.mark.postgres

OWNED = (
    "devices",
    "device_mappings",
    "baseline_revisions",
    "baseline_domains",
    "dns_observations",
    "passive_identity_observations",
    "device_hardware_bindings",
    "signal_alerts",
    "signal_incidents",
    "manual_incidents",
    "import_batches",
    "binding_suggestions",
)


def counts(env, tenant_id) -> dict[str, int]:
    with transaction(env.auth.engine) as session:
        return {
            table: session.scalar(
                text(f"SELECT count(*) FROM {table} WHERE tenant_id = :t"), {"t": tenant_id}
            )
            for table in OWNED
        }


def lab(env) -> None:
    """Minimal stand-in for the original seed: two devices with static identities."""
    headers = mutation_headers(env.info)
    for tag, address in (("DEV-PM-01", "192.0.2.11"), ("DEV-IP-01", "192.0.2.12")):
        device = env.auth.client.post(
            "/api/v1/devices",
            headers=headers,
            json={"asset_tag": tag, "name": "Fictional " + tag, "profile": "other"},
        )
        assert device.status_code == 201, device.text
        mapping = env.auth.client.post(
            "/api/v1/device-mappings",
            headers=headers,
            json={
                "device_id": device.json()["id"],
                "capture_segment_id": env.segment["id"],
                "address": address,
                "identity_confidence": "high",
                "rationale": "Fictional static identity for the scenario test",
            },
        )
        assert mapping.status_code == 201, mapping.text


class Recorder:
    def __init__(self) -> None:
        self.tick = 0.0
        self.calls: list[str] = []

    def effects(self) -> Effects:
        def clock() -> float:
            self.tick += 100.0  # every wait is already over; no real sleeping
            return self.tick

        def forward(fixture: str) -> str:
            self.calls.append("forward:" + fixture)
            return "complete"

        return Effects(
            forward_net=forward,
            drain_worker=lambda: self.calls.append("drain"),
            onboard_tenant=lambda slug, name: (
                self.calls.append("onboard:" + slug) or "already_onboarded"
            ),
            anchor=lambda: ("skipped", "no store in this test"),
            sleep=lambda seconds: None,
            now=clock,
        )


def context(env, recorder: Recorder) -> Context:
    app = env.auth.app
    return Context(
        origin=ORIGIN,
        tenant="lab-a",
        passwords={"admin": env.auth.passphrase, "analyst": env.auth.passphrase},
        sensor_token=env.token,
        make_client=lambda: TestClient(app),
        effects=recorder.effects(),
        second=SecondTenant(
            "lab-b", "Fictional isolation lab", lambda: ("foreign", env.auth.passphrase)
        ),
        segment_slug=env.segment["slug"],
        sensor_slug=env.sensor["slug"],
        expected_rules=("DNS-001", "ID-001", "ID-002"),
    )


def test_scenario_is_idempotent_and_never_touches_the_other_tenant(sensor_env):
    env = sensor_env
    lab(env)
    foreign = env.auth.foreign_scope.tenant_id
    before_foreign = counts(env, foreign)
    recorder = Recorder()

    first, missing = run_scenario(context(env, recorder))
    assert missing == []
    by_name = {item.name: item.status for item in first}
    assert by_name["dns fixtures"] == "done"
    assert by_name["identity fixtures"] == "done"
    assert by_name["cmms/nac import"] == "done"
    assert by_name["investigation"] == "done"
    assert by_name["second tenant"] == "unchanged"  # already onboarded in this test
    assert by_name["audit anchor"] == "skipped"

    own = counts(env, env.auth.scope.tenant_id)
    assert own["signal_alerts"] >= 3 and own["dns_observations"] == 7
    assert own["passive_identity_observations"] == 4 and own["manual_incidents"] == 1
    assert own["binding_suggestions"] == 1 and own["device_hardware_bindings"] == 1

    second, missing_again = run_scenario(context(env, recorder))
    assert missing_again == []
    assert [item.status for item in second if item.name != "audit anchor"] == ["unchanged"] * (
        len(second) - 1
    )
    assert counts(env, env.auth.scope.tenant_id) == own

    # The first tenant's run never wrote anything into the second tenant.
    assert counts(env, foreign) == before_foreign == dict.fromkeys(OWNED, 0)


def test_the_scenario_is_labelled_synthetic():
    assert "Synthetic" in demo_scenario.SCENARIO_NOTICE
    assert "not findings" in demo_scenario.SCENARIO_NOTICE
