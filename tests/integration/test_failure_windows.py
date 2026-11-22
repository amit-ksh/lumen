import json
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from alembic import command
from mediguard_api.audit.service import verify_chain
from mediguard_api.baselines.schemas import BaselinePublish
from mediguard_api.baselines.service import publish_baseline
from mediguard_api.db import transaction
from mediguard_api.detection import worker
from mediguard_api.detection.models import NetworkAlert, NetworkIncident, RuleEvaluation, RuleTask
from mediguard_api.detection.temporal_models import (
    FailureWindowAnchor,
    FailureWindowSnapshot,
    FailureWindowWitness,
    SourceWindowClock,
    WindowAdmission,
)
from mediguard_api.detection.worker import Lease
from mediguard_api.ingestion.models import EvaluationJob, NetworkEvent
from mediguard_contracts.fixture_catalog import approved_fixtures
from sqlalchemy import delete, func, inspect, select, text, update
from sqlalchemy import event as sql_event
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from tests.conftest import migration_config
from tests.integration.test_detection_worker import publish
from tests.integration.test_event_snapshots import configuration
from tests.integration.test_ingestion import body, send, source_time
from tests.integration.test_source_completion import complete
from tests.integration.test_source_sessions import register
from tests.integration.window_support import legacy_input

pytestmark = pytest.mark.postgres
FIXTURES = Path("data/fixtures/metadata-v1")


def prepare(env, name="failures", *, baseline="active", run=None):
    descriptor = next(
        item for item in approved_fixtures() if item.fixture_id == "metadata-v1-" + name
    )
    extra = {"simulation_run_id": str(run)} if run else {}
    response = register(
        env,
        fixture_id=descriptor.fixture_id,
        manifest_sha256=descriptor.manifest_sha256,
        content_sha256=descriptor.content_sha256,
        **extra,
    )
    assert response.status_code == 200, response.text
    source = response.json()["source"]
    devices, _ = configuration(
        env, source, baseline="missing" if baseline == "not_yet_effective" else baseline
    )
    if baseline == "not_yet_effective":
        with transaction(env.auth.engine) as session:
            publish_baseline(
                session,
                env.auth.scope,
                env.auth.ids["admin"],
                devices[0],
                UUID(env.segment["id"]),
                BaselinePublish(
                    expected_version=0,
                    peers=[],
                    services=[],
                    effective_from=datetime.fromisoformat(source["synthetic_end_at"])
                    + timedelta(seconds=1),
                    rationale="Synthetic scheduled approval after every observation",
                ),
                source_time(source) - timedelta(seconds=1),
                uuid4(),
            )
    if baseline == "active":
        publish(
            env,
            devices[0],
            source_time(source) - timedelta(seconds=1),
            peers=["198.51.100.20"],
            services=[{"transport": "tcp", "port": 443}],
        )
    return source


def records(name):
    manifest = json.loads((FIXTURES / (name + ".manifest.json")).read_bytes())
    lines = (FIXTURES / (name + ".jsonl")).read_text(encoding="utf-8").splitlines()
    return [
        {"stable_record_key": key, "zeek_json": raw}
        for key, raw in zip(manifest["stable_record_keys"], lines, strict=True)
    ]


def accept(env, source, rows):
    response = send(env, body(source, records=rows))
    assert response.status_code == 200, response.text
    return response.json()


def drain(env):
    actions = []
    for _ in range(1000):
        lease = worker.claim(
            env.auth.engine, env.auth.scope, "rule", env.auth.clock()
        ) or worker.claim(env.auth.engine, env.auth.scope, "dispatch", env.auth.clock())
        if lease is None:
            return actions
        assert isinstance(lease, Lease)
        worker.complete(env.auth.engine, lease, env.auth.clock)
        actions.append(lease.queue)
    raise AssertionError("finite source work did not drain")


def anchor_counts(session):
    return dict(
        session.execute(
            select(NetworkEvent.stable_record_key, FailureWindowAnchor.qualifying_count).join(
                FailureWindowAnchor, FailureWindowAnchor.event_id == NetworkEvent.id
            )
        ).all()
    )


