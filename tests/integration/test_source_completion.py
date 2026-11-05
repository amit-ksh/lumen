import hashlib
import json
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest
from alembic import command
from fastapi.testclient import TestClient
from mediguard_api.audit.service import verify_chain
from mediguard_api.db import transaction
from mediguard_api.ingestion.models import EvaluationJob, NetworkEvent
from mediguard_api.sensors.models import SensorCredential
from mediguard_api.sources.models import SourceCompletion
from sqlalchemy import delete, event, func, select, text, update
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from tests.conftest import migration_config
from tests.integration.auth_support import mutation_headers
from tests.integration.sensor_support import bearer, heartbeat_body
from tests.integration.test_ingestion import RAW, body, row, send
from tests.integration.test_source_sessions import another_sensor, register
from tests.integration.window_support import legacy_input

pytestmark = pytest.mark.postgres


def path(source, *, read=False):
    return (
        "/api/v1/sensor/source-sessions/" + source["id"] + ("/completion" if read else "/complete")
    )


def complete(env, source, key=None, **overrides):
    return env.auth.client.post(
        path(source),
        headers=bearer(env),
        json={
            "completion_key": str(key or uuid4()),
            **overrides,
        },
    )


def ready(env, **overrides):
    source = register(env, **overrides).json()["source"]
    assert send(env, body(source)).status_code == 200
    return source


def counts(env):
    with transaction(env.auth.engine) as session:
        return (
            session.scalar(
                select(func.count())
                .select_from(SourceCompletion)
                .where(SourceCompletion.tenant_id == env.auth.scope.tenant_id)
            ),
            session.scalar(
                select(func.count())
                .select_from(EvaluationJob)
                .where(
                    EvaluationJob.tenant_id == env.auth.scope.tenant_id,
                    EvaluationJob.kind == "source_completed",
                )
            ),
            verify_chain(session, env.auth.scope).checked_count,
        )


def test_completion_is_immutable_server_derived_and_not_heartbeat(sensor_env):
    env = sensor_env
    source = ready(env)
    before = counts(env)
    key = uuid4()
    completed = complete(env, source, key)
    assert completed.status_code == 200, completed.text
    result = completed.json()
    assert result["source_session_id"] == source["id"] and result["completion_key"] == str(key)
    assert result["accepted_count"] == source["record_count"] == 1
    assert result["clock_basis"] == "registered_fixture"
    assert result["watermark_at"] == source["synthetic_end_at"]
    assert result["synthetic_start_at"] == source["synthetic_start_at"]
    assert result["completed_at"] != result["watermark_at"]
    env.auth.clock.now += timedelta(seconds=30)
    assert complete(env, source, key).json() == result
    assert env.auth.client.get(path(source, read=True), headers=bearer(env)).json() == result
    assert complete(env, source).status_code == 409
    assert counts(env) == (1, 1, before[2] + 1)
    assert (
        completed.headers["cache-control"] == "no-store" and "set-cookie" not in completed.headers
    )
    assert env.token not in completed.text
    with transaction(env.auth.engine) as session:
        item = session.scalar(select(NetworkEvent))
        assert item.clock_basis == "registered_fixture" and item.time_quality == "skew_suspected"
        facts = [
            1,
            source["manifest_sha256"],
            source["content_sha256"],
            [[item.stable_record_key, item.record_hash]],
        ]
        assert (
            result["facts_sha256"]
            == hashlib.sha256(json.dumps(facts, separators=(",", ":")).encode()).hexdigest()
        )
        jobs = list(session.scalars(select(EvaluationJob)))
        assert len(jobs) == 2 and {job.kind for job in jobs} == {
            "event_ingested",
            "source_completed",
        }
        assert all(job.state == "pending" for job in jobs)
        assert all((job.event_id is not None) == (job.kind == "event_ingested") for job in jobs)
        assert verify_chain(session, env.auth.scope).valid
    sensor = env.auth.client.get("/api/v1/sensors/" + env.sensor["id"]).json()
    assert sensor["last_seen_at"] is None and sensor["heartbeat_sequence"] == 0


