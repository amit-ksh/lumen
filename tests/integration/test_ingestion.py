import json
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from pathlib import Path
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from mediguard_api.audit.service import verify_chain
from mediguard_api.db import transaction
from mediguard_api.ingestion.models import EvaluationJob, IngestBatch, IngestResult, NetworkEvent
from sqlalchemy import event, func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from tests.integration.auth_support import mutation_headers
from tests.integration.sensor_support import bearer
from tests.integration.test_source_sessions import another_sensor, register

pytestmark = pytest.mark.postgres
PATH = "/api/v1/ingest/zeek/connections"
RAW = Path("data/fixtures/metadata-v1/normal.jsonl").read_text(encoding="utf-8").strip()


def row(raw=RAW, key="normal-001"):
    return {"stable_record_key": key, "zeek_json": raw}


def body(source, **overrides):
    return {
        "source_session_id": source["id"],
        "batch_id": str(uuid4()),
        "records": [row()],
        **overrides,
    }


def send(env, payload):
    return env.auth.client.post(
        PATH,
        headers={**bearer(env), "Content-Type": "application/json"},
        content=json.dumps(payload, ensure_ascii=True).encode("utf-8"),
    )


def totals(env):
    with transaction(env.auth.engine) as session:
        return tuple(
            session.scalar(
                select(func.count())
                .select_from(model)
                .where(model.tenant_id == env.auth.scope.tenant_id)
            )
            for model in (NetworkEvent, IngestBatch, IngestResult, EvaluationJob)
        )


def test_durable_indexed_mixed_receipt_and_uid_independent_retry(sensor_env):
    env = sensor_env
    source = register(env).json()["source"]
    conflict = RAW.replace('"resp_pkts":3', '"resp_pkts":4')
    assert conflict != RAW
    payload = body(
        source,
        records=[row(), row("[]"), row(RAW.replace("SyntheticC001", "FreshUID2")), row(conflict)],
    )
    key_reads = []

    def observe_key_lookup(connection, cursor, statement, parameters, context, executemany):
        sql = statement.lower()
        if "from network_events" in sql and "stable_record_key" in sql:
            key_reads.append(1)

    event.listen(env.auth.engine, "before_cursor_execute", observe_key_lookup)
    try:
        first = send(env, payload)
    finally:
        event.remove(env.auth.engine, "before_cursor_execute", observe_key_lookup)
    assert first.status_code == 200, first.text
    ack = first.json()
    assert [item["outcome"] for item in ack["results"]] == [
        "accepted",
        "rejected",
        "duplicate",
        "rejected",
    ]
    assert [item["index"] for item in ack["results"]] == [0, 1, 2, 3]
    assert (ack["accepted_count"], ack["rejected_count"], ack["duplicate_count"]) == (1, 2, 1)
    assert ack["results"][3]["event_id"] is None and ack["results"][3]["code"] == "record_conflict"
    assert len(key_reads) == 1
    assert ack["results"][0]["event_id"] == ack["results"][2]["event_id"]
    assert ack["results"][1]["event_id"] is None and ack["results"][1]["code"] == "expected_object"
    env.auth.clock.now += timedelta(seconds=30)
    payload["records"][0] = row(RAW.replace("SyntheticC001", "FreshUID3"))
    assert send(env, payload).json() == ack
    second = send(env, body(source)).json()
    assert (
        second["duplicate_count"] == 1
        and second["results"][0]["event_id"] == ack["results"][0]["event_id"]
    )
    assert totals(env) == (1, 2, 5, 1)
    assert first.headers["cache-control"] == "no-store" and "set-cookie" not in first.headers
    with transaction(env.auth.engine) as session:
        item = session.scalar(
            select(NetworkEvent).where(NetworkEvent.tenant_id == env.auth.scope.tenant_id)
        )
        assert item.observed_at == source_time(source) and item.received_at != item.observed_at
        assert item.time_quality == "skew_suspected" and item.snapshot_at == item.received_at
        assert item.source_event_id == "SyntheticC001" and item.identity_status == "unknown"
        assert item.baseline_reason == "identity_unresolved" and item.device_id is None
        assert item.origin_bytes == 0 and item.duration_ms == 125
        assert session.scalar(select(EvaluationJob.state)) == "pending"
        assert verify_chain(session, env.auth.scope).valid
    sensor = env.auth.client.get("/api/v1/sensors/" + env.sensor["id"]).json()
    assert sensor["last_seen_at"] is None and sensor["heartbeat_sequence"] == 0