def test_real_fixture_produces_exact_window_evidence_and_final_watermark(sensor_env):
    env = sensor_env
    source = prepare(env)
    rows = records("failures")
    clock_locks = []
    inserts = Counter()
    batch_tables = {
        "network_events",
        "window_admissions",
        "event_identity_candidates",
        "evaluation_jobs",
        "ingest_results",
    }

    def observe_admission(connection, cursor, statement, parameters, context, executemany):
        sql = statement.lower()
        if "from source_window_clocks" in sql and "for update" in sql:
            clock_locks.append(1)
        for table in batch_tables:
            if sql.startswith(f"insert into {table} "):
                inserts[table] += 1

    sql_event.listen(env.auth.engine, "before_cursor_execute", observe_admission)
    try:
        ack = accept(env, source, rows)
    finally:
        sql_event.remove(env.auth.engine, "before_cursor_execute", observe_admission)
    assert ack["accepted_count"] == 6
    assert len(clock_locks) == 1
    assert inserts == {table: 1 for table in batch_tables}
    with transaction(env.auth.engine) as session:
        admissions = list(
            session.execute(
                select(NetworkEvent.observed_at, WindowAdmission.watermark_before)
                .join(WindowAdmission, WindowAdmission.event_id == NetworkEvent.id)
                .where(
                    NetworkEvent.tenant_id == env.auth.scope.tenant_id,
                    WindowAdmission.tenant_id == env.auth.scope.tenant_id,
                    NetworkEvent.source_session_id == UUID(source["id"]),
                    WindowAdmission.source_session_id == UUID(source["id"]),
                )
                .order_by(NetworkEvent.observed_at)
            )
        )
        assert len(admissions) == 6
        assert [prior for _, prior in admissions] == [
            None,
            *(observed - timedelta(seconds=30) for observed, _ in admissions[:-1]),
        ]
    assert complete(env, source).status_code == 200
    drain(env)
    with transaction(env.auth.engine) as session:
        assert anchor_counts(session) == {"failures-" + str(i).zfill(3): i for i in range(1, 7)}
        assert session.scalar(select(func.count()).select_from(RuleEvaluation)) == 18
        positive = session.scalars(
            select(RuleEvaluation).where(RuleEvaluation.outcome == "matched")
        ).all()
        assert len(positive) == 2 and {item.rule_id for item in positive} == {"NET-003"}
        alert = session.scalar(select(NetworkAlert))
        assert alert.rule_id == "NET-003" and alert.match_count == 2
        assert (
            alert.severity == "medium"
            and alert.evidence_confidence == alert.identity_confidence == "high"
        )
        assert session.scalar(select(func.count()).select_from(FailureWindowSnapshot)) == 2
        assert session.scalar(select(func.count()).select_from(FailureWindowWitness)) == 10
        assert set(session.scalars(select(RuleTask.state))) == {"done"}
        clock = session.scalar(select(SourceWindowClock))
        assert clock.completion_id is not None and clock.finalized_at is not None
        assert clock.watermark_at.isoformat() == source["synthetic_end_at"].replace("Z", "+00:00")
        assert all(
            item is not None for item in session.scalars(select(FailureWindowAnchor.finalized_at))
        )
        assert verify_chain(session, env.auth.scope).valid


@pytest.mark.parametrize("size,expected", [(4, 0), (5, 1), (6, 2)])
def test_threshold_uses_distinct_events_and_retry_never_readmits(sensor_env, size, expected):
    env = sensor_env
    source = prepare(env)
    selected = records("failures")[:size]
    first = accept(env, source, selected)
    drain(env)
    with transaction(env.auth.engine) as session:
        maximum = session.scalar(select(SourceWindowClock.max_observed_at))
        assert session.scalar(select(func.count()).select_from(WindowAdmission)) == size
        assert (
            session.scalar(
                select(func.count())
                .select_from(RuleEvaluation)
                .where(RuleEvaluation.rule_id == "NET-003", RuleEvaluation.outcome == "matched")
            )
            == expected
        )
    duplicate = accept(
        env,
        source,
        [
            {**row, "zeek_json": row["zeek_json"].replace("Synthetic", "Fresh")}
            for row in reversed(selected)
        ],
    )
    assert duplicate["duplicate_count"] == size
    assert duplicate["accepted_count"] == 0 and len(first["results"]) == size
    assert drain(env) == []
    with transaction(env.auth.engine) as session:
        assert session.scalar(select(func.count()).select_from(WindowAdmission)) == size
        assert session.scalar(select(SourceWindowClock.max_observed_at)) == maximum


def test_exact_60_second_lower_edge_is_exclusive_to_the_microsecond(sensor_env):
    env = sensor_env
    source = prepare(env, "window-edges")
    accept(env, source, records("window-edges"))
    drain(env)
    with transaction(env.auth.engine) as session:
        assert anchor_counts(session) == dict(
            zip(
                ["window-edges-" + str(i).zfill(3) for i in range(1, 7)],
                [1, 2, 3, 4, 4, 5],
                strict=True,
            )
        )
        assert session.scalar(select(NetworkAlert.match_count)) == 1