def test_incomplete_source_and_rejected_rows_cannot_advance_watermark(sensor_env):
    env = sensor_env
    source = register(env).json()["source"]
    before = counts(env)
    assert complete(env, source).status_code == 409
    assert env.auth.client.get(path(source, read=True), headers=bearer(env)).status_code == 404
    assert send(env, body(source, records=[row("null")])).json()["rejected_count"] == 1
    assert complete(env, source).json()["error"]["code"] == "source_incomplete"
    assert counts(env) == (0, 0, before[2] + 1)


def test_completion_closes_new_records_but_preserves_receipts_and_event_duplicates(sensor_env):
    env = sensor_env
    source = register(env).json()["source"]
    payload = body(source)
    first = send(env, payload).json()
    assert complete(env, source).status_code == 200
    assert send(env, payload).json() == first
    assert send(env, body(source)).json()["duplicate_count"] == 1
    result = send(
        env,
        body(
            source,
            records=[
                row(key="new-key"),
                row("null"),
                row(RAW.replace('"resp_pkts":3', '"resp_pkts":4')),
            ],
        ),
    ).json()
    assert [item["code"] for item in result["results"]] == [
        "source_completed",
        "expected_object",
        "record_conflict",
    ]


def test_source_completion_retries_survive_catalog_withdrawal(sensor_env, monkeypatch):
    env = sensor_env
    source = ready(env)

    def unavailable(*args):
        raise ValueError("private-catalog-sentinel")

    monkeypatch.setattr("mediguard_api.ingestion.service.reviewed_input", unavailable)
    key = uuid4()
    first = complete(env, source, key)
    assert first.status_code == 200
    assert complete(env, source, key).json() == first.json()


def test_concurrent_completion_and_ingestion_have_consistent_serial_order(sensor_env):
    env = sensor_env
    source = register(env).json()["source"]
    key = uuid4()
    with ThreadPoolExecutor(max_workers=2) as pool:
        ingested, completed = list(
            pool.map(
                lambda action: (
                    send(env, body(source)) if action == "ingest" else complete(env, source, key)
                ),
                ["ingest", "complete"],
            )
        )
    assert ingested.status_code == 200 and completed.status_code in {200, 409}
    first = complete(env, source, key)
    assert first.status_code == 200
    with ThreadPoolExecutor(max_workers=4) as pool:
        retries = list(pool.map(lambda _: complete(env, source, key), range(4)))
    assert all(
        response.status_code == 200 and response.json() == first.json() for response in retries
    )
    assert counts(env)[:2] == (1, 1)


def test_transport_loss_recovers_completion_after_commit(sensor_env):
    env = sensor_env
    source, key = ready(env), uuid4()
    before = counts(env)

    async def drop(scope, receive, send_message):
        async def transport(message):
            if message["type"] == "http.response.start" and message["status"] == 200:
                raise ConnectionResetError("synthetic-completion-loss")
            await send_message(message)

        await env.auth.app(scope, receive, transport)

    with TestClient(drop, raise_server_exceptions=False) as client:
        response = client.post(path(source), headers=bearer(env), json={"completion_key": str(key)})
    assert response.status_code == 500
    assert counts(env) == (1, 1, before[2] + 1)
    recovered = complete(env, source, key)
    assert recovered.status_code == 200 and counts(env) == (1, 1, before[2] + 1)


