"""Real completed-source, coverage, evidence and clock eligibility checks."""

import json
from datetime import UTC, datetime, timedelta, timezone
from time import perf_counter
from uuid import UUID, uuid4

import pytest
from alembic import command
from mediguard_api.db import transaction
from mediguard_api.detection.models import (
    AlertMatch,
    NetworkIncident,
    RuleDefinition,
    RuleEvaluation,
    RuleTask,
)
from mediguard_api.detection.temporal_models import (
    FailureWindowAnchor,
    FailureWindowSnapshot,
    FailureWindowWitness,
    SourceWindowClock,
    WindowAdmission,
)
from mediguard_api.detection.worker import run_one
from mediguard_api.errors import ApiError
from mediguard_api.ingestion.models import EvaluationJob, IngestBatch, IngestResult, NetworkEvent
from mediguard_api.retention.eligibility import current_policy, source_eligibility
from mediguard_api.retention.models import RetentionPolicyRevision, RetentionRun
from mediguard_api.sources.models import SourceCompletion
from mediguard_contracts.fixture_catalog import approved_fixtures
from sqlalchemy import delete, func, inspect, select, update

from tests.conftest import migration_config
from tests.integration.test_detection_worker import drain, publish
from tests.integration.test_event_snapshots import configuration
from tests.integration.test_failure_windows import accept, records
from tests.integration.test_failure_windows import drain as drain_windows
from tests.integration.test_failure_windows import prepare as prepare_windows
from tests.integration.test_ingestion import body, send, source_time
from tests.integration.test_investigation_workflow import create as create_manual
from tests.integration.test_investigation_workflow import write as human_write
from tests.integration.test_retention_source_guards import domain_snapshot, mark_expired
from tests.integration.test_retention_storage import policy_values, run_values
from tests.integration.test_retention_storage import source_storage as source_storage
from tests.integration.test_source_completion import complete
from tests.integration.test_source_sessions import register

pytestmark = pytest.mark.postgres


@pytest.fixture
def mature_source(source_storage):
    env, source, completion = source_storage
    assert drain(env)
    env.auth.clock.now += timedelta(days=30)
    return source_storage


def decision(fixture, *, now=None, scope=None, source_id=None):
    env, source, completion = fixture
    with transaction(env.auth.engine) as session:
        return source_eligibility(
            session,
            scope or env.auth.scope,
            source_id or UUID(source["id"]),
            now or env.auth.clock(),
        )


def test_exact_server_age_boundary_and_read_only_result(mature_source):
    env, source, completion = mature_source
    before = domain_snapshot(env)
    early = decision(mature_source, now=env.auth.clock() - timedelta(microseconds=1))
    assert early.reason == "too_recent" and early.eligible_after == env.auth.clock()
    exact = decision(mature_source)
    assert exact.reason == "eligible" and exact.policy_version == 1
    assert exact.completion_id == UUID(completion["id"])
    assert exact.source_ready_at + timedelta(days=30) == exact.eligible_after
    assert exact.source_ready_at != datetime.fromisoformat(source["synthetic_end_at"])
    assert domain_snapshot(env) == before


@pytest.mark.parametrize("days", [None, 1, 60])
def test_latest_owned_policy_controls_future_eligibility(mature_source, days):
    env, source, completion = mature_source
    with transaction(env.auth.engine) as session:
        session.add(
            RetentionPolicyRevision(
                **policy_values(
                    env.auth, version=2, completed_source_days=days, approved_at=env.auth.clock()
                )
            )
        )
    result = decision(mature_source)
    assert result.policy_version == 2
    assert result.reason == (
        "disabled" if days is None else "eligible" if days == 1 else "too_recent"
    )


def test_missing_policy_is_disabled_without_writes(sensor_env):
    source = register(sensor_env).json()["source"]
    fixture = sensor_env, source, None
    before = domain_snapshot(sensor_env)
    result = decision(fixture)
    assert result.reason == "disabled" and result.policy_version == 0
    assert result.source_ready_at is result.eligible_after is None
    assert domain_snapshot(sensor_env) == before


def test_incomplete_source_is_not_an_empty_eligible_graph(sensor_env):
    source = register(sensor_env).json()["source"]
    with transaction(sensor_env.auth.engine) as session:
        session.add(RetentionPolicyRevision(**policy_values(sensor_env.auth)))
    assert decision((sensor_env, source, None)).reason == "source_incomplete"