def source_time(source):
    from datetime import datetime

    return datetime.fromisoformat(source["synthetic_start_at"])


@pytest.mark.parametrize(
    "raw,code",
    [
        ('{"private_extension":"rejected-sentinel"}', "invalid_connection"),
        ('{"ts":1,"ts":2}', "duplicate_json_key"),
        ('{"ts":NaN}', "nonfinite_number"),
        ("not-json", "invalid_connection"),
        ("null", "expected_object"),
        ("[[]]", "expected_object"),
        ('"' + "x" * 16382 + '"', "expected_object"),
        ('"' + "\u00e9" * 9000 + '"', "line_too_large"),
        (RAW.replace('"resp_pkts":3', '"resp_pkts":4'), "unreviewed_record"),
        (
            RAW.replace('"service":null', '"service":"http"')
            if '"service":null' in RAW
            else RAW[:-1] + ',"service":"http"}',
            "unreviewed_record",
        ),
    ],
)
def test_safe_per_row_rejections_never_store_original_input(sensor_env, caplog, raw, code):
    env = sensor_env
    source = register(env).json()["source"]
    response = send(env, body(source, records=[row(raw)]))
    assert response.status_code == 200, response.text
    assert response.json()["results"] == [
        {"index": 0, "outcome": "rejected", "code": code, "event_id": None}
    ]
    assert totals(env) == (0, 1, 1, 0)
    assert "rejected-sentinel" not in response.text and env.token not in response.text
    assert "rejected-sentinel" not in caplog.text and env.token not in caplog.text
    with transaction(env.auth.engine) as session:
        result = session.scalar(select(IngestResult))
        assert set(result.__table__.columns.keys()) == {
            "tenant_id",
            "batch_id",
            "index",
            "source_session_id",
            "outcome",
            "code",
            "event_id",
        }


def test_conflicting_event_and_batch_keys_do_not_silently_duplicate(sensor_env):
    env = sensor_env
    source = register(env).json()["source"]
    payload = body(source)
    assert send(env, payload).status_code == 200
    altered = RAW.replace('"resp_pkts":3', '"resp_pkts":4')
    assert altered != RAW
    response = send(env, body(source, records=[row(altered)]))
    assert response.json()["results"][0]["code"] == "record_conflict"
    payload["records"] = [row(altered)]
    conflict = send(env, payload)
    assert (
        conflict.status_code == 409
        and conflict.json()["error"]["code"] == "batch_identity_conflict"
    )
    assert totals(env) == (1, 2, 2, 1)


def test_unknown_keys_and_unreviewed_facts_are_rejected(sensor_env):
    env = sensor_env
    source = register(env).json()["source"]
    result = send(
        env,
        body(source, records=[row(key="other-key"), row(RAW.replace("192.0.2.11", "192.0.2.12"))]),
    )
    assert result.status_code == 200 and result.json()["rejected_count"] == 2
    assert {item["code"] for item in result.json()["results"]} == {"unreviewed_record"}
    assert totals(env) == (0, 1, 2, 0)


def test_concurrent_replay_and_intentional_source_runs(sensor_env):
    env = sensor_env
    source = register(env).json()["source"]
    payload = body(source)
    with ThreadPoolExecutor(max_workers=4) as pool:
        responses = list(pool.map(lambda _: send(env, payload), range(4)))
    assert all(item.status_code == 200 for item in responses)
    assert all(item.json() == responses[0].json() for item in responses)
    assert totals(env) == (1, 1, 1, 1)
    other = register(env, simulation_run_id=str(uuid4())).json()["source"]
    ack = send(env, body(other)).json()
    assert ack["accepted_count"] == 1
    assert ack["results"][0]["event_id"] != responses[0].json()["results"][0]["event_id"]
    assert totals(env) == (2, 2, 2, 2)