@pytest.mark.parametrize("failure", ["audit", "commit"])
def test_completion_audit_or_post_write_commit_failure_is_atomic(sensor_env, monkeypatch, failure):
    env = sensor_env
    source = ready(env)
    before = counts(env)

    def fail(*args, **kwargs):
        raise SQLAlchemyError("private-completion-sentinel")

    def fail_commit(session):
        if session.info.get("completion_written"):
            fail()

    if failure == "audit":
        monkeypatch.setattr("mediguard_api.sources.completion.append_audit", fail)
    else:
        from mediguard_api.sources import completion

        original_audit = completion.append_audit

        def mark_written(session, *args, **kwargs):
            original_audit(session, *args, **kwargs)
            session.info["completion_written"] = True

        monkeypatch.setattr(completion, "append_audit", mark_written)
        event.listen(Session, "before_commit", fail_commit)
    try:
        response = complete(env, source)
    finally:
        if failure == "commit":
            event.remove(Session, "before_commit", fail_commit)
    assert response.status_code == 503 and "private-completion-sentinel" not in response.text
    assert counts(env) == before
    monkeypatch.undo()
    assert complete(env, source).status_code == 200


@pytest.mark.parametrize(
    "overrides",
    [
        {"schema_version": True},
        {"schema_version": 2},
        {"completion_key": "invalid"},
        {"tenant_id": str(uuid4())},
        {"sensor_id": str(uuid4())},
        {"accepted_count": 1},
        {"watermark_at": "2026-11-05T12:00:00Z"},
        {"status": "completed"},
    ],
)
def test_completion_cannot_accept_sender_authority_or_results(sensor_env, overrides):
    env = sensor_env
    source = ready(env)
    before = counts(env)
    assert complete(env, source, **overrides).status_code == 422
    assert counts(env) == before


def test_source_ownership_cookie_denial_and_body_bounds(sensor_env):
    env = sensor_env
    source = ready(env)
    assert (
        env.auth.client.post(
            path(source), headers=mutation_headers(env.info), json={"completion_key": str(uuid4())}
        ).status_code
        == 401
    )
    assert env.auth.client.get(path(source, read=True)).status_code == 401
    for foreign in [False, True]:
        other = another_sensor(env, foreign=foreign)
        headers = {"Authorization": "Bearer " + other["token"]}
        assert (
            env.auth.client.post(
                path(source), headers=headers, json={"completion_key": str(uuid4())}
            ).status_code
            == 404
        )
        assert env.auth.client.get(path(source, read=True), headers=headers).status_code == 404
    assert (
        env.auth.client.post(
            path(source),
            headers={**bearer(env), "Content-Type": "application/json"},
            content=b" " * 4097,
        ).status_code
        == 413
    )
    assert complete(env, {"id": str(uuid4())}).status_code == 404


def test_clock_regression_does_not_change_prior_completion(sensor_env):
    env = sensor_env
    source = ready(env)
    env.auth.clock.now -= timedelta(seconds=1)
    assert complete(env, source).status_code == 503
    env.auth.clock.now += timedelta(seconds=2)
    key = uuid4()
    first = complete(env, source, key).json()
    env.auth.clock.now -= timedelta(seconds=10)
    assert complete(env, source, key).json() == first


@pytest.mark.parametrize(
    "change",
    [
        {"tenant_id": uuid4()},
        {"sensor_id": uuid4()},
        {"source_session_id": uuid4()},
        {"completed_credential_id": uuid4()},
        {"accepted_count": 0},
        {"accepted_count": 2},
        {"schema_version": 2},
        {"digest_version": 2},
        {"clock_basis": "wall_clock"},
        {"facts_sha256": "invalid"},
        {"watermark_at": datetime(2030, 1, 1, tzinfo=UTC)},
        {"synthetic_start_at": datetime(1900, 1, 1, tzinfo=UTC)},
    ],
)
def test_completion_database_constraints_and_manifest_count_binding(sensor_env, change):
    env = sensor_env
    source = ready(env)
    assert complete(env, source).status_code == 200
    with pytest.raises(IntegrityError):
        with transaction(env.auth.engine) as session:
            session.execute(
                update(SourceCompletion)
                .where(SourceCompletion.tenant_id == env.auth.scope.tenant_id)
                .values(**change)
            )