@pytest.mark.parametrize("state", ["pending", "failed", "done"])
def test_persisted_fence_stays_expired_after_policy_disable(source_storage, state):
    env, source, completion = source_storage
    mark_expired(source_storage, state)
    with transaction(env.auth.engine) as session:
        session.add(
            RetentionPolicyRevision(
                **policy_values(env.auth, version=2, completed_source_days=None)
            )
        )
    assert decision(source_storage).reason == "already_expired"


@pytest.mark.parametrize("missing", [False, True])
def test_foreign_and_missing_source_share_not_found(mature_source, missing):
    env, source, completion = mature_source
    with pytest.raises(ApiError) as error:
        decision(
            mature_source,
            scope=env.auth.foreign_scope if not missing else None,
            source_id=uuid4() if missing else None,
        )
    assert error.value.status == 404 and error.value.code == "not_found"


def test_foreign_policy_cannot_override_owned_period(mature_source):
    env, source, completion = mature_source
    with transaction(env.auth.engine) as session:
        values = policy_values(
            env.auth,
            tenant_id=env.auth.foreign_scope.tenant_id,
            approved_by=env.auth.ids["foreign"],
            version=99,
            completed_source_days=3650,
        )
        session.add(RetentionPolicyRevision(**values))
        assert current_policy(session, env.auth.scope).version == 1
    assert decision(mature_source).reason == "eligible"


@pytest.mark.parametrize("state", ["pending", "leased", "failed"])
@pytest.mark.parametrize("queue", ["job", "NET-001", "NET-002", "NET-003"])
def test_finalized_window_does_not_hide_unfinished_work(mature_source, state, queue):
    env, source, completion = mature_source
    with transaction(env.auth.engine) as session:
        if queue == "job":
            item = session.scalar(
                select(EvaluationJob).where(
                    EvaluationJob.tenant_id == env.auth.scope.tenant_id,
                    EvaluationJob.source_session_id == UUID(source["id"]),
                    EvaluationJob.kind == "event_ingested",
                )
            )
        else:
            item = session.scalar(
                select(RuleTask).where(
                    RuleTask.tenant_id == env.auth.scope.tenant_id,
                    RuleTask.source_session_id == UUID(source["id"]),
                    RuleTask.kind == "event",
                    RuleTask.rule_id == queue,
                )
            )
        item.state, item.finished_at = state, None
        item.error_code = "evaluation_failed" if state == "failed" else None
        item.lease_token = uuid4() if state == "leased" else None
        item.lease_until = env.auth.clock() + timedelta(seconds=30) if state == "leased" else None
        item.attempts = 1
    assert decision(mature_source).reason == "work_incomplete"


@pytest.mark.parametrize("missing", ["jobs", "tasks", "evaluation", "admission", "finalization"])
def test_missing_coverage_never_passes_vacuously(mature_source, missing):
    env, source, completion = mature_source
    with transaction(env.auth.engine) as session:
        if missing in {"jobs", "tasks", "evaluation"}:
            session.execute(
                delete(RuleEvaluation).where(RuleEvaluation.tenant_id == env.auth.scope.tenant_id)
            )
        if missing in {"jobs", "tasks"}:
            session.execute(delete(RuleTask).where(RuleTask.tenant_id == env.auth.scope.tenant_id))
        if missing == "jobs":
            session.execute(
                delete(EvaluationJob).where(EvaluationJob.tenant_id == env.auth.scope.tenant_id)
            )
        if missing == "admission":
            session.execute(
                delete(WindowAdmission).where(WindowAdmission.tenant_id == env.auth.scope.tenant_id)
            )
        if missing == "finalization":
            session.execute(
                update(SourceWindowClock)
                .where(SourceWindowClock.tenant_id == env.auth.scope.tenant_id)
                .values(completion_id=None, finalized_at=None)
            )
    assert decision(mature_source).reason == "work_incomplete"


@pytest.mark.parametrize("change", ["receipt", "record", "watermark", "maximum", "rule_spec"])
def test_inconsistent_retained_facts_are_unavailable(mature_source, change):
    env, source, completion = mature_source
    with transaction(env.auth.engine) as session:
        if change == "receipt":
            session.execute(
                update(SourceCompletion)
                .where(SourceCompletion.tenant_id == env.auth.scope.tenant_id)
                .values(facts_sha256="1" * 64)
            )
        elif change == "record":
            session.execute(
                update(NetworkEvent)
                .where(NetworkEvent.tenant_id == env.auth.scope.tenant_id)
                .values(record_hash="1" * 64)
            )
        elif change == "rule_spec":
            session.execute(
                update(RuleDefinition)
                .where(RuleDefinition.rule_id == "NET-001")
                .values(spec_json="{}")
            )
        else:
            clock = session.get(SourceWindowClock, (env.auth.scope.tenant_id, UUID(source["id"])))
            if change == "watermark":
                clock.watermark_at -= timedelta(microseconds=1)
            else:
                clock.max_observed_at += timedelta(microseconds=1)
    with pytest.raises(ApiError) as error:
        decision(mature_source)
    assert error.value.status == 503 and error.value.code == "retention_source_unavailable"
    assert env.token not in str(error.value)