def test_equal_timestamps_count_all_distinct_records_and_order_witnesses_by_ascii_key(sensor_env):
    env = sensor_env
    source = prepare(env, "failure-ties")
    accept(env, source, records("failure-ties"))
    drain(env)
    with transaction(env.auth.engine) as session:
        assert set(anchor_counts(session).values()) == {5}
        assert session.scalar(select(NetworkAlert.match_count)) == 5
        snapshots = session.scalars(select(FailureWindowSnapshot)).all()
        assert len(snapshots) == 5
        for snapshot in snapshots:
            keys = list(
                session.scalars(
                    select(NetworkEvent.stable_record_key)
                    .join(FailureWindowWitness, FailureWindowWitness.event_id == NetworkEvent.id)
                    .where(FailureWindowWitness.snapshot_id == snapshot.id)
                    .order_by(FailureWindowWitness.position)
                )
            )
            assert keys == ["failure-ties-" + str(i).zfill(3) for i in range(1, 6)]


def test_late_insert_promotes_anchor_and_preserves_positive_snapshot_and_human_resolution(
    sensor_env,
):
    env = sensor_env
    source = prepare(env)
    rows = records("failures")
    accept(env, source, [rows[5]])
    drain(env)
    with transaction(env.auth.engine) as session:
        assert anchor_counts(session) == {"failures-006": 1}
    for index in [0, 1, 2, 3]:
        accept(env, source, [rows[index]])
        drain(env)
    with transaction(env.auth.engine) as session:
        original = session.scalar(select(FailureWindowSnapshot))
        assert original.qualifying_count == 5
        original_id, recorded_at = original.id, original.recorded_at
        original_witnesses = list(
            session.execute(
                select(FailureWindowWitness.position, FailureWindowWitness.event_id)
                .where(FailureWindowWitness.snapshot_id == original.id)
                .order_by(FailureWindowWitness.position)
            )
        )
        incident = session.scalar(select(NetworkIncident))
        incident.status, incident.version = "resolved", 11
        incident.assigned_user_id = env.auth.ids["analyst"]
        incident.resolved_at = env.auth.clock()
        incident.resolution_reason = "Synthetic human window investigation complete"
    accept(env, source, [rows[4]])
    drain(env)
    with transaction(env.auth.engine) as session:
        assert anchor_counts(session) == {"failures-" + str(i).zfill(3): i for i in range(1, 7)}
        snapshots = session.scalars(select(FailureWindowSnapshot)).all()
        assert len(snapshots) == 3 and sorted(row.qualifying_count for row in snapshots) == [
            5,
            5,
            6,
        ]
        preserved = next(row for row in snapshots if row.id == original_id)
        assert preserved.qualifying_count == 5 and preserved.recorded_at == recorded_at
        assert (
            list(
                session.execute(
                    select(FailureWindowWitness.position, FailureWindowWitness.event_id)
                    .where(FailureWindowWitness.snapshot_id == original_id)
                    .order_by(FailureWindowWitness.position)
                )
            )
            == original_witnesses
        )
        latest = next(row for row in snapshots if row.qualifying_count == 6)
        keys = list(
            session.scalars(
                select(NetworkEvent.stable_record_key)
                .join(FailureWindowWitness, FailureWindowWitness.event_id == NetworkEvent.id)
                .where(FailureWindowWitness.snapshot_id == latest.id)
                .order_by(FailureWindowWitness.position)
            )
        )
        assert keys == ["failures-" + str(i).zfill(3) for i in range(1, 6)]
        incident = session.scalar(select(NetworkIncident))
        assert incident.status == "resolved" and incident.version == 11
        assert (
            incident.assigned_user_id == env.auth.ids["analyst"]
            and incident.resolution_reason == "Synthetic human window investigation complete"
        )
        assert session.scalar(select(NetworkAlert.match_count)) == 2
        assert verify_chain(session, env.auth.scope).valid


@pytest.mark.parametrize("order", [[0, 1, 2, 3, 4, 5], [5, 4, 3, 2, 1, 0], [3, 0, 5, 2, 4, 1]])
def test_permitted_arrival_permutations_converge_with_workers_between_records(sensor_env, order):
    env = sensor_env
    source = prepare(env)
    rows = records("failures")
    for index in order:
        accept(env, source, [rows[index]])
        drain(env)
    assert complete(env, source).status_code == 200
    drain(env)
    with transaction(env.auth.engine) as session:
        assert anchor_counts(session) == {"failures-" + str(i).zfill(3): i for i in range(1, 7)}
        assert session.scalar(select(NetworkAlert.match_count)) == 2
        assert session.scalar(select(func.count()).select_from(NetworkIncident)) == 1
        assert set(session.scalars(select(WindowAdmission.status))) == {"eligible"}
        assert all(
            value is not None for value in session.scalars(select(FailureWindowAnchor.finalized_at))
        )