def test_completion_job_same_source_binding_and_downgrade_protect_evidence(sensor_env, monkeypatch):
    env = sensor_env
    with legacy_input(env, monkeypatch):
        source = ready(env)
        assert complete(env, source).status_code == 200
        other = ready(env, simulation_run_id=str(uuid4()))
    with pytest.raises(IntegrityError):
        with transaction(env.auth.engine) as session:
            session.execute(
                update(EvaluationJob)
                .where(
                    EvaluationJob.tenant_id == env.auth.scope.tenant_id,
                    EvaluationJob.kind == "source_completed",
                )
                .values(source_session_id=UUID(other["id"]))
            )
    with pytest.raises(IntegrityError):
        with transaction(env.auth.engine) as session:
            session.execute(
                delete(SourceCompletion).where(
                    SourceCompletion.tenant_id == env.auth.scope.tenant_id
                )
            )
    with pytest.raises(RuntimeError, match="completed source evidence"):
        with env.auth.engine.begin() as connection:
            command.downgrade(migration_config(connection), "0009_metadata_ingestion")
    assert env.auth.client.get(path(source, read=True), headers=bearer(env)).status_code == 200


def test_rotated_credentials_recover_receipt_and_revoked_credentials_cannot_read_it(sensor_env):
    env = sensor_env
    source, key = ready(env), uuid4()
    first = complete(env, source, key).json()
    sensor_path = "/api/v1/sensors/" + env.sensor["id"]
    rotated = env.auth.client.post(
        sensor_path + "/rotate-token",
        headers=mutation_headers(env.info),
        json={"version": 1, "rationale": "Synthetic completion token rotation"},
    )
    assert rotated.status_code == 200 and complete(env, source, key).status_code == 401
    env.token = rotated.json()["token"]
    assert complete(env, source, key).json() == first
    assert env.auth.client.get(path(source, read=True), headers=bearer(env)).json() == first
    revoked = env.auth.client.post(
        sensor_path + "/revoke-token",
        headers=mutation_headers(env.info),
        json={"version": 2, "rationale": "Synthetic completion token revocation"},
    )
    assert revoked.status_code == 200
    assert complete(env, source, key).status_code == 401
    assert env.auth.client.get(path(source, read=True), headers=bearer(env)).status_code == 401


def test_same_tenant_foreign_credential_does_not_bind_to_completion(sensor_env):
    env = sensor_env
    source = ready(env)
    assert complete(env, source).status_code == 200
    other = another_sensor(env)
    with transaction(env.auth.engine) as session:
        credential = session.scalar(
            select(SensorCredential.id).where(
                SensorCredential.tenant_id == env.auth.scope.tenant_id,
                SensorCredential.sensor_id == UUID(other["sensor"]["id"]),
            )
        )
    with pytest.raises(IntegrityError):
        with transaction(env.auth.engine) as session:
            session.execute(
                update(SourceCompletion)
                .where(SourceCompletion.tenant_id == env.auth.scope.tenant_id)
                .values(completed_credential_id=credential)
            )


def test_completed_source_jobs_cannot_reference_other_event_or_missing_completion(sensor_env):
    env = sensor_env
    source = ready(env)
    assert complete(env, source).status_code == 200
    with transaction(env.auth.engine) as session:
        event_id = session.scalar(select(NetworkEvent.id))
    for change in [
        {"event_id": event_id},
        {"completion_id": None},
        {"kind": "event_ingested"},
        {"state": "done"},
    ]:
        with pytest.raises(IntegrityError):
            with transaction(env.auth.engine) as session:
                session.execute(
                    update(EvaluationJob)
                    .where(
                        EvaluationJob.tenant_id == env.auth.scope.tenant_id,
                        EvaluationJob.kind == "source_completed",
                    )
                    .values(**change)
                )