def test_recent_terminal_work_restarts_server_age(source_storage):
    env, source, completion = source_storage
    original = env.auth.clock()
    env.auth.clock.now += timedelta(days=1)
    assert drain(env)
    env.auth.clock.now = original + timedelta(days=30)
    result = decision(source_storage)
    assert result.reason == "too_recent" and result.source_ready_at == original + timedelta(days=1)
    assert result.eligible_after == original + timedelta(days=31)


def test_new_duplicate_batch_receive_time_restarts_age(mature_source):
    env, source, completion = mature_source
    later = env.auth.clock()
    ack = send(env, body(source)).json()
    assert ack["duplicate_count"] == 1 and ack["accepted_count"] == 0
    result = decision(mature_source)
    assert result.reason == "too_recent" and result.source_ready_at == later
    assert result.eligible_after == later + timedelta(days=30)


@pytest.mark.parametrize("field", ["batch", "job", "task", "evaluation", "admission", "policy"])
def test_future_server_fact_blocks_expiry(mature_source, field):
    env, source, completion = mature_source
    future = env.auth.clock() + timedelta(microseconds=1)
    models = {
        "batch": (IngestBatch, "received_at"),
        "job": (EvaluationJob, "finished_at"),
        "task": (RuleTask, "finished_at"),
        "evaluation": (RuleEvaluation, "evaluated_at"),
        "admission": (WindowAdmission, "admitted_at"),
        "policy": (RetentionPolicyRevision, "approved_at"),
    }
    model, attribute = models[field]
    with transaction(env.auth.engine) as session:
        session.execute(
            update(model)
            .where(model.tenant_id == env.auth.scope.tenant_id)
            .values(**{attribute: future})
        )
    with pytest.raises(ApiError) as error:
        decision(mature_source)
    assert error.value.status == 503 and error.value.code == "clock_not_ready"


def test_naive_server_clock_fails_and_equivalent_timezone_is_exact(mature_source):
    env, source, completion = mature_source
    with pytest.raises(ApiError, match="clock_not_ready"):
        decision(mature_source, now=env.auth.clock().replace(tzinfo=None))
    assert decision(
        mature_source, now=env.auth.clock().astimezone(timezone(timedelta(hours=5, minutes=30)))
    ) == decision(mature_source)


def test_missing_batch_history_is_unavailable(mature_source):
    env, source, completion = mature_source
    with transaction(env.auth.engine) as session:
        session.execute(
            delete(IngestResult).where(IngestResult.tenant_id == env.auth.scope.tenant_id)
        )
        session.execute(
            delete(IngestBatch).where(IngestBatch.tenant_id == env.auth.scope.tenant_id)
        )
    with pytest.raises(ApiError, match="retention_source_unavailable"):
        decision(mature_source)


def test_source_indexes_upgrade_rollback_preserves_expiry_and_all_rows(source_storage):
    env, source, completion = source_storage
    with transaction(env.auth.engine) as session:
        session.add(RetentionRun(**run_values(source_storage)))
    before = domain_snapshot(env)
    expected = {
        "ingest_batches": "ix_batches_source_received",
        "ingest_results": "ix_results_source",
        "evaluation_jobs": "ix_jobs_source",
        "failure_window_snapshots": "ix_failure_snapshots_source",
        "failure_window_witnesses": "ix_failure_witnesses_source",
    }
    with env.auth.engine.begin() as connection:
        for table, name in expected.items():
            indexes = {item["name"]: item for item in inspect(connection).get_indexes(table)}
            assert indexes[name]["column_names"][:2] == ["tenant_id", "source_session_id"]
        command.downgrade(migration_config(connection), "0021_retention_state")
        for table, name in expected.items():
            assert name not in {item["name"] for item in inspect(connection).get_indexes(table)}
        command.upgrade(migration_config(connection), "head")
        command.check(migration_config(connection))
    assert domain_snapshot(env) == before


def completed_reviewed_source(env, name):
    source = prepare_windows(env, name)
    accept(env, source, records(name))
    response = complete(env, source)
    assert response.status_code == 200
    assert drain_windows(env)
    return env, source, response.json()