def test_lateness_is_decided_at_acceptance_with_exact_equality_and_survives_worker_order(
    sensor_env,
):
    env = sensor_env
    source = prepare(env, "window-edges")
    rows = records("window-edges")
    for index in [4, 0, 1, 2, 3, 5]:
        accept(env, source, [rows[index]])
    drain(env)
    with transaction(env.auth.engine) as session:
        admissions = dict(
            session.execute(
                select(NetworkEvent.stable_record_key, WindowAdmission.status).join(
                    WindowAdmission, WindowAdmission.event_id == NetworkEvent.id
                )
            ).all()
        )
        assert admissions["window-edges-001"] == admissions["window-edges-002"] == "late_excluded"
        assert admissions["window-edges-003"] == "eligible"
        assert sum(value == "eligible" for value in admissions.values()) == 4
        assert set(anchor_counts(session).values()) == {1, 2, 3, 4}
        assert session.scalar(select(func.count()).select_from(NetworkAlert)) == 0
        reasons = list(
            session.scalars(
                select(RuleEvaluation.reason).where(RuleEvaluation.rule_id == "NET-003")
            )
        )
        assert reasons.count("late_excluded") == 2


@pytest.mark.parametrize("baseline", ["missing", "expired", "retired", "not_yet_effective"])
def test_inactive_original_policy_is_a_gap_instead_of_failure_anomalies(sensor_env, baseline):
    env = sensor_env
    source = prepare(env, baseline=baseline)
    accept(env, source, records("failures"))
    drain(env)
    with transaction(env.auth.engine) as session:
        assert session.scalar(select(func.count()).select_from(NetworkAlert)) == 0
        assert session.scalar(select(func.count()).select_from(FailureWindowAnchor)) == 0
        assert set(
            session.scalars(
                select(RuleEvaluation.reason).where(RuleEvaluation.rule_id == "NET-003")
            )
        ) == {"baseline_not_active"}


@pytest.mark.parametrize(
    "name,alerts",
    [
        ("new-peer", {"NET-001"}),
        ("new-port", {"NET-002"}),
        ("unknown-origin", set()),
        ("failure-near-misses", {"NET-001", "NET-002"}),
        ("peer-edges", {"NET-001", "NET-002"}),
    ],
)
def test_reviewed_scenarios_keep_other_predicates_and_unresolved_identity_exact(
    sensor_env, name, alerts
):
    env = sensor_env
    source = prepare(env, name)
    accept(env, source, records(name))
    drain(env)
    with transaction(env.auth.engine) as session:
        assert set(session.scalars(select(NetworkAlert.rule_id))) == alerts
        assert "NET-003" not in alerts
        expected = {
            "new-peer": [("NET-001", 1, 1)],
            "new-port": [("NET-002", 1, 1)],
            "unknown-origin": [],
            "failure-near-misses": [("NET-001", 1, 1), ("NET-002", 2, 2)],
            "peer-edges": [("NET-001", 2, 2), ("NET-002", 3, 4)],
        }
        groups = list(
            session.execute(
                select(
                    NetworkAlert.rule_id,
                    func.count(),
                    func.sum(NetworkAlert.match_count),
                )
                .group_by(NetworkAlert.rule_id)
                .order_by(NetworkAlert.rule_id)
            ).all()
        )
        assert groups == expected[name]


def dispatch_all(env):
    while True:
        lease = worker.claim(env.auth.engine, env.auth.scope, "dispatch", env.auth.clock())
        if lease is None:
            return
        assert isinstance(lease, Lease)
        worker.complete(env.auth.engine, lease, env.auth.clock)


def temporal_lease(env, record_key="failures-006"):
    with transaction(env.auth.engine) as session:
        event_id = session.scalar(
            select(NetworkEvent.id).where(NetworkEvent.stable_record_key == record_key)
        )
        session.execute(
            update(RuleTask)
            .where(RuleTask.rule_id == "NET-003", RuleTask.event_id == event_id)
            .values(available_at=env.auth.clock() - timedelta(seconds=1))
        )
    lease = worker.claim(env.auth.engine, env.auth.scope, "rule", env.auth.clock())
    assert isinstance(lease, Lease)
    return lease


