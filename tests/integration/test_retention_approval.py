"""PostgreSQL policy approval, fence transactions and failure recovery."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import timedelta
from threading import Barrier
from uuid import UUID, uuid4

import pytest
from mediguard_api.audit.models import AuditEvent
from mediguard_api.audit.reads import view
from mediguard_api.audit.service import verify_chain
from mediguard_api.auth.dependencies import AuthContext
from mediguard_api.auth.session_service import resolve_session
from mediguard_api.db import transaction
from mediguard_api.detection.models import RuleTask
from mediguard_api.errors import ApiError
from mediguard_api.ingestion.models import EvaluationJob
from mediguard_api.retention import service
from mediguard_api.retention.models import RetentionRun
from mediguard_api.retention.schemas import RetentionPolicyPatch, RetentionRunRequest
from sqlalchemy import event, select
from sqlalchemy.exc import OperationalError, SQLAlchemyError

from tests.integration.auth_support import signin
from tests.integration.test_ingestion import body, send
from tests.integration.test_retention_eligibility import (
    completed_reviewed_source,
)
from tests.integration.test_retention_eligibility import (
    mature_source as mature_source,
)
from tests.integration.test_retention_source_guards import domain_snapshot
from tests.integration.test_retention_storage import source_storage as source_storage

pytestmark = pytest.mark.postgres


@contextmanager
def authorized(env, *, write=True):
    runtime = env.auth.app.state.auth
    raw = env.auth.client.cookies.get(runtime.cookie_name)
    with transaction(env.auth.engine) as session:
        identity = resolve_session(session, runtime.proofs, raw, runtime.clock(), write=write)
        yield AuthContext(session, identity, runtime)


def policy(version, days, rationale="Approved synthetic data retention period"):
    return RetentionPolicyPatch(version=version, completed_source_days=days, rationale=rationale)


def request(source, *, operation=None, version=1):
    return RetentionRunRequest(
        operation_id=operation or uuid4(),
        policy_version=version,
        source_session_id=UUID(source["id"]),
    )


def approve(env, intent):
    with authorized(env) as context:
        return service.approve_run(context, intent, uuid4())


def records(env, action):
    with transaction(env.auth.engine) as session:
        rows = session.scalars(
            select(AuditEvent).where(
                AuditEvent.tenant_id == env.auth.scope.tenant_id, AuditEvent.action == action
            )
        ).all()
        assert verify_chain(session, env.auth.scope).valid
        return [view(row) for row in rows]


def test_policy_versions_noop_and_disable_are_approved_once(sensor_env):
    env = sensor_env
    with authorized(env) as context:
        assert service.update_policy(context, policy(0, None), uuid4()) is None
        enabled = service.update_policy(context, policy(0, 30), uuid4())
        assert enabled.version == 1 and enabled.approved_by == env.auth.ids["admin"]
    original = domain_snapshot(env)
    with authorized(env) as context:
        same = service.update_policy(
            context, policy(1, 30, "Different proposed rationale ignored"), uuid4()
        )
        assert same.version == 1 and same.rationale == enabled.rationale
    assert domain_snapshot(env) == original
    with pytest.raises(ApiError, match="version_conflict"):
        with authorized(env) as context:
            service.update_policy(context, policy(0, None), uuid4())
    with authorized(env) as context:
        disabled = service.update_policy(context, policy(1, None), uuid4())
        assert disabled.version == 2 and disabled.completed_source_days is None
    audits = records(env, "retention.policy_updated")
    assert len(audits) == 2
    assert all(
        row.resource_id == env.auth.scope.tenant_id and row.resource_type == "retention_policy"
        for row in audits
    )
    assert all(
        row.metadata.fields_changed == ("version", "completed_source_days") for row in audits
    )
    assert enabled.rationale not in audits[0].model_dump_json()


@pytest.mark.parametrize("who", ["analyst", "viewer", "foreign"])
def test_run_controls_require_current_owned_admin(mature_source, who):
    env, source, _ = mature_source
    signin(env.auth)
    intent = request(source)
    row = approve(env, intent)
    assert row.id == intent.operation_id
    signin(env.auth, who, tenant="lab-b" if who == "foreign" else "lab-a")
    before = domain_snapshot(env)
    for method in (
        lambda context: service.run_for_admin(context, row.id),
        lambda context: service.approve_run(context, intent, uuid4()),
    ):
        with pytest.raises(ApiError) as error, authorized(env) as context:
            method(context)
        expected = 404 if who == "foreign" else 403
        assert error.value.status == expected
    if who != "foreign":
        with pytest.raises(ApiError, match="forbidden"), authorized(env) as context:
            service.update_policy(context, policy(1, None), uuid4())
    assert domain_snapshot(env) == before


def test_run_and_audit_commit_together_then_reconcile_after_policy_disabled(mature_source):
    env, source, completion = mature_source
    signin(env.auth)
    intent = request(source)
    path = f"/api/v1/sensor/source-sessions/{source['id']}"
    headers = {"Authorization": "Bearer " + env.token}
    assert env.auth.client.get(path, headers=headers).status_code == 200
    request_id = uuid4()
    before = domain_snapshot(env)
    with authorized(env) as writer:
        row = service.approve_run(writer, intent, request_id)
        assert row.state == "pending" and row.version == 1 and row.phase == 0
        assert row.source_ready_at == row.fenced_at - timedelta(days=30)
        assert row.completion_id == UUID(completion["id"])
        with transaction(env.auth.engine) as observer:
            assert observer.get(RetentionRun, (env.auth.scope.tenant_id, row.id)) is None
            assert (
                observer.scalar(select(AuditEvent.id).where(AuditEvent.request_id == request_id))
                is None
            )
    after = domain_snapshot(env)
    changed = {name for name in before if before[name] != after[name]}
    assert changed == {"retention_runs", "audit_events", "audit_heads"}
    assert env.auth.client.get(path, headers=headers).status_code == 410
    assert (
        env.auth.client.get("/api/v1/events", params={"source_session_id": source["id"]}).json()[
            "items"
        ]
        == []
    )
    with authorized(env) as context:
        service.update_policy(context, policy(1, None), uuid4())
    with authorized(env, write=False) as reader:
        checked = service.run_for_admin(reader, intent.operation_id)
        assert checked.id == row.id and checked.policy_version == 1
    assert approve(env, intent).id == row.id
    with pytest.raises(ApiError, match="operation_conflict"):
        approve(env, request(source, operation=row.id, version=2))
    with pytest.raises(ApiError, match="retention_disabled"):
        approve(env, request(source, version=2))
    audits = records(env, "retention.started")
    assert len(audits) == 1 and audits[0].request_id == request_id
    assert audits[0].resource_id == row.id and audits[0].actor_id == env.auth.ids["admin"]
    assert audits[0].resource_type == "retention_run"
    audit_page = env.auth.client.get(
        "/api/v1/audit-events",
        params={"action": "retention.started", "resource_type": "retention_run"},
    )
    assert audit_page.status_code == 200
    assert audit_page.json()["items"] == [audits[0].model_dump(mode="json")]


@pytest.mark.parametrize("same_id", [True, False])
def test_concurrent_approvals_create_one_fence_and_audit(mature_source, same_id):
    env, source, _ = mature_source
    signin(env.auth)
    first = request(source)
    other = first if same_id else request(source)
    start = Barrier(2)

    def attempt(intent):
        start.wait(timeout=5)
        try:
            return approve(env, intent).id
        except ApiError as error:
            return error.code

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(attempt, (first, other), timeout=15))
    if same_id:
        assert results == [first.operation_id, first.operation_id]
    else:
        assert (
            "already_expired" in results
            and len(set(results) & {first.operation_id, other.operation_id}) == 1
        )
    assert len(records(env, "retention.started")) == 1


@pytest.mark.parametrize("target", ["job", "task"])
def test_approval_fails_bounded_when_an_independent_worker_holds_work_row(mature_source, target):
    env, source, _ = mature_source
    signin(env.auth)
    intent = request(source)
    model = EvaluationJob if target == "job" else RuleTask
    expected = domain_snapshot(env)
    with transaction(env.auth.engine) as worker:
        item = worker.scalar(
            select(model.id)
            .where(
                model.tenant_id == env.auth.scope.tenant_id,
                model.source_session_id == intent.source_session_id,
            )
            .limit(1)
            .with_for_update()
        )
        assert item is not None
        with pytest.raises(OperationalError) as error:
            approve(env, intent)
        assert error.value.orig.sqlstate == "55P03"
    assert domain_snapshot(env) == expected
    assert approve(env, intent).id == intent.operation_id


@pytest.mark.parametrize("target", ["policy", "run"])
def test_audit_write_failure_rolls_back_approval_and_visibility(mature_source, target):
    env, source, _ = mature_source
    signin(env.auth)
    before = domain_snapshot(env)

    def fail(_connection, _cursor, statement, *_args):
        if statement.lstrip().upper().startswith("INSERT INTO AUDIT_EVENTS"):
            raise SQLAlchemyError("synthetic audit failure")

    event.listen(env.auth.engine, "before_cursor_execute", fail)
    try:
        with (
            pytest.raises(SQLAlchemyError, match="synthetic audit failure"),
            authorized(env) as context,
        ):
            if target == "run":
                service.approve_run(context, request(source), uuid4())
            else:
                service.update_policy(context, policy(1, 31), uuid4())
    finally:
        event.remove(env.auth.engine, "before_cursor_execute", fail)
    assert domain_snapshot(env) == before
    assert len(env.auth.client.get("/api/v1/events").json()["items"]) == 1


def test_fresh_eligibility_rejects_after_receiving_duplicate_batch(mature_source):
    env, source, _ = mature_source
    signin(env.auth)
    replay = send(env, body(source))
    assert replay.status_code == 200 and replay.json()["duplicate_count"] == 1
    before = domain_snapshot(env)
    with pytest.raises(ApiError, match="too_recent"):
        approve(env, request(source))
    assert domain_snapshot(env) == before


def test_current_work_incomplete_prevents_fence_without_partial_writes(source_storage):
    env, source, _ = source_storage
    before = domain_snapshot(env)
    with pytest.raises(ApiError, match="work_incomplete"):
        approve(env, request(source))
    assert domain_snapshot(env) == before


def test_current_positive_evidence_pins_even_old_completed_source(sensor_env):
    env, source, _ = completed_reviewed_source(sensor_env, "failures")
    with authorized(env) as context:
        service.update_policy(context, policy(0, 30), uuid4())
    env.auth.clock.now += timedelta(days=30)
    signin(env.auth)
    before = domain_snapshot(env)
    with pytest.raises(ApiError, match="evidence_pinned"):
        approve(env, request(source))
    assert domain_snapshot(env) == before


def test_stale_policy_blocks_new_intent(mature_source):
    env, source, _ = mature_source
    signin(env.auth)
    with authorized(env) as context:
        service.update_policy(context, policy(1, 60), uuid4())
    before = domain_snapshot(env)
    with pytest.raises(ApiError, match="version_conflict"):
        approve(env, request(source))
    assert domain_snapshot(env) == before