def test_response_loss_recovers_original_committed_receipt(sensor_env):
    env = sensor_env
    source = register(env).json()["source"]
    payload = body(source)

    async def drop(scope, receive, send_message):
        async def transport(message):
            if message["type"] == "http.response.start" and message["status"] == 200:
                raise ConnectionResetError("synthetic-response-loss")
            await send_message(message)

        await env.auth.app(scope, receive, transport)

    with TestClient(drop, raise_server_exceptions=False) as client:
        response = client.post(PATH, headers=bearer(env), json=payload)
    assert response.status_code == 500
    assert totals(env) == (1, 1, 1, 1)
    recovered = send(env, payload)
    assert recovered.status_code == 200 and recovered.json()["accepted_count"] == 1
    assert totals(env) == (1, 1, 1, 1)


@pytest.mark.parametrize("failure", ["audit", "commit"])
def test_failure_rolls_back_events_jobs_and_receipts(sensor_env, monkeypatch, failure):
    env = sensor_env
    source = register(env).json()["source"]
    payload = body(source)

    def fail(*args, **kwargs):
        raise SQLAlchemyError("private-failure-sentinel")

    def fail_ingestion_commit(session):
        if session.info.get("fail_ingestion_commit"):
            fail()

    if failure == "audit":
        monkeypatch.setattr("mediguard_api.ingestion.service.append_audit", fail)
    else:
        from mediguard_api.ingestion import service

        original_receipt = service.receipt

        def mark_ingestion_commit(session, batch):
            result = original_receipt(session, batch)
            session.info["fail_ingestion_commit"] = True
            return result

        monkeypatch.setattr(service, "receipt", mark_ingestion_commit)
        event.listen(Session, "before_commit", fail_ingestion_commit)
    try:
        response = send(env, payload)
    finally:
        if failure == "commit":
            event.remove(Session, "before_commit", fail_ingestion_commit)
    assert response.status_code == 503 and "private-failure-sentinel" not in response.text
    assert "results" not in response.text and totals(env) == (0, 0, 0, 0)
    monkeypatch.undo()
    assert send(env, payload).json()["accepted_count"] == 1


def test_catalog_withdrawal_preserves_retry_and_existing_event_dedup(sensor_env, monkeypatch):
    env = sensor_env
    source = register(env).json()["source"]
    payload = body(source)
    first = send(env, payload).json()

    def unavailable(*args):
        raise ValueError("private-catalog-sentinel")

    monkeypatch.setattr("mediguard_api.ingestion.service.reviewed_input", unavailable)
    assert send(env, payload).json() == first
    assert send(env, body(source)).json()["duplicate_count"] == 1
    response = send(env, body(source, records=[row(key="new-key")]))
    assert response.status_code == 503 and "private-catalog-sentinel" not in response.text
    assert totals(env) == (1, 2, 2, 1)


@pytest.mark.parametrize(
    "overrides",
    [
        {"records": []},
        {"records": [row()] * 501},
        {"schema_version": True},
        {"schema_version": 2},
        {"tenant_id": str(uuid4())},
        {"sensor_id": str(uuid4())},
        {"batch_id": "invalid"},
        {"records": [{**row(), "payload": "private-sentinel"}]},
        {"records": [row(key="invalid key")]},
        {"records": [row("x" * 16385)]},
        {"records": [row(raw={"ts": 1})]},
        {"records": [row(raw="\ud800")]},
    ],
)
def test_invalid_envelope_is_atomic(sensor_env, overrides):
    env = sensor_env
    source = register(env).json()["source"]
    response = send(env, body(source, **overrides))
    assert response.status_code in {400, 422} and "private-sentinel" not in response.text
    assert totals(env) == (0, 0, 0, 0)


def test_bounded_body_and_independent_auth(sensor_env):
    env = sensor_env
    source = register(env).json()["source"]
    assert env.auth.client.post(PATH, json=body(source)).status_code == 401
    assert (
        env.auth.client.post(
            PATH, headers=mutation_headers(env.info), json=body(source)
        ).status_code
        == 401
    )
    response = send(env, body(source, records=[row("x" * 3000)] * 400))
    assert response.status_code == 413 and totals(env) == (0, 0, 0, 0)


