"""Administrator review of the complete retained positive-evidence component."""

from datetime import timedelta
from uuid import UUID, uuid4

import pytest
from mediguard_api.baselines.schemas import BaselinePublish
from mediguard_api.baselines.service import publish_baseline
from mediguard_api.db import transaction
from mediguard_api.detection.models import AlertMatch, IncidentAlert, RuleEvaluation
from mediguard_api.ingestion.models import NetworkEvent
from mediguard_contracts.fixture_catalog import reviewed_input
from sqlalchemy import and_, delete, select

from tests.integration.auth_support import mutation_headers, signin
from tests.integration.test_failure_windows import accept, drain, records
from tests.integration.test_ingestion import source_time
from tests.integration.test_investigation_erasure import close_case, reviewed_request
from tests.integration.test_investigation_expiry_review import set_days
from tests.integration.test_investigation_holds import change as change_hold
from tests.integration.test_investigation_holds import intent as hold_intent
from tests.integration.test_investigation_reads import ALERTS, INCIDENTS, fetch
from tests.integration.test_investigation_workflow import create, write
from tests.integration.test_retention_api import CANDIDATES
from tests.integration.test_retention_eligibility import completed_reviewed_source
from tests.integration.test_source_completion import complete
from tests.integration.test_source_sessions import register

pytestmark = pytest.mark.postgres


def path(source):
    return f"{CANDIDATES}/{source['id']}/positive-evidence"


def test_review_follows_shared_sources_and_typed_manual_hold(sensor_env):
    env, first, _ = completed_reviewed_source(sensor_env, "failures")
    fixture, _ = reviewed_input("metadata-v1-failures")
    response = register(
        env,
        fixture_id=fixture.fixture_id,
        manifest_sha256=fixture.manifest_sha256,
        content_sha256=fixture.content_sha256,
        simulation_run_id=str(uuid4()),
    )
    assert response.status_code == 200, response.text
    second = response.json()["source"]
    accept(env, second, records("failures"))
    assert drain(env)
    auth = env.auth
    info = signin(auth)
    headers = mutation_headers(info)
    alert = fetch(auth.client, ALERTS, kind="network")["items"][0]["id"]
    native = fetch(auth.client, INCIDENTS, kind="network")["items"][0]
    manual = create(env, info)["incident_id"]
    manual_path = f"{INCIDENTS}/{manual}"
    attached = write(
        env,
        info,
        manual_path + "/alerts",
        {
            "operation_id": str(uuid4()),
            "expected_version": 1,
            "alert_kind": "network",
            "alert_id": alert,
            "rationale": "Retain the reviewed synthetic evidence",
        },
        kind="manual",
    )
    assert attached.status_code == 200, attached.text
    version = attached.json()["resulting_version"]
    assert (
        change_hold(auth, headers, manual_path, hold_intent(case_version=version)).status_code
        == 200
    )

    period = auth.client.patch(
        "/api/v1/retention-policy",
        headers=headers,
        json={
            "version": 0,
            "positive_evidence_days": 1,
            "rationale": "Review the synthetic positive retention period",
        },
    )
    assert period.status_code == 200, period.text
    response = auth.client.get(path(first))
    assert response.status_code == 200, response.text
    assert response.headers["cache-control"] == "no-store"
    expected = {
        "tenant_id": str(auth.scope.tenant_id),
        "source_session_id": first["id"],
        "source_count": 2,
        "alert_count": 1,
        "network_investigation_count": 1,
        "unretired_network_count": 1,
        "attached_manual_count": 1,
        "held_network_count": 0,
        "held_manual_count": 1,
        "unfinalized_source_count": 1,
        "timing": {
            "status": "held",
            "policy_version": 1,
            "retention_days": 1,
            "age_basis_at": None,
            "eligible_at": None,
            "component_sha256": None,
        },
    }
    assert response.json() == expected
    assert fetch(auth.client, path(second)) == {**expected, "source_session_id": second["id"]}
    assert complete(env, second).status_code == 200
    assert drain(env)
    assert fetch(auth.client, path(first)) == {**expected, "unfinalized_source_count": 0}
    assert (
        change_hold(auth, headers, manual_path, hold_intent(False, 1, version)).status_code == 200
    )
    close_case(auth, headers, "manual", manual, version)
    close_case(auth, headers, "network", native["id"], native["version"])
    assert fetch(auth.client, path(first))["timing"]["status"] == "investigation_pending"
    assert set_days(auth, headers, 1, 1).status_code == 200
    auth.clock.now += timedelta(days=2)
    headers = mutation_headers(signin(auth))
    for kind, identifier in (("manual", manual), ("network", native["id"])):
        retired = auth.client.post(
            f"{INCIDENTS}/{identifier}/retention-expiry",
            params={"kind": kind},
            headers=headers,
            json=reviewed_request(auth, kind, identifier),
        )
        assert retired.status_code == 200, retired.text
    reviewed = fetch(auth.client, path(first))
    timing = reviewed.pop("timing")
    assert timing["status"] == "age_not_reached" and timing["policy_version"] == 2
    assert {**reviewed, "timing": expected["timing"]} == {
        **expected,
        "unfinalized_source_count": 0,
        "unretired_network_count": 0,
        "attached_manual_count": 0,
        "held_manual_count": 0,
    }

    policy = auth.client.patch(
        "/api/v1/retention-policy",
        headers=headers,
        json={
            "version": 2,
            "completed_source_days": 1,
            "rationale": "Review synthetic source retention after retirement",
        },
    )
    assert policy.status_code == 200, policy.text
    assert fetch(auth.client, f"{CANDIDATES}/{first['id']}")["reason"] == "evidence_pinned"
    denied = auth.client.post(
        "/api/v1/retention-runs",
        headers=headers,
        json={"operation_id": str(uuid4()), "source_session_id": first["id"], "policy_version": 3},
    )
    assert denied.status_code == 409, denied.text