def test_successful_connection_reads_original_window_context_once(sensor_env):
    env = sensor_env
    source = prepare(env, "capacity-1000")
    rows = records("capacity-1000")[:1]
    accepted = accept(env, source, rows)
    dispatch_all(env)
    lease = temporal_lease(env, rows[0]["stable_record_key"])
    context_reads = []

    def observe_context_read(connection, cursor, statement, parameters, context, executemany):
        sql = statement.lower()
        if sql.lstrip().startswith("select") and any(
            f"from {table}" in sql
            for table in ("network_events", "window_admissions", "rule_evaluations")
        ):
            context_reads.append(1)

    sql_event.listen(env.auth.engine, "before_cursor_execute", observe_context_read)
    try:
        assert worker.complete(env.auth.engine, lease, env.auth.clock)
    finally:
        sql_event.remove(env.auth.engine, "before_cursor_execute", observe_context_read)
    assert len(context_reads) == 1
    with transaction(env.auth.engine) as session:
        result = session.scalar(
            select(RuleEvaluation).where(
                RuleEvaluation.tenant_id == env.auth.scope.tenant_id,
                RuleEvaluation.task_id == lease.id,
            )
        )
        assert (result.rule_id, result.outcome, result.reason) == (
            "NET-003",
            "not_applicable",
            "not_failure",
        )
        assert str(result.event_id) == accepted["results"][0]["event_id"]
        assert not anchor_counts(session)


@pytest.mark.parametrize("fault", ["audit", "commit", "expiry"])
def test_window_snapshot_consequences_and_completion_are_atomic(sensor_env, monkeypatch, fault):
    env = sensor_env
    source = prepare(env)
    accept(env, source, records("failures"))
    dispatch_all(env)
    lease = temporal_lease(env)

    def fail(*args, **kwargs):
        raise SQLAlchemyError("synthetic window failure")

    if fault == "audit":
        with monkeypatch.context() as patch:
            patch.setattr(worker, "append_audit", fail)
            with pytest.raises(SQLAlchemyError):
                worker.complete(env.auth.engine, lease, env.auth.clock)
    elif fault == "commit":
        sql_event.listen(Session, "before_commit", fail)
        try:
            with pytest.raises(SQLAlchemyError):
                worker.complete(env.auth.engine, lease, env.auth.clock)
        finally:
            sql_event.remove(Session, "before_commit", fail)
    else:
        times = iter([env.auth.clock(), env.auth.clock() + timedelta(seconds=30)])
        with pytest.raises(worker.LeaseLost):
            worker.complete(env.auth.engine, lease, lambda: next(times))
    with transaction(env.auth.engine) as session:
        for model in (
            RuleEvaluation,
            FailureWindowAnchor,
            FailureWindowSnapshot,
            FailureWindowWitness,
            NetworkAlert,
            NetworkIncident,
        ):
            assert session.scalar(select(func.count()).select_from(model)) == 0
        assert session.scalar(select(RuleTask.state).where(RuleTask.id == lease.id)) == "leased"
        assert session.scalar(select(func.count()).select_from(WindowAdmission)) == 6
    assert worker.complete(env.auth.engine, lease, env.auth.clock)
    drain(env)
    with transaction(env.auth.engine) as session:
        assert session.scalar(select(NetworkAlert.match_count)) == 2


def test_finalization_waits_for_undispatched_events_without_spending_attempts(sensor_env):
    env = sensor_env
    source = prepare(env)
    accept(env, source, records("failures"))
    assert complete(env, source).status_code == 200
    with transaction(env.auth.engine) as session:
        session.execute(
            update(EvaluationJob)
            .where(EvaluationJob.kind == "source_completed")
            .values(available_at=env.auth.clock() - timedelta(seconds=1))
        )
    lease = worker.claim(env.auth.engine, env.auth.scope, "dispatch", env.auth.clock())
    assert isinstance(lease, Lease)
    worker.complete(env.auth.engine, lease, env.auth.clock)
    assert worker.claim(env.auth.engine, env.auth.scope, "rule", env.auth.clock()) is None
    with transaction(env.auth.engine) as session:
        task = session.scalar(select(RuleTask))
        assert task.kind == "finalize_source" and task.attempts == 0
        assert session.scalar(select(SourceWindowClock.completion_id)) is None
    drain(env)
    with transaction(env.auth.engine) as session:
        final = session.scalar(select(RuleTask).where(RuleTask.kind == "finalize_source"))
        assert final.state == "done" and final.attempts == 1
        assert session.scalar(select(SourceWindowClock.completion_id)) is not None


