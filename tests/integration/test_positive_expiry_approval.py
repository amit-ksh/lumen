"""Approval commits audit, replay fences and detector grouping together."""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from threading import Barrier
from uuid import UUID, uuid4

import pytest
from mediguard_api.audit.models import AuditEvent
from mediguard_api.audit.service import (
    POSITIVE_EXPIRY_ACTION,
    POSITIVE_EXPIRY_RESOURCE,
    verify_chain,
)
from mediguard_api.db import transaction
from mediguard_api.detection.models import NetworkAlert, NetworkIncident
from mediguard_api.errors import ApiError
from mediguard_api.retention import positive_expiry
from mediguard_api.retention.investigation_recovery import retirement_evidence
from mediguard_api.retention.models import (
    PositiveEvidenceExpiry,
    PositiveEvidenceExpiryCase,
    PositiveEvidenceExpirySource,
)
from mediguard_api.retention.schemas import PositiveEvidenceApproval
from mediguard_contracts.fixture_catalog import reviewed_input
from pydantic import ValidationError
from sqlalchemy import event, select

from tests.integration.auth_support import mutation_headers, signin
from tests.integration.test_failure_windows import records
from tests.integration.test_ingestion import body, send
from tests.integration.test_investigation_reads import ALERTS, fetch
from tests.integration.test_investigation_recovery import (
    retired_failure_window as retired_failure_window,
)
from tests.integration.test_positive_evidence_review import path
from tests.integration.test_positive_evidence_timing import timing_case as timing_case
from tests.integration.test_positive_expiry_grouping import replay
from tests.integration.test_positive_expiry_storage import approval_scope as approval_scope
from tests.integration.test_retention_approval import authorized
from tests.integration.test_source_completion import complete
from tests.integration.test_source_sessions import register

pytestmark = pytest.mark.postgres


def intent(timing, **changes):
    return PositiveEvidenceApproval.model_validate(
        {
            "confirm_expiry": True,
            "operation_id": str(uuid4()),
            "policy_version": timing["policy_version"],
            "component_sha256": timing["component_sha256"],
            **changes,
        }
    )


def approve(sensor_env, source, request):
    with authorized(sensor_env) as context:
        return positive_expiry.approve(context, UUID(source["id"]), request, uuid4())