def test_review_checks_administrator_and_owned_root_before_graph(sensor_env):
    env = sensor_env
    result = register(env)
    assert result.status_code == 200
    source = result.json()["source"]
    client = env.auth.client
    signin(env.auth)
    result = client.get(path(source))
    assert result.status_code == 200, result.text
    assert result.json()["source_count"] == 1
    assert result.json()["alert_count"] == 0
    assert result.json()["unfinalized_source_count"] == 1
    assert client.get(path(source), params={"tenant_id": str(uuid4())}).status_code == 422
    for role in ("analyst", "viewer"):
        signin(env.auth, role)
        assert client.get(path(source)).status_code == 403
    signin(env.auth, "foreign", tenant="lab-b")
    missing = client.get(path({"id": uuid4()}))
    foreign = client.get(path(source))
    assert missing.status_code == foreign.status_code == 404
    assert foreign.json()["error"]["code"] == missing.json()["error"]["code"]


@pytest.mark.parametrize("model", [AlertMatch, IncidentAlert])
def test_missing_positive_membership_refuses_partial_graph(sensor_env, model):
    env, source, _ = completed_reviewed_source(sensor_env, "failures")
    with transaction(env.auth.engine) as session:
        session.execute(delete(model).where(model.tenant_id == env.auth.scope.tenant_id))
    signin(env.auth)
    result = env.auth.client.get(path(source))
    assert result.status_code == 503, result.text
    assert result.json()["error"]["code"] == "retention_evidence_unavailable"


def test_review_crosses_distinct_alerts_in_the_same_automatic_group(sensor_env):
    env, first, _ = completed_reviewed_source(sensor_env, "failures")
    tenant = env.auth.scope.tenant_id
    with transaction(env.auth.engine) as session:
        device = session.scalar(
            select(NetworkEvent.device_id)
            .where(
                NetworkEvent.tenant_id == tenant,
                NetworkEvent.source_session_id == UUID(first["id"]),
            )
            .limit(1)
        )
        assert device is not None
        publish_baseline(
            session,
            env.auth.scope,
            env.auth.ids["admin"],
            device,
            UUID(env.segment["id"]),
            BaselinePublish(
                expected_version=2,
                peers=[],
                services=[{"transport": "tcp", "port": 443}],
                rationale="Fictional independent peer approval at the second source snapshot",
            ),
            source_time(first) - timedelta(milliseconds=500),
            uuid4(),
        )
    fixture, _ = reviewed_input("metadata-v1-failure-near-misses")
    response = register(
        env,
        fixture_id=fixture.fixture_id,
        manifest_sha256=fixture.manifest_sha256,
        content_sha256=fixture.content_sha256,
    )
    assert response.status_code == 200, response.text
    second = response.json()["source"]
    accept(env, second, records("failure-near-misses"))
    assert complete(env, second).status_code == 200
    assert drain(env)
    with transaction(env.auth.engine) as session:
        rows = session.execute(
            select(NetworkEvent.source_session_id, AlertMatch.alert_id)
            .select_from(AlertMatch)
            .join(
                RuleEvaluation,
                and_(
                    RuleEvaluation.tenant_id == tenant,
                    RuleEvaluation.id == AlertMatch.evaluation_id,
                ),
            )
            .join(
                NetworkEvent,
                and_(NetworkEvent.tenant_id == tenant, NetworkEvent.id == RuleEvaluation.event_id),
            )
            .where(AlertMatch.tenant_id == tenant)
        ).all()
    first_alerts = {alert for source, alert in rows if source == UUID(first["id"])}
    second_alerts = {alert for source, alert in rows if source == UUID(second["id"])}
    assert first_alerts and second_alerts and first_alerts.isdisjoint(second_alerts)
    signin(env.auth)
    graph = fetch(env.auth.client, path(first))
    assert graph["source_count"] == 2 and graph["alert_count"] == len(first_alerts | second_alerts)
    assert fetch(env.auth.client, path(second)) == {**graph, "source_session_id": second["id"]}


def test_review_rejects_component_larger_than_the_read_bound(sensor_env, monkeypatch):
    env, source, _ = completed_reviewed_source(sensor_env, "failures")
    signin(env.auth)
    monkeypatch.setattr("mediguard_api.retention.positive_evidence.POSITIVE_REVIEW_LIMIT", 2)
    reply = env.auth.client.get(path(source))
    assert reply.status_code == 503, reply.text
    assert reply.json()["error"]["code"] == "retention_evidence_scope_limit"