def test_separate_runs_do_not_combine_subthreshold_failures_but_share_grouped_positive_evidence(
    sensor_env,
):
    env = sensor_env
    first = prepare(env)
    descriptor = next(
        item for item in approved_fixtures() if item.fixture_id == "metadata-v1-failures"
    )
    second = register(
        env,
        fixture_id=descriptor.fixture_id,
        manifest_sha256=descriptor.manifest_sha256,
        content_sha256=descriptor.content_sha256,
        simulation_run_id=str(uuid4()),
    ).json()["source"]
    rows = records("failures")
    for source in (first, second):
        accept(env, source, rows[:3])
        drain(env)
    with transaction(env.auth.engine) as session:
        assert session.scalar(select(func.count()).select_from(NetworkAlert)) == 0
    for source in (first, second):
        accept(env, source, rows[3:])
        drain(env)
    with transaction(env.auth.engine) as session:
        assert session.scalar(select(func.count()).select_from(NetworkAlert)) == 1
        assert session.scalar(select(NetworkAlert.match_count)) == 4
        snapshot = session.scalar(select(FailureWindowSnapshot))
        foreign_event = session.scalar(
            select(NetworkEvent.id).where(
                NetworkEvent.source_session_id != snapshot.source_session_id
            )
        )
        snapshot_id = snapshot.id
    with pytest.raises(IntegrityError):
        with transaction(env.auth.engine) as session:
            session.execute(
                update(FailureWindowWitness)
                .where(
                    FailureWindowWitness.snapshot_id == snapshot_id,
                    FailureWindowWitness.position == 0,
                )
                .values(event_id=foreign_event)
            )


def test_two_workers_serialize_positive_windows_and_group_once(sensor_env):
    env = sensor_env
    source = prepare(env)
    accept(env, source, records("failures"))
    dispatch_all(env)
    first = temporal_lease(env)
    with transaction(env.auth.engine) as session:
        event_id = session.scalar(
            select(NetworkEvent.id).where(NetworkEvent.stable_record_key == "failures-005")
        )
        session.execute(
            update(RuleTask)
            .where(RuleTask.rule_id == "NET-003", RuleTask.event_id == event_id)
            .values(available_at=env.auth.clock() - timedelta(seconds=1))
        )
    second = worker.claim(env.auth.engine, env.auth.scope, "rule", env.auth.clock())
    assert isinstance(second, Lease) and first.id != second.id
    with ThreadPoolExecutor(max_workers=2) as pool:
        assert all(
            pool.map(
                lambda lease: worker.complete(env.auth.engine, lease, env.auth.clock),
                [first, second],
            )
        )
    drain(env)
    with transaction(env.auth.engine) as session:
        assert session.scalar(select(func.count()).select_from(NetworkAlert)) == 1
        assert session.scalar(select(NetworkAlert.match_count)) == 2
        assert session.scalar(select(func.count()).select_from(FailureWindowSnapshot)) == 2
        assert verify_chain(session, env.auth.scope).valid


def test_legacy_pending_temporal_task_is_backfilled_without_rewriting_original_facts(
    sensor_env, monkeypatch
):
    env = sensor_env
    with legacy_input(env, monkeypatch):
        source = register(env).json()["source"]
        accept(
            env,
            source,
            [
                {
                    "stable_record_key": "normal-001",
                    "zeek_json": (FIXTURES / "normal.jsonl").read_text(encoding="utf-8").strip(),
                }
            ],
        )
        dispatch_all(env)
        with transaction(env.auth.engine) as session:
            event = session.scalar(select(NetworkEvent))
            original = (
                event.id,
                event.record_hash,
                event.event_fingerprint,
                event.observed_at,
                event.received_at,
                event.snapshot_at,
                event.time_quality,
            )
    with transaction(env.auth.engine) as session:
        event = session.scalar(select(NetworkEvent))
        assert (
            event.id,
            event.record_hash,
            event.event_fingerprint,
            event.observed_at,
            event.received_at,
            event.snapshot_at,
            event.time_quality,
        ) == original
        admission = session.scalar(select(WindowAdmission))
        assert (
            admission.basis == "legacy_backfill"
            and admission.status == "eligible"
            and admission.watermark_before is None
        )
        assert session.scalar(select(func.count()).select_from(RuleTask)) == 3
        assert set(session.scalars(select(RuleTask.attempts))) == {0}
    drain(env)
    with transaction(env.auth.engine) as session:
        assert (
            session.scalar(select(RuleEvaluation.reason).where(RuleEvaluation.rule_id == "NET-003"))
            == "identity_unresolved"
        )


