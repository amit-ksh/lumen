import httpx
import pytest
from mediguard_api.db import transaction
from mediguard_api.ingestion.models import EvaluationJob, NetworkEvent
from mediguard_api.sources.models import SourceCompletion
from mediguard_forwarder.engine import Forwarder
from mediguard_forwarder.errors import ForwarderError, Retryable
from mediguard_forwarder.state import Store
from mediguard_forwarder.transport import Transport
from pydantic import SecretStr
from sqlalchemy import func, select

from tests.integration.test_ingestion import RAW

pytestmark = pytest.mark.postgres


def runner(env, tmp_path, *, callback=None):
    def handle(request):
        if callback:
            altered = callback(request)
            if altered is not None:
                return altered
        result = env.auth.client.request(
            request.method,
            request.url.path,
            headers={
                key: value
                for key, value in request.headers.items()
                if key.lower() in {"authorization", "content-type", "accept"}
            },
            content=request.read(),
        )
        return httpx.Response(
            result.status_code, headers=dict(result.headers), content=result.content
        )

    transport = Transport(
        "http://127.0.0.1:8000",
        SecretStr(env.token),
        client=httpx.Client(transport=httpx.MockTransport(handle)),
    )
    path = tmp_path / "synthetic.jsonl"
    if not path.exists():
        path.write_text(RAW + "\n", encoding="utf-8")
    store = Store(tmp_path / "state")
    return Forwarder(transport, store, path, "metadata-v1-normal")


def totals(env):
    with transaction(env.auth.engine) as session:
        return tuple(
            session.scalar(
                select(func.count())
                .select_from(model)
                .where(model.tenant_id == env.auth.scope.tenant_id)
            )
            for model in (NetworkEvent, SourceCompletion, EvaluationJob)
        )


def test_fixture_to_api_postgres_completion_and_restart_are_real(sensor_env, tmp_path):
    forwarder = runner(sensor_env, tmp_path)
    first = forwarder.start()
    accepted = forwarder.step(first)
    assert accepted.offset > 0 and accepted.pending is None and accepted.completion_id is None
    finished = forwarder.step(accepted)
    assert finished.completion_id is not None and totals(sensor_env) == (1, 1, 2)
    recovered = runner(sensor_env, tmp_path)
    assert recovered.start() == finished
    assert recovered.step(finished) == finished
    assert totals(sensor_env) == (1, 1, 2)
    assert sensor_env.token not in forwarder.store.path.read_text()


def test_response_loss_retains_pending_key_and_recovers_committed_event(
    sensor_env, tmp_path, monkeypatch
):
    forwarder = runner(sensor_env, tmp_path)
    state = forwarder.start()
    original = forwarder.transport.ingest
    keys = []

    def lost(payload):
        keys.append(payload.batch_id)
        original(payload)
        raise Retryable("transport_unknown")

    monkeypatch.setattr(forwarder.transport, "ingest", lost)
    # Avoid real backoff in this explicit lost-response test.
    monkeypatch.setattr("mediguard_forwarder.engine.retry", lambda operation, **kwargs: operation())
    with pytest.raises(Retryable):
        forwarder.step(state)
    pending = forwarder.store.load()
    assert pending.pending is not None and pending.offset == 0 and totals(sensor_env) == (1, 0, 1)
    restarted = runner(sensor_env, tmp_path)
    recovered = restarted.step(restarted.start())
    assert recovered.pending is None and recovered.offset > 0
    assert pending.pending.batch_id == keys[0]
    assert totals(sensor_env) == (1, 0, 1)


def test_auth_halt_preserves_pending_position(sensor_env, tmp_path):
    def reject(request):
        if request.url.path.endswith("/connections"):
            return httpx.Response(401, json={"error": "private-sentinel"})

    forwarder = runner(sensor_env, tmp_path, callback=reject)
    state = forwarder.start()
    with pytest.raises(ForwarderError, match="authentication_halted"):
        forwarder.step(state)
    saved = forwarder.store.load()
    assert saved.offset == 0 and saved.pending is not None
    assert totals(sensor_env) == (0, 0, 0)


def test_malformed_rows_are_durably_quarantined_without_original_text_or_false_completion(
    sensor_env, tmp_path
):
    forwarder = runner(sensor_env, tmp_path)
    forwarder.path.write_text('{"private_extension":"secret-row-sentinel"}\n', encoding="utf-8")
    state = forwarder.step(forwarder.start())
    assert state.offset > 0 and state.quarantine_count == 1
    assert forwarder.step(state).completion_id is None and totals(sensor_env) == (0, 0, 0)
    files = list(forwarder.store.quarantine.iterdir())
    assert len(files) == 1
    text = files[0].read_text()
    assert "secret-row-sentinel" not in text and "private_extension" not in text
    assert '"reason":"invalid_connection"' in text


