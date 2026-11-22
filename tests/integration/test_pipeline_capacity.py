"""Repeatable real HTTP/PG/worker characterization; no native capture claim."""

import json
import math
import os
import platform
import re
from collections import deque
from multiprocessing import get_context
from time import monotonic
from uuid import UUID

import pytest
from mediguard_api.audit.service import verify_chain
from mediguard_api.db import transaction
from mediguard_api.detection.__main__ import follow, run_batch
from mediguard_api.detection.models import (
    AlertMatch,
    NetworkAlert,
    NetworkIncident,
    RuleEvaluation,
    RuleTask,
)
from mediguard_api.detection.temporal_models import SourceWindowClock
from mediguard_api.ingestion.models import EvaluationJob, NetworkEvent
from mediguard_api.sources.models import SourceCompletion
from mediguard_contracts.fixture_catalog import reviewed_input
from sqlalchemy import create_engine, func, select, text

from tests.integration.test_connection_volume import prepare as prepare_volume
from tests.integration.test_failure_windows import prepare, records
from tests.integration.test_ingestion import body, send
from tests.integration.test_source_completion import complete

pytestmark = [pytest.mark.postgres, pytest.mark.capacity]


ACTOR_ENGINE = None


def start_actor(url, schema):
    global ACTOR_ENGINE
    assert re.fullmatch(r"mg_test_[a-f0-9]{32}", schema)
    assert url.database == url.username == "mediguard_test"
    assert url.host in {"127.0.0.1", "localhost"}
    # Spawn owns new connections; no parent engine/session crosses processes.
    ACTOR_ENGINE = create_engine(
        url,
        pool_size=1,
        max_overflow=0,
        pool_timeout=5,
        pool_pre_ping=True,
        hide_parameters=True,
        connect_args={
            "connect_timeout": 3,
            "options": f"-c search_path={schema} -c lock_timeout=5s",
        },
    )
    with ACTOR_ENGINE.connect() as connection:
        assert connection.scalar(text("SELECT current_schema()")) == schema


class ActorStopped(Exception):
    pass


def run_actor(url, schema, now, ready, stop):
    start_actor(url, schema)
    try:
        initial = run_batch(ACTOR_ENGINE, lambda: now, max_jobs=200)
        assert initial.actions == initial.failed == initial.supported_outstanding == 0
        ready.put(os.getpid())

        def sleep(seconds):
            if stop.wait(seconds):
                raise ActorStopped

        try:
            follow(
                ACTOR_ENGINE,
                lambda: now,
                max_jobs=200,
                max_tenants=100,
                after=None,
                poll_seconds=1,
                sleep=sleep,
            )
        except ActorStopped:
            pass
    finally:
        ACTOR_ENGINE.dispose()


def percentile(values, fraction):
    return sorted(values)[math.ceil(len(values) * fraction) - 1]