def test_unrecorded_legacy_arrival_order_outside_tolerance_blocks_upgrade_atomically(
    sensor_env, monkeypatch
):
    env = sensor_env
    with pytest.raises(RuntimeError, match="admission history requires explicit review"):
        with legacy_input(env, monkeypatch):
            source = prepare(env, "window-edges")
            accept(env, source, records("window-edges"))
    with env.auth.engine.begin() as connection:
        assert (
            connection.scalar(text("SELECT version_num FROM alembic_version"))
            == "0011_network_evaluation"
        )
        assert connection.scalar(text("SELECT count(*) FROM network_events")) == 6
        assert not inspect(connection).has_table("window_admissions")


def test_new_admission_history_cannot_be_downgraded_away(sensor_env):
    env = sensor_env
    source = prepare(env)
    accept(env, source, records("failures")[:1])
    with pytest.raises(RuntimeError, match="window admission/evaluation history"):
        with env.auth.engine.begin() as connection:
            command.downgrade(migration_config(connection), "0011_network_evaluation")
    with transaction(env.auth.engine) as session:
        assert session.scalar(select(func.count()).select_from(WindowAdmission)) == 1
        assert session.scalar(select(func.count()).select_from(NetworkEvent)) == 1


def test_legacy_dispatch_still_blocks_earlier_queue_history_downgrade(sensor_env, monkeypatch):
    env = sensor_env
    with legacy_input(env, monkeypatch):
        source = register(env).json()["source"]
        accept(
            env,
            source,
            [
                {
                    "stable_record_key": "normal-001",
                    "zeek_json": (FIXTURES / "normal.jsonl").read_text(encoding="utf-8").strip(),
                }
            ],
        )
        dispatch_all(env)
    with pytest.raises(RuntimeError, match="queue history"):
        with env.auth.engine.begin() as connection:
            command.downgrade(migration_config(connection), "0010_source_completion")


def test_finalization_audit_failure_rolls_back_clock_and_retries_original_receipt(
    sensor_env, monkeypatch
):
    env = sensor_env
    source = prepare(env)
    accept(env, source, records("failures"))
    drain(env)
    receipt = complete(env, source).json()
    dispatch_all(env)
    lease = worker.claim(env.auth.engine, env.auth.scope, "rule", env.auth.clock())
    assert isinstance(lease, Lease)

    def fail(*args, **kwargs):
        raise SQLAlchemyError("synthetic finalization audit failure")

    with monkeypatch.context() as patch:
        patch.setattr("mediguard_api.detection.windows.append_audit", fail)
        with pytest.raises(SQLAlchemyError):
            worker.complete(env.auth.engine, lease, env.auth.clock)
    with transaction(env.auth.engine) as session:
        clock = session.scalar(select(SourceWindowClock))
        assert clock.completion_id is None and clock.finalized_at is None
        assert session.scalar(select(func.count()).select_from(FailureWindowSnapshot)) == 2
        assert session.scalar(select(RuleTask.state).where(RuleTask.id == lease.id)) == "leased"
    assert worker.complete(env.auth.engine, lease, env.auth.clock)
    with transaction(env.auth.engine) as session:
        clock = session.scalar(select(SourceWindowClock))
        assert str(clock.completion_id) == receipt["id"] and clock.finalized_at is not None
        assert verify_chain(session, env.auth.scope).valid


def test_positive_window_cannot_be_withdrawn_or_given_foreign_tenant_admission(sensor_env):
    env = sensor_env
    source = prepare(env)
    accept(env, source, records("failures"))
    drain(env)
    with pytest.raises(IntegrityError):
        with transaction(env.auth.engine) as session:
            session.execute(
                update(RuleEvaluation)
                .where(RuleEvaluation.rule_id == "NET-003", RuleEvaluation.outcome == "matched")
                .values(outcome="not_matched", reason="below_failure_threshold")
            )
    with pytest.raises(IntegrityError):
        with transaction(env.auth.engine) as session:
            session.execute(
                update(WindowAdmission)
                .where(WindowAdmission.tenant_id == env.auth.scope.tenant_id)
                .values(tenant_id=env.auth.foreign_scope.tenant_id)
            )
    assert worker.run_one(env.auth.engine, env.auth.foreign_scope, env.auth.clock) == "idle"