def test_checkpoint_replace_failure_replays_committed_event_safely(
    sensor_env, tmp_path, monkeypatch
):
    forwarder = runner(sensor_env, tmp_path)
    state = forwarder.start()
    original = forwarder.store.save

    def fail_after_ack(updated):
        if updated.offset:
            raise OSError("synthetic-disk-full")
        original(updated)

    monkeypatch.setattr(forwarder.store, "save", fail_after_ack)
    with pytest.raises(OSError):
        forwarder.step(state)
    assert forwarder.store.load().pending is not None and totals(sensor_env) == (1, 0, 1)
    recovered = runner(sensor_env, tmp_path)
    result = recovered.step(recovered.start())
    assert result.offset > 0 and totals(sensor_env) == (1, 0, 1)


def test_pending_input_mutation_halts_and_full_file_rotation_replays_without_duplicates(
    sensor_env, tmp_path, monkeypatch
):
    forwarder = runner(sensor_env, tmp_path)
    state = forwarder.start()

    def lose(payload):
        raise Retryable("transport_unknown")

    monkeypatch.setattr(forwarder.transport, "ingest", lose)
    monkeypatch.setattr("mediguard_forwarder.engine.retry", lambda operation, **kwargs: operation())
    with pytest.raises(Retryable):
        forwarder.step(state)
    forwarder.path.write_text(RAW.replace("SyntheticC001", "OtherUIDX") + "\n", encoding="utf-8")
    restarted = runner(sensor_env, tmp_path)
    with pytest.raises(ForwarderError, match="pending_input_changed"):
        restarted.step(restarted.start())


def test_completed_file_rename_epoch_uses_same_source_and_server_dedup(sensor_env, tmp_path):
    forwarder = runner(sensor_env, tmp_path)
    state = forwarder.step(forwarder.step(forwarder.start()))
    assert state.completion_id is not None
    forwarder.path.rename(forwarder.path.with_suffix(".old"))
    forwarder.path.write_text(RAW.replace("SyntheticC001", "FreshUIDX") + "\n", encoding="utf-8")
    replay = forwarder.step(state)
    assert replay.generation != state.generation and replay.source.id == state.source.id
    final = forwarder.step(replay)
    assert final.completion_id == state.completion_id and totals(sensor_env) == (1, 1, 2)


def test_fresh_local_state_recovers_an_already_completed_source(sensor_env, tmp_path):
    first = runner(sensor_env, tmp_path)
    completed = first.step(first.step(first.start()))
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    second = runner(sensor_env, elsewhere)
    recovered = second.step(second.step(second.start()))
    assert recovered.completion_id == completed.completion_id
    assert recovered.completion_key == completed.completion_key
    assert totals(sensor_env) == (1, 1, 2)


def test_deterministic_413_split_uses_real_indexed_api_outcomes(sensor_env, tmp_path):
    import json
    from uuid import uuid4, uuid5

    from mediguard_contracts.machine import IngestRow

    keys = []

    def split(request):
        if request.url.path.endswith("/connections"):
            data = json.loads(request.read())
            keys.append(data["batch_id"])
            if len(data["records"]) > 1:
                return httpx.Response(413)

    forwarder = runner(sensor_env, tmp_path, callback=split)
    state = forwarder.start()
    batch = uuid4()
    rows = [(index, IngestRow(stable_record_key="normal-001", zeek_json=RAW)) for index in range(2)]
    assert forwarder._send(state, batch, rows) == {}
    assert keys == [str(batch), str(uuid5(batch, "left")), str(uuid5(batch, "right"))]
    assert totals(sensor_env) == (1, 0, 1)
    assert forwarder._send(state, batch, rows) == {}
    assert totals(sensor_env) == (1, 0, 1)


def test_quarantine_failure_cannot_advance_and_restart_does_not_duplicate_quarantine(
    sensor_env, tmp_path, monkeypatch
):
    forwarder = runner(sensor_env, tmp_path)
    forwarder.path.write_bytes(b"invalid-synthetic-line\n")
    state = forwarder.start()
    original = forwarder.store.save

    def fail_checkpoint(updated):
        if updated.offset:
            raise OSError("synthetic-disk-full")
        original(updated)

    monkeypatch.setattr(forwarder.store, "save", fail_checkpoint)
    with pytest.raises(OSError):
        forwarder.step(state)
    assert (
        forwarder.store.load().offset == 0 and len(list(forwarder.store.quarantine.iterdir())) == 1
    )
    restarted = runner(sensor_env, tmp_path)
    recovered = restarted.step(restarted.start())
    assert recovered.quarantine_count == 1 and len(list(restarted.store.quarantine.iterdir())) == 1