def test_exact_authorized_component_receipt_fences_every_source(approval_scope, sensor_env):
    env, values, _, retired = approval_scope
    source = {"id": str(values["review_source_id"])}
    old = fetch(env.client, path(source))["timing"]
    second = {"id": replay(sensor_env)}
    updated = fetch(env.client, path(source))
    assert updated["source_count"] == 2 and updated["timing"]["status"] == "age_not_reached"
    assert updated["timing"]["component_sha256"] != old["component_sha256"]
    with pytest.raises(ApiError) as early:
        approve(sensor_env, source, intent(updated["timing"]))
    assert early.value.status == 409

    env.clock.now = datetime.fromisoformat(updated["timing"]["eligible_at"])
    signin(env)
    exact = fetch(env.client, path(source))["timing"]
    with pytest.raises(ApiError) as stale:
        approve(sensor_env, source, intent(old))
    assert stale.value.code == "review_conflict"

    with transaction(env.engine) as session:
        original = retirement_evidence(session, env.scope.tenant_id)
        assert session.scalar(select(PositiveEvidenceExpiry.id)) is None
    approval = intent(exact)
    result = approve(sensor_env, source, approval)
    assert result.approved_at == result.eligible_at and result.source_count == 2
    assert (result.case_count, result.alert_count, result.approved_by) == (1, 1, env.ids["admin"])
    assert approve(sensor_env, source, approval) == result
    with pytest.raises(ApiError) as changed:
        approve(sensor_env, second, approval)
    assert changed.value.code == "operation_conflict"

    with authorized(sensor_env, write=False) as context:
        assert positive_expiry.receipt(context, approval.operation_id) == result
    audit = fetch(
        env.client,
        "/api/v1/audit-events",
        action=POSITIVE_EXPIRY_ACTION,
        resource_type=POSITIVE_EXPIRY_RESOURCE,
        resource_id=str(result.id),
    )["items"]
    assert len(audit) == 1 and audit[0]["actor_id"] == str(result.approved_by)
    assert len(audit[0]["metadata"]["positive_evidence_approval_sha256"]) == 64
    assert fetch(env.client, ALERTS, kind="network")["items"] == []
    assert fetch(env.client, "/api/v1/dashboard/summary")["alerts"]["network"] == "0"
    assert fetch(env.client, "/api/v1/events")["items"] == []
    for member in (source, second):
        response = send(sensor_env, body(member, records=records("failures")))
        assert response.status_code == 410 and response.json()["error"]["code"] == "source_expired"
        assert complete(sensor_env, member).status_code == 410
        assert env.client.get(path(member)).json()["error"]["code"] == "already_expired"
        candidate = fetch(env.client, f"/api/v1/retention-candidates/{member['id']}")
        assert candidate["reason"] == "already_expired"
        assert candidate["positive_expiry_id"] == str(result.id)
    descriptor, _ = reviewed_input("metadata-v1-failures")
    retried = register(
        sensor_env,
        fixture_id=descriptor.fixture_id,
        manifest_sha256=descriptor.manifest_sha256,
        content_sha256=descriptor.content_sha256,
    )
    assert retried.status_code == 410
    with transaction(env.engine) as session:
        tenant = env.scope.tenant_id
        assert (
            session.scalar(
                select(NetworkIncident.evidence_expiry_id).where(
                    NetworkIncident.tenant_id == tenant, NetworkIncident.id == retired
                )
            )
            == result.id
        )
        assert retirement_evidence(session, tenant) == original
        assert verify_chain(session, env.scope).valid

    for role in ("analyst", "viewer", "foreign"):
        signin(env, role, tenant="lab-b" if role == "foreign" else "lab-a")
        expected = 404 if role == "foreign" else 403
        for operation in (
            lambda: approve(sensor_env, source, approval),
            lambda: read_receipt(sensor_env, result.id),
        ):
            with pytest.raises(ApiError) as denied:
                operation()
            assert denied.value.status == expected


def read_receipt(sensor_env, identifier):
    with authorized(sensor_env, write=False) as context:
        return positive_expiry.receipt(context, identifier)


def test_approval_does_not_survive_failed_group_closure(approval_scope, sensor_env):
    env, values, _, _ = approval_scope
    source = {"id": str(values["review_source_id"])}
    review = fetch(env.client, path(source))
    request = intent(review["timing"])

    def fail(_conn, _cursor, statement, *_):
        if statement.startswith("UPDATE network_alerts SET evidence_expiry_id"):
            raise RuntimeError("Synthetic failure closing the alert group")

    event.listen(env.engine, "before_cursor_execute", fail)
    try:
        with pytest.raises(RuntimeError, match="Synthetic failure"):
            approve(sensor_env, source, request)
    finally:
        event.remove(env.engine, "before_cursor_execute", fail)

    with transaction(env.engine) as session:
        for model in (
            PositiveEvidenceExpiry,
            PositiveEvidenceExpiryCase,
            PositiveEvidenceExpirySource,
        ):
            assert session.scalar(select(model.tenant_id)) is None
        assert (
            session.scalar(
                select(AuditEvent.id).where(
                    AuditEvent.tenant_id == env.scope.tenant_id,
                    AuditEvent.action == POSITIVE_EXPIRY_ACTION,
                )
            )
            is None
        )
        assert session.scalar(select(NetworkAlert.evidence_expiry_id)) is None
        assert session.scalar(select(NetworkIncident.evidence_expiry_id)) is None
    assert fetch(env.client, path(source)) == review
    assert approve(sensor_env, source, request).source_count == 1