@pytest.mark.parametrize("human", ["open", "resolved", "manual", "manual_resolved"])
def test_positive_anchor_witness_evidence_stays_pinned_through_human_lifecycle(sensor_env, human):
    env = sensor_env
    fixture = completed_reviewed_source(env, "failures")
    with transaction(env.auth.engine) as session:
        session.add(RetentionPolicyRevision(**policy_values(env.auth)))
        assert session.scalar(select(func.count()).select_from(FailureWindowSnapshot)) == 2
        assert session.scalar(select(func.count()).select_from(FailureWindowWitness)) == 10
        incident = session.scalar(
            select(NetworkIncident).where(NetworkIncident.tenant_id == env.auth.scope.tenant_id)
        )
        identifier = str(incident.id)
        alert_id = str(
            session.scalar(
                select(AlertMatch.alert_id)
                .where(AlertMatch.tenant_id == env.auth.scope.tenant_id)
                .limit(1)
            )
        )
    version, kind = 1, "network"
    if human.startswith("manual"):
        identifier = create_manual(env, env.info)["incident_id"]
        result = human_write(
            env,
            env.info,
            "/api/v1/incidents/" + identifier + "/alerts",
            {
                "operation_id": str(uuid4()),
                "expected_version": 1,
                "rationale": "Reviewed synthetic evidence association",
                "alert_kind": "network",
                "alert_id": alert_id,
            },
            kind="manual",
        )
        assert result.status_code == 200, result.text
        version, kind = result.json()["resulting_version"], "manual"
    if human in {"resolved", "manual_resolved"}:
        response = human_write(
            env,
            env.info,
            "/api/v1/incidents/" + identifier + "/status",
            {
                "operation_id": str(uuid4()),
                "expected_version": version,
                "status": "resolved",
                "rationale": "Human completes review of synthetic evidence",
            },
            kind=kind,
            method="PATCH",
        )
        assert response.status_code == 200, response.text
    env.auth.clock.now += timedelta(days=30)
    before = domain_snapshot(env)
    assert decision(fixture).reason == "evidence_pinned"
    assert domain_snapshot(env) == before


def test_unlinked_matched_evaluation_alone_pins_source(sensor_env):
    env = sensor_env
    fixture = completed_reviewed_source(env, "new-peer")
    with transaction(env.auth.engine) as session:
        session.add(RetentionPolicyRevision(**policy_values(env.auth)))
        session.execute(delete(AlertMatch).where(AlertMatch.tenant_id == env.auth.scope.tenant_id))
        assert (
            session.scalar(
                select(func.count())
                .select_from(RuleEvaluation)
                .where(RuleEvaluation.outcome == "matched")
            )
            == 1
        )
        assert session.scalar(select(func.count()).select_from(FailureWindowSnapshot)) == 0
        assert session.scalar(select(func.count()).select_from(FailureWindowWitness)) == 0
        assert session.scalar(select(func.count()).select_from(FailureWindowAnchor)) == 0
    env.auth.clock.now += timedelta(days=30)
    assert decision(fixture).reason == "evidence_pinned"


def test_positive_work_for_another_source_does_not_pin_old_source(mature_source):
    env, source, completion = mature_source
    other = completed_reviewed_source(env, "new-peer")
    assert decision(other).reason == "evidence_pinned"
    assert decision(mature_source).reason == "eligible"


@pytest.fixture
def negative_windows(sensor_env):
    env, name = sensor_env, "failure-near-misses"
    descriptor = next(
        item for item in approved_fixtures() if item.fixture_id == "metadata-v1-" + name
    )
    source = register(
        env,
        fixture_id=descriptor.fixture_id,
        manifest_sha256=descriptor.manifest_sha256,
        content_sha256=descriptor.content_sha256,
    ).json()["source"]
    devices, revisions = configuration(env, source)
    rows = records(name)
    facts = [json.loads(row["zeek_json"]) for row in rows]
    endpoints = sorted({(row["proto"], row["id.resp_p"]) for row in facts})
    publish(
        env,
        devices[0],
        source_time(source) - timedelta(seconds=1),
        peers=sorted({row["id.resp_h"] for row in facts}),
        services=[{"transport": transport, "port": port} for transport, port in endpoints],
    )
    accept(env, source, rows)
    response = complete(env, source)
    assert response.status_code == 200
    assert drain_windows(env)
    with transaction(env.auth.engine) as session:
        session.add(RetentionPolicyRevision(**policy_values(env.auth)))
        assert (
            session.scalar(
                select(func.count())
                .select_from(RuleEvaluation)
                .where(RuleEvaluation.outcome == "matched")
            )
            == 0
        )
        assert session.scalar(select(func.count()).select_from(FailureWindowAnchor)) > 0
    env.auth.clock.now += timedelta(days=30)
    return env, source, response.json()