def test_partial_and_truncated_file_recover_only_as_full_fixture_generation(sensor_env, tmp_path):
    forwarder = runner(sensor_env, tmp_path)
    forwarder.path.write_text(RAW, encoding="utf-8")
    state = forwarder.start()
    assert forwarder.step(state) == state and totals(sensor_env) == (0, 0, 0)
    with forwarder.path.open("ab") as handle:
        handle.write(b"\n")
    sent = forwarder.step(state)
    assert sent.offset > 0 and totals(sensor_env) == (1, 0, 1)
    forwarder.path.write_bytes(b"")
    truncated = forwarder.step(sent)
    assert (
        truncated.generation != sent.generation
        and truncated.offset == 0
        and truncated.completion_id is None
    )
    forwarder.path.write_text(RAW + "\n", encoding="utf-8")
    final = forwarder.step(forwarder.step(truncated))
    assert final.completion_id is not None and totals(sensor_env) == (1, 1, 2)


def test_pending_rename_is_drained_from_explicit_rotation_suffix(sensor_env, tmp_path, monkeypatch):
    forwarder = runner(sensor_env, tmp_path)
    state = forwarder.start()

    def lose(payload):
        raise Retryable("transport_unknown")

    monkeypatch.setattr(forwarder.transport, "ingest", lose)
    monkeypatch.setattr("mediguard_forwarder.engine.retry", lambda operation, **kwargs: operation())
    with pytest.raises(Retryable):
        forwarder.step(state)
    forwarder.path.rename(forwarder.path.with_name(forwarder.path.name + ".1"))
    forwarder.path.write_text(RAW.replace("SyntheticC001", "NewUID") + "\n", encoding="utf-8")
    restarted = runner(sensor_env, tmp_path)
    drained = restarted.step(restarted.start())
    assert drained.offset > 0 and drained.pending is None and totals(sensor_env) == (1, 0, 1)
    replay = restarted.step(drained)
    assert replay.generation != drained.generation and totals(sensor_env) == (1, 0, 1)


def test_forwarder_contact_is_explicit_fixture_diagnostics_and_lost_ack_retry_is_same_receipt(
    sensor_env, tmp_path, monkeypatch
):
    forwarder = runner(sensor_env, tmp_path)
    state = forwarder.start()
    original = forwarder.transport.heartbeat
    ids = []

    def lost(payload):
        ids.append(payload.heartbeat_id)
        original(payload)
        raise Retryable("transport_unknown")

    monkeypatch.setattr(forwarder.transport, "heartbeat", lost)
    monkeypatch.setattr("mediguard_forwarder.engine.retry", lambda operation, **kwargs: operation())
    with pytest.raises(Retryable):
        forwarder.pulse(state)
    saved = forwarder.store.load()
    assert saved.pending_heartbeat.heartbeat_id == ids[0]
    first = sensor_env.auth.client.get("/api/v1/sensors/" + sensor_env.sensor["id"]).json()
    from datetime import timedelta

    sensor_env.auth.clock.now += timedelta(seconds=30)
    recovered = runner(sensor_env, tmp_path)
    confirmed = recovered.pulse(recovered.start())
    assert confirmed.pending_heartbeat is None
    after = sensor_env.auth.client.get("/api/v1/sensors/" + sensor_env.sensor["id"]).json()
    assert (
        after["last_seen_at"] == first["last_seen_at"]
        and after["heartbeat_sequence"] == first["heartbeat_sequence"] == 1
    )
    assert after["reported_diagnostics"]["reported_capture_state"] == "not_applicable"
    assert after["reported_diagnostics"]["zeek_version"] is None


def test_429_deadline_prevents_an_immediate_restart_from_sending_requests(sensor_env, tmp_path):
    requests = []

    def limited(request):
        requests.append(request.url.path)
        if request.url.path.endswith("/connections"):
            return httpx.Response(429, headers={"Retry-After": "600"})

    forwarder = runner(sensor_env, tmp_path, callback=limited)
    state = forwarder.start()
    with pytest.raises(Retryable, match="rate_limited"):
        forwarder.step(state)
    assert forwarder.store.load().offset == 0 and forwarder.store.load().pending is not None
    requests.clear()
    restarted = runner(sensor_env, tmp_path, callback=limited)
    with pytest.raises(Retryable, match="backoff_active"):
        restarted.start()
    assert requests == [] and totals(sensor_env) == (0, 0, 0)