def test_cross_sensor_and_cross_tenant_source_ids_are_not_authority(sensor_env):
    env = sensor_env
    source = register(env).json()["source"]
    for foreign in [False, True]:
        other = another_sensor(env, foreign=foreign)
        response = env.auth.client.post(
            PATH, headers={"Authorization": "Bearer " + other["token"]}, json=body(source)
        )
        assert response.status_code == 404
    response = send(env, body({"id": str(uuid4())}))
    assert response.status_code == 404 and totals(env) == (0, 0, 0, 0)


def test_clock_rollback_does_not_rewrite_prior_receipt(sensor_env):
    env = sensor_env
    source = register(env).json()["source"]
    payload = body(source)
    first = send(env, payload).json()
    env.auth.clock.now -= timedelta(seconds=1)
    assert send(env, payload).json() == first
    assert send(env, body(source)).status_code == 503
    assert totals(env) == (1, 1, 1, 1)


def test_largest_batch_and_reordered_retry_remain_bounded_and_distinct(sensor_env):
    env = sensor_env
    source = register(env).json()["source"]
    payload = body(source, records=[row()] * 500)
    ack = send(env, payload)
    assert ack.status_code == 200
    assert (ack.json()["accepted_count"], ack.json()["duplicate_count"]) == (1, 499)
    assert len(ack.json()["results"]) == 500 and totals(env) == (1, 1, 500, 1)
    mixed = body(source, records=[row(), row("null")])
    assert send(env, mixed).status_code == 200
    mixed["records"].reverse()
    assert send(env, mixed).status_code == 409


def test_rotation_retains_original_event_credential_and_revocation_halts_batches(sensor_env):
    from mediguard_api.sources.models import SourceSession

    env = sensor_env
    source = register(env).json()["source"]
    payload = body(source)
    first = send(env, payload).json()
    path = "/api/v1/sensors/" + env.sensor["id"]
    rotated = env.auth.client.post(
        path + "/rotate-token",
        headers=mutation_headers(env.info),
        json={"version": 1, "rationale": "Synthetic ingestion credential rotation"},
    )
    assert rotated.status_code == 200
    assert send(env, payload).status_code == 401
    env.token = rotated.json()["token"]
    assert send(env, payload).json() == first
    assert send(env, body(source)).json()["duplicate_count"] == 1
    with transaction(env.auth.engine) as session:
        item = session.scalar(select(NetworkEvent))
        registered = session.scalar(select(SourceSession))
        assert item.accepted_credential_id == registered.created_credential_id
    revoked = env.auth.client.post(
        path + "/revoke-token",
        headers=mutation_headers(env.info),
        json={"version": 2, "rationale": "Synthetic ingestion credential revocation"},
    )
    assert revoked.status_code == 200 and send(env, payload).status_code == 401
    assert totals(env) == (1, 2, 2, 1)


def test_ingestion_budget_does_not_exhaust_source_or_heartbeat_budget(sensor_env):
    from tests.integration.sensor_support import heartbeat_body

    env = sensor_env
    source = register(env).json()["source"]
    payload = body(source)
    for _ in range(60):
        assert send(env, payload).status_code == 200
    exhausted = send(env, payload)
    assert exhausted.status_code == 429 and int(exhausted.headers["retry-after"]) > 0
    assert register(env).status_code == 200
    assert (
        env.auth.client.post(
            "/api/v1/sensor/heartbeat", headers=bearer(env), json=heartbeat_body()
        ).status_code
        == 200
    )
    assert totals(env) == (1, 1, 1, 1)


def test_ingestion_and_revocation_have_one_valid_serial_order(sensor_env):
    env = sensor_env
    source = register(env).json()["source"]
    payload = body(source)

    def act(operation):
        if operation == "ingest":
            return send(env, payload)
        return env.auth.client.post(
            "/api/v1/sensors/" + env.sensor["id"] + "/revoke-token",
            headers=mutation_headers(env.info),
            json={"version": 1, "rationale": "Synthetic ingestion revocation race"},
        )

    with ThreadPoolExecutor(max_workers=2) as pool:
        ingested, revoked = list(pool.map(act, ["ingest", "revoke"]))
    assert revoked.status_code == 200 and ingested.status_code in {200, 401}
    expected = int(ingested.status_code == 200)
    assert totals(env) == (expected,) * 4
    assert send(env, payload).status_code == 401