def test_latest_event_receive_time_is_a_completion_clock_guard(sensor_env):
    env = sensor_env
    source = register(env).json()["source"]
    env.auth.clock.now += timedelta(seconds=10)
    assert send(env, body(source)).status_code == 200
    env.auth.clock.now -= timedelta(seconds=5)
    assert complete(env, source).status_code == 503
    assert counts(env)[:2] == (0, 0)


def test_event_interval_mismatch_does_not_publish_a_watermark(sensor_env):
    env = sensor_env
    source = ready(env)
    before = counts(env)
    with transaction(env.auth.engine) as session:
        session.execute(
            update(NetworkEvent)
            .where(NetworkEvent.tenant_id == env.auth.scope.tenant_id)
            .values(observed_at=env.auth.clock())
        )
    response = complete(env, source)
    assert (
        response.status_code == 503
        and response.json()["error"]["code"] == "source_evidence_unavailable"
    )
    assert counts(env) == before


def test_completion_budget_keeps_ingestion_and_heartbeat_available(sensor_env):
    env = sensor_env
    source, key = ready(env), uuid4()
    for _ in range(59):
        assert complete(env, source, key).status_code == 200
    limited = complete(env, source, key)
    assert limited.status_code == 429 and int(limited.headers["retry-after"]) > 0
    assert send(env, body(source)).json()["duplicate_count"] == 1
    assert (
        env.auth.client.post(
            "/api/v1/sensor/heartbeat", headers=bearer(env), json=heartbeat_body()
        ).status_code
        == 200
    )


def test_competing_completion_keys_and_revocation_have_consistent_outcomes(sensor_env):
    env = sensor_env
    source = ready(env)
    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = list(pool.map(lambda _: complete(env, source), range(2)))
    assert sorted(response.status_code for response in outcomes) == [200, 409]
    second = ready(env, simulation_run_id=str(uuid4()))

    def act(operation):
        if operation == "complete":
            return complete(env, second)
        return env.auth.client.post(
            "/api/v1/sensors/" + env.sensor["id"] + "/revoke-token",
            headers=mutation_headers(env.info),
            json={"version": 1, "rationale": "Synthetic completion revocation race"},
        )

    with ThreadPoolExecutor(max_workers=2) as pool:
        completed, revoked = list(pool.map(act, ["complete", "revoke"]))
    assert revoked.status_code == 200 and completed.status_code in {200, 401}
    assert counts(env)[:2] == (1 + int(completed.status_code == 200),) * 2


def test_prior_event_jobs_gain_explicit_kind_and_fixture_clock_without_rewriting_facts(
    sensor_env, monkeypatch
):
    env = sensor_env
    with legacy_input(env, monkeypatch):
        source = ready(env)
    event_sql = text(
        "SELECT id, source_event_id, event_fingerprint, record_hash, observed_at, received_at, "
        "snapshot_at, mapping_revision_id, baseline_revision_id, time_quality FROM network_events"
    )
    job_sql = text("SELECT id, event_id, source_session_id, state, created_at FROM evaluation_jobs")
    with env.auth.engine.begin() as connection:
        events_before = list(connection.execute(event_sql))
        jobs_before = list(connection.execute(job_sql))
        command.downgrade(migration_config(connection), "0009_metadata_ingestion")
        assert list(connection.execute(event_sql)) == events_before
        assert list(connection.execute(job_sql)) == jobs_before
        command.upgrade(migration_config(connection), "head")
        command.check(migration_config(connection))
        assert list(connection.execute(event_sql)) == events_before
        assert list(connection.execute(job_sql)) == jobs_before
    with transaction(env.auth.engine) as session:
        item = session.scalar(select(NetworkEvent))
        job = session.scalar(select(EvaluationJob))
        assert item.clock_basis == "registered_fixture" and item.time_quality == "skew_suspected"
        assert job.kind == "event_ingested" and job.completion_id is None
    assert complete(env, source).status_code == 200