def test_finalized_negative_anchors_are_eligible(negative_windows):
    assert decision(negative_windows).reason == "eligible"


@pytest.mark.parametrize("change", ["missing", "unfinished", "positive_without_snapshot"])
def test_anchor_integrity_and_positive_pin_are_required(negative_windows, change):
    env, source, completion = negative_windows
    with transaction(env.auth.engine) as session:
        anchor = session.scalar(
            select(FailureWindowAnchor)
            .where(FailureWindowAnchor.tenant_id == env.auth.scope.tenant_id)
            .limit(1)
        )
        if change == "missing":
            session.delete(anchor)
        elif change == "unfinished":
            anchor.finalized_at = None
        else:
            anchor.qualifying_count = 5
    assert decision(negative_windows).reason == (
        "evidence_pinned" if change == "positive_without_snapshot" else "work_incomplete"
    )


@pytest.mark.parametrize("model", [EvaluationJob, RuleTask])
def test_regressed_terminal_clock_is_unavailable(mature_source, model):
    env, source, completion = mature_source
    with transaction(env.auth.engine) as session:
        item = session.scalar(
            select(model).where(model.tenant_id == env.auth.scope.tenant_id).limit(1)
        )
        item.finished_at = item.created_at - timedelta(microseconds=1)
    with pytest.raises(ApiError, match="clock_not_ready"):
        decision(mature_source)


def test_retention_deadline_overflow_is_unavailable(mature_source):
    env, source, completion = mature_source
    end = datetime(9999, 12, 30, tzinfo=UTC)
    with transaction(env.auth.engine) as session:
        session.execute(
            update(RuleTask)
            .where(RuleTask.tenant_id == env.auth.scope.tenant_id)
            .values(finished_at=end)
        )
    with pytest.raises(ApiError, match="clock_not_ready"):
        decision(mature_source, now=end)


def test_extra_event_cannot_hide_behind_declared_source_count(mature_source):
    env, source, completion = mature_source
    with transaction(env.auth.engine) as session:
        original = session.scalar(
            select(NetworkEvent).where(NetworkEvent.tenant_id == env.auth.scope.tenant_id)
        )
        values = {
            column.name: getattr(original, column.name) for column in NetworkEvent.__table__.columns
        }
        values.update(
            id=uuid4(),
            source_event_id="SyntheticExtra",
            stable_record_key="extra-002",
            event_fingerprint="2" * 64,
        )
        session.add(NetworkEvent(**values))
    with pytest.raises(ApiError, match="retention_source_unavailable"):
        decision(mature_source)


def test_reviewed_thousand_event_source_has_complete_bounded_eligibility(
    sensor_env, record_testsuite_property
):
    env, name = sensor_env, "capacity-1000"
    descriptor = next(
        item for item in approved_fixtures() if item.fixture_id == "metadata-v1-" + name
    )
    response = register(
        env,
        fixture_id=descriptor.fixture_id,
        manifest_sha256=descriptor.manifest_sha256,
        content_sha256=descriptor.content_sha256,
    )
    assert response.status_code == 200
    source = response.json()["source"]
    rows = records(name)
    assert len(rows) == source["record_count"] == 1000
    for offset in range(0, len(rows), 500):
        ack = accept(env, source, rows[offset : offset + 500])
        assert ack["accepted_count"] == 500
    completion = complete(env, source)
    assert completion.status_code == 200
    actions = 0
    for _ in range(4003):
        result = run_one(env.auth.engine, env.auth.scope, env.auth.clock)
        if result == "idle":
            break
        assert result in {"dispatched", "evaluated"}, result
        actions += 1
    else:
        pytest.fail("reviewed thousand-event source work did not finish")
    assert actions == 4002
    with transaction(env.auth.engine) as session:
        session.add(RetentionPolicyRevision(**policy_values(env.auth)))
        counts = [
            session.scalar(
                select(func.count())
                .select_from(model)
                .where(model.tenant_id == env.auth.scope.tenant_id)
            )
            for model in (NetworkEvent, EvaluationJob, RuleTask, RuleEvaluation, WindowAdmission)
        ]
        assert counts == [1000, 1001, 3001, 3000, 1000]
    env.auth.clock.now += timedelta(days=30)
    started = perf_counter()
    eligibility = decision((env, source, completion.json()))
    record_testsuite_property("retention_eligibility_events", 1000)
    record_testsuite_property("retention_eligibility_seconds", perf_counter() - started)
    assert eligibility.reason == "eligible" and eligibility.completion_id == UUID(
        completion.json()["id"]
    )