@pytest.mark.parametrize("volume", [False, True], ids=["legacy", "volume"])
@pytest.mark.parametrize("repetition", [1, 2])
def test_repeated_thousand_record_pipeline_and_conservative_latency(sensor_env, repetition, volume):
    env = sensor_env
    name = "capacity-volume-1000" if volume else "capacity-1000"
    if volume:
        source, policy, _ = prepare_volume(env, fixture_id="metadata-v1-" + name)
    else:
        source, policy = prepare(env, name), None
    descriptor, reviewed = reviewed_input("metadata-v1-" + name)
    rows = records(name)
    prefix = "capacity-volume" if volume else "capacity"
    rule_positions = [("NET-001", 8), ("NET-002", 9)]
    if volume:
        rule_positions += [("NET-004", 5), ("NET-004", 7)]
    match_count = 400 if volume else 200
    assert len(rows) == len(reviewed) == descriptor.record_count == 1000
    ingest_seconds, upper_bounds = [], []
    event_ids = set()
    with transaction(env.auth.engine) as session:
        schema = session.scalar(text("SELECT current_schema()"))
    context = get_context("spawn")
    stop, ready = context.Event(), context.Queue()
    actors = [
        context.Process(
            target=run_actor,
            args=(
                env.auth.engine.url,
                schema,
                env.auth.clock(),
                ready,
                stop,
            ),
        )
        for _ in range(4)
    ]
    pending = deque()

    def observe():
        with transaction(env.auth.engine) as session:
            found = set(
                session.execute(
                    select(RuleEvaluation.rule_id, NetworkEvent.stable_record_key)
                    .select_from(AlertMatch)
                    .join(
                        RuleEvaluation,
                        (RuleEvaluation.tenant_id == AlertMatch.tenant_id)
                        & (RuleEvaluation.id == AlertMatch.evaluation_id),
                    )
                    .join(
                        NetworkEvent,
                        (NetworkEvent.tenant_id == RuleEvaluation.tenant_id)
                        & (NetworkEvent.id == RuleEvaluation.event_id),
                    )
                    .where(
                        AlertMatch.tenant_id == env.auth.scope.tenant_id,
                        RuleEvaluation.tenant_id == env.auth.scope.tenant_id,
                        NetworkEvent.tenant_id == env.auth.scope.tenant_id,
                        NetworkEvent.source_session_id == UUID(source["id"]),
                    )
                    .limit(match_count + 1)
                )
            )
        assert len(found) <= match_count
        at = monotonic()
        while pending and pending[0][1] <= found:
            submitted, expected = pending.popleft()
            # Actual committed match references are observed, never ACK timestamps.
            upper_bounds.extend([at - submitted] * len(expected))
        assert all(actor.is_alive() for actor in actors)
        assert not pending or at - pending[0][0] < 30, "bounded_match_wait_exhausted"

    startup = monotonic()
    try:
        for actor in actors:
            actor.start()
        observed_pids = {ready.get(timeout=30) for _ in actors}
        assert observed_pids == {actor.pid for actor in actors}
        startup_seconds = monotonic() - startup
        first_started = monotonic()
        for offset in range(0, len(rows), 20):
            while len(pending) >= 3:
                observe()
                if len(pending) >= 3:
                    stop.wait(0.05)
            batch = rows[offset : offset + 20]
            started = monotonic()
            response = send(env, body(source, records=batch))
            admitted = monotonic()
            assert response.status_code == 200, response.text
            ack = response.json()
            assert (ack["accepted_count"], ack["duplicate_count"], ack["rejected_count"]) == (
                20,
                0,
                0,
            )
            event_ids.update(UUID(item["event_id"]) for item in ack["results"])
            ingest_seconds.append(admitted - started)
            expected = {
                (rule, f"{prefix}-{index + 1:04d}")
                for index in range(offset, offset + 20)
                for rule, position in rule_positions
                if index % 10 == position
            }
            assert len(expected) == (8 if volume else 4)
            pending.append((started, expected))
            observe()
            if offset % 200 == 180:
                print(f"capacity_run{repetition}_admitted: {offset + 20}", flush=True)
        while pending:
            observe()
            if pending:
                stop.wait(0.05)
        tail_started = monotonic()
        while True:
            with transaction(env.auth.engine) as session:
                outstanding = sum(
                    session.scalar(
                        select(func.count())
                        .select_from(model)
                        .where(
                            model.tenant_id == env.auth.scope.tenant_id,
                            model.state != finished,
                        )
                    )
                    for model, finished in [(EvaluationJob, "dispatched"), (RuleTask, "done")]
                )
            if outstanding == 0:
                break
            assert all(actor.is_alive() for actor in actors)
            assert monotonic() - tail_started < 30, "bounded_queue_wait_exhausted"
            stop.wait(0.05)
        pipeline_seconds = monotonic() - first_started
    finally:
        stop.set()
        deadline = monotonic() + 30
        for actor in actors:
            if actor.pid is not None:
                actor.join(timeout=max(0, deadline - monotonic()))
        hung = [actor for actor in actors if actor.is_alive()]
        for actor in hung:
            actor.terminate()
            actor.join(timeout=5)
        ready.close()
        ready.join_thread()
        assert not hung, "owned_worker_shutdown_timeout"
        assert all(actor.exitcode == 0 for actor in actors), "owned_worker_failed"
    assert len(upper_bounds) == match_count
    assert len(event_ids) == 1000 and complete(env, source).status_code == 200
    final = run_batch(env.auth.engine, env.auth.clock, max_jobs=200)
    assert (final.status, final.failed, final.supported_outstanding) == ("idle_supported", 0, 0)
    replay_rows = [
        {**row, "zeek_json": row["zeek_json"].replace("SyntheticCapacity", "ReplayCapacity")}
        for row in reversed(rows)
    ]
    for offset in range(0, len(replay_rows), 100):
        replay = send(env, body(source, records=replay_rows[offset : offset + 100]))
        assert replay.status_code == 200, replay.text
        ack = replay.json()
        assert (ack["accepted_count"], ack["duplicate_count"], ack["rejected_count"]) == (0, 100, 0)
        assert {UUID(item["event_id"]) for item in ack["results"]} <= event_ids
    assert run_batch(env.auth.engine, env.auth.clock).actions == 0
    with transaction(env.auth.engine) as session:
        for model, expected in [
            (NetworkEvent, 1000),
            (RuleEvaluation, 4000 if volume else 3000),
            (AlertMatch, match_count),
            (NetworkAlert, 3 if volume else 2),
            (NetworkIncident, 3 if volume else 2),
            (SourceCompletion, 1),
        ]:
            assert (
                session.scalar(
                    select(func.count())
                    .select_from(model)
                    .where(model.tenant_id == env.auth.scope.tenant_id)
                )
                == expected
            ), model.__tablename__
        stored = session.scalars(
            select(NetworkEvent).where(NetworkEvent.tenant_id == env.auth.scope.tenant_id)
        ).all()
        assert {item.id for item in stored} == event_ids
        assert {item.stable_record_key for item in stored} == {key for key, _ in reviewed}
        assert len({item.event_fingerprint for item in stored}) == 1000
        assert all(
            item.identity_confidence == "high" and item.baseline_reason == "active"
            for item in stored
        )
        assert list(
            session.execute(
                select(NetworkAlert.rule_id, NetworkAlert.match_count)
                .where(NetworkAlert.tenant_id == env.auth.scope.tenant_id)
                .order_by(NetworkAlert.rule_id)
            )
        ) == [("NET-001", 100), ("NET-002", 100)] + ([("NET-004", 200)] if volume else [])
        matched = set(
            session.execute(
                select(RuleEvaluation.rule_id, NetworkEvent.stable_record_key)
                .join(
                    NetworkEvent,
                    (NetworkEvent.tenant_id == RuleEvaluation.tenant_id)
                    & (NetworkEvent.id == RuleEvaluation.event_id),
                )
                .where(
                    RuleEvaluation.tenant_id == env.auth.scope.tenant_id,
                    NetworkEvent.tenant_id == env.auth.scope.tenant_id,
                    RuleEvaluation.outcome == "matched",
                )
            )
        )
        expected_matches = {
            (rule, f"{prefix}-{index + 1:04d}")
            for index in range(1000)
            for rule, position in rule_positions
            if index % 10 == position
        }
        assert matched == expected_matches
        if volume:
            assert policy is not None
            original = dict(reviewed)
            assert all(
                item.baseline_revision_id == policy.id
                and (item.origin_bytes, item.response_bytes)
                == (
                    original[item.stable_record_key].orig_bytes,
                    original[item.stable_record_key].resp_bytes,
                )
                for item in stored
            )
            assert dict(
                session.execute(
                    select(RuleEvaluation.reason, func.count())
                    .where(
                        RuleEvaluation.tenant_id == env.auth.scope.tenant_id,
                        RuleEvaluation.rule_id == "NET-004",
                    )
                    .group_by(RuleEvaluation.reason)
                ).all()
            ) == {
                "connection_byte_limit_exceeded": 200,
                "within_connection_byte_limit": 700,
                "connection_counters_unavailable": 100,
            }
        finalized = session.scalar(
            select(SourceWindowClock).where(
                SourceWindowClock.tenant_id == env.auth.scope.tenant_id,
                SourceWindowClock.source_session_id == UUID(source["id"]),
            )
        )
        receipt = session.scalar(
            select(SourceCompletion).where(
                SourceCompletion.tenant_id == env.auth.scope.tenant_id,
                SourceCompletion.source_session_id == UUID(source["id"]),
            )
        )
        assert finalized is not None and receipt is not None
        assert finalized.completion_id == receipt.id and finalized.finalized_at is not None
        assert finalized.watermark_at == receipt.watermark_at
        assert verify_chain(session, env.auth.scope).valid
        db_version = session.scalar(text("SHOW server_version"))
    report = {
        "run": repetition,
        "fixture_id": descriptor.fixture_id,
        "configured_volume": volume,
        "positive_matches": match_count,
        "mode": "hand_authored_fixture",
        "zeek_version": None,
        "records": 1000,
        "batch_records": 20,
        "worker_count": 4,
        "worker_startup_seconds": startup_seconds,
        "max_pending_batches": 3,
        "worker_model": "spawn_processes_existing_follow",
        "python": platform.python_version(),
        "os": platform.system(),
        "machine": platform.machine(),
        "logical_cpus": os.cpu_count(),
        "postgresql": db_version,
        "content_sha256": descriptor.content_sha256,
        "ingestion_records_per_second": 1000 / sum(ingest_seconds),
        "pipeline_records_per_second": 1000 / pipeline_seconds,
        "batch_admission_seconds_p50": percentile(ingest_seconds, 0.5),
        "batch_admission_seconds_p95": percentile(ingest_seconds, 0.95),
        "commit_to_match_upper_bound_seconds_p50": percentile(upper_bounds, 0.5),
        "commit_to_match_upper_bound_seconds_p95": percentile(upper_bounds, 0.95),
        "commit_to_match_upper_bound_seconds_max": max(upper_bounds),
        "correctness_replay_completion_audit": "passed",
    }
    print("capacity_report: " + json.dumps(report, sort_keys=True), flush=True)
    assert report["ingestion_records_per_second"] >= 20, "Local ingestion rate target missed"
    assert report["pipeline_records_per_second"] >= 20, "Local full pipeline target missed"
    assert max(upper_bounds) <= 5, "Conservative five-second post-commit bound not established"