def test_rolling_window_crosses_grouping_bucket_without_resetting_predicate(sensor_env):
    env = sensor_env
    source = prepare(env, "bucket-boundary")
    accept(env, source, records("bucket-boundary"))
    drain(env)
    with transaction(env.auth.engine) as session:
        assert anchor_counts(session) == {
            "bucket-boundary-" + str(i).zfill(3): i for i in range(1, 8)
        }
        alerts = session.scalars(select(NetworkAlert).order_by(NetworkAlert.bucket_at)).all()
        assert [row.match_count for row in alerts] == [1, 2]
        assert [row.bucket_at.minute for row in alerts] == [25, 30]
        assert session.scalar(select(func.count()).select_from(NetworkIncident)) == 2


def test_corrupt_positive_witnesses_are_not_acknowledged_or_invented_on_retry(sensor_env):
    env = sensor_env
    source = prepare(env)
    accept(env, source, records("failures"))
    drain(env)
    with transaction(env.auth.engine) as session:
        target = session.scalar(
            select(NetworkEvent.id).where(NetworkEvent.stable_record_key == "failures-006")
        )
        snapshot = session.scalar(
            select(FailureWindowSnapshot).where(FailureWindowSnapshot.anchor_event_id == target)
        )
        witness = session.scalar(
            select(FailureWindowWitness).where(
                FailureWindowWitness.snapshot_id == snapshot.id, FailureWindowWitness.position == 0
            )
        )
        saved = {
            column.name: getattr(witness, column.name)
            for column in FailureWindowWitness.__table__.columns
        }
        session.execute(
            delete(FailureWindowWitness).where(
                FailureWindowWitness.snapshot_id == snapshot.id, FailureWindowWitness.position == 0
            )
        )
        session.execute(
            update(RuleTask)
            .where(RuleTask.rule_id == "NET-003", RuleTask.event_id == target)
            .values(state="pending", finished_at=None, available_at=env.auth.clock())
        )
    assert worker.run_one(env.auth.engine, env.auth.scope, env.auth.clock) == "retry_scheduled"
    with transaction(env.auth.engine) as session:
        assert session.scalar(select(func.count()).select_from(FailureWindowSnapshot)) == 2
        assert session.scalar(select(func.count()).select_from(FailureWindowWitness)) == 9
        task = session.scalar(
            select(RuleTask).where(RuleTask.rule_id == "NET-003", RuleTask.event_id == target)
        )
        assert (
            task.state == "pending"
            and task.error_code == "evaluation_failed"
            and task.finished_at is None
        )
        session.add(FailureWindowWitness(**saved))
    env.auth.clock.now += timedelta(seconds=4)
    assert worker.run_one(env.auth.engine, env.auth.scope, env.auth.clock) == "evaluated"
    with transaction(env.auth.engine) as session:
        assert session.scalar(select(func.count()).select_from(FailureWindowSnapshot)) == 2
        assert session.scalar(select(func.count()).select_from(FailureWindowWitness)) == 10


def test_late_positive_snapshot_refreshes_existing_bucket_without_changing_human_version(
    sensor_env,
):
    env = sensor_env
    source = prepare(env, "bucket-boundary")
    rows = records("bucket-boundary")
    accept(env, source, [rows[index] for index in [0, 1, 2, 3, 5, 6]])
    drain(env)
    with transaction(env.auth.engine) as session:
        alert = session.scalar(select(NetworkAlert))
        incident = session.scalar(select(NetworkIncident))
        assert alert.bucket_at.minute == 30 and alert.match_count == 2
        old_alert, old_incident = alert.updated_at, incident.updated_at
        incident.status, incident.version = "under_review", 19
        incident.assigned_user_id = env.auth.ids["analyst"]
    env.auth.clock.now += timedelta(seconds=60)
    accept(env, source, [rows[4]])
    drain(env)
    with transaction(env.auth.engine) as session:
        alerts = session.scalars(select(NetworkAlert).order_by(NetworkAlert.bucket_at)).all()
        assert [row.match_count for row in alerts] == [1, 2]
        existing = alerts[1]
        assert existing.updated_at == env.auth.clock() and existing.updated_at > old_alert
        incident = session.scalar(
            select(NetworkIncident).where(NetworkIncident.bucket_at == existing.bucket_at)
        )
        assert incident.updated_at == env.auth.clock() and incident.updated_at > old_incident
        assert (
            incident.status == "under_review"
            and incident.version == 19
            and incident.assigned_user_id == env.auth.ids["analyst"]
        )
        assert session.scalar(select(func.count()).select_from(FailureWindowSnapshot)) == 5
        assert verify_chain(session, env.auth.scope).valid