def test_competing_approvals_cannot_commit_overlapping_members(approval_scope, sensor_env):
    env, values, _, _ = approval_scope
    source = {"id": str(values["review_source_id"])}
    timing = fetch(env.client, path(source))["timing"]
    ready = Barrier(2)

    def submit(request):
        ready.wait(timeout=5)
        try:
            return approve(sensor_env, source, request).id
        except ApiError as error:
            return error.code

    requests = [intent(timing), intent(timing)]
    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = list(pool.map(submit, requests))
    assert outcomes.count("already_expired") == 1
    committed = next(x for x in outcomes if isinstance(x, UUID))
    assert committed in {request.operation_id for request in requests}
    with transaction(env.engine) as session:
        tenant = env.scope.tenant_id
        assert session.scalars(
            select(PositiveEvidenceExpiry.id).where(PositiveEvidenceExpiry.tenant_id == tenant)
        ).all() == [committed]
        assert session.scalars(
            select(PositiveEvidenceExpirySource.expiry_id).where(
                PositiveEvidenceExpirySource.tenant_id == tenant
            )
        ).all() == [committed]
        assert verify_chain(session, env.scope).valid


@pytest.mark.parametrize(
    "changes",
    [
        {"confirm_expiry": 1},
        {"confirm_expiry": "true"},
        {"confirm_expiry": False},
        {"policy_version": "1"},
        {"tenant_id": str(UUID(int=1))},
        {"component_sha256": "G" * 64},
    ],
)
def test_expiry_consent_contract_is_closed(changes):
    with pytest.raises(ValidationError):
        intent({"policy_version": 1, "component_sha256": "a" * 64}, **changes)


def test_positive_expiry_http_requires_exact_consent_and_scopes_receipts(
    approval_scope, sensor_env
):
    env, values, _, _ = approval_scope
    source = {"id": str(values["review_source_id"])}
    request = intent(fetch(env.client, path(source))["timing"])
    payload = request.model_dump(mode="json")
    route = path(source) + "/expiry"
    lookup = f"/api/v1/retention-positive-expiries/{request.operation_id}"
    headers = mutation_headers(signin(env))
    assert env.client.post(route, json=payload).status_code == 403
    assert (
        env.client.post(
            route, json=payload, headers={**headers, "Origin": "https://unapproved.invalid"}
        ).status_code
        == 403
    )
    for invalid in ({"confirm_expiry": False}, {"tenant_id": str(env.foreign_scope.tenant_id)}):
        assert env.client.post(route, json=payload | invalid, headers=headers).status_code == 422
    assert env.client.get(lookup).status_code == 404
    posted = env.client.post(route, headers=headers, json=payload)
    assert posted.status_code == 200, posted.text
    assert posted.headers["cache-control"] == "no-store"
    result = posted.json()
    assert result["id"] == str(request.operation_id)
    assert env.client.post(route, headers=headers, json=payload).json() == result
    recorded = env.client.get(lookup)
    assert recorded.status_code == 200 and recorded.headers["cache-control"] == "no-store"
    assert recorded.json() == result
    assert env.client.get(lookup + "?extra=1").status_code == 422
    assert env.client.post(route + "?extra=1", json=payload, headers=headers).status_code == 422
    candidate = fetch(env.client, f"/api/v1/retention-candidates/{source['id']}")
    assert (
        candidate["reason"] == "already_expired" and candidate["positive_expiry_id"] == result["id"]
    )

    signin(env, "viewer")
    assert env.client.get(lookup).status_code == 403
    assert (
        env.client.post(
            route, json=payload, headers=mutation_headers(signin(env, "analyst"))
        ).status_code
        == 403
    )
    foreign = mutation_headers(signin(env, "foreign", tenant="lab-b"))
    assert env.client.get(lookup).status_code == 404
    assert env.client.post(route, json=payload, headers=foreign).status_code == 404
