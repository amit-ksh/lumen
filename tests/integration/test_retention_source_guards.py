"""Existing machine APIs fail closed for a persisted source expiry marker."""

import subprocess
import sys
from dataclasses import replace
from time import monotonic, sleep
from urllib.parse import urlsplit
from uuid import UUID, uuid4

import pytest
from mediguard_api.audit.service import verify_chain
from mediguard_api.db import Base, transaction
from mediguard_api.detection.models import RuleTask
from mediguard_api.detection.temporal_models import SourceWindowClock
from mediguard_api.ingestion.models import EvaluationJob, IngestBatch
from mediguard_api.retention.models import RetentionRun
from mediguard_forwarder.engine import Forwarder
from mediguard_forwarder.errors import ForwarderError
from mediguard_forwarder.state import Store
from mediguard_forwarder.transport import Transport
from mediguard_runtime.private_files import ensure_private_directory, write_private_once
from pydantic import SecretStr
from sqlalchemy import event, func, select, text
from sqlalchemy.exc import OperationalError

from scripts.app_e2e import browser_environment
from tests.integration.auth_support import mutation_headers
from tests.integration.process_support import prepare_cli_workspace
from tests.integration.sensor_support import bearer
from tests.integration.test_forwarder import runner
from tests.integration.test_forwarder_tcp import tcp_ingestion_ack as tcp_ingestion_ack
from tests.integration.test_forwarder_tcp import tcp_pipeline as tcp_pipeline
from tests.integration.test_ingestion import RAW, body, send
from tests.integration.test_retention_storage import run_values
from tests.integration.test_retention_storage import source_storage as source_storage
from tests.integration.test_source_completion import complete, path
from tests.integration.test_source_sessions import another_sensor, register

pytestmark = pytest.mark.postgres


def mark_expired(fixture, state="pending"):
    env, source, completion = fixture
    values = run_values(fixture)
    if state == "done":
        values.update(state="done", phase=9, finished_at=values["fenced_at"])
    elif state == "failed":
        values.update(state="failed", error_code="evaluation_failed")
    with transaction(env.auth.engine) as session:
        session.add(RetentionRun(**values))


def domain_snapshot(env):
    with env.auth.engine.connect() as connection:
        return {
            table.name: connection.execute(select(table).order_by(*table.primary_key.columns)).all()
            for table in Base.metadata.sorted_tables
            if table.name != "auth_rate_buckets"
        }


def request_operation(env, source, completion, operation):
    if operation == "register":
        return register(env)
    elif operation == "source":
        return env.auth.client.get(
            "/api/v1/sensor/source-sessions/" + source["id"], headers=bearer(env)
        )
    elif operation == "completion":
        return env.auth.client.get(path(source, read=True), headers=bearer(env))
    elif operation == "complete":
        return complete(env, source, completion["completion_key"])
    else:
        with transaction(env.auth.engine) as session:
            batch = session.scalar(
                select(IngestBatch).where(
                    IngestBatch.tenant_id == env.auth.scope.tenant_id,
                    IngestBatch.source_session_id == UUID(source["id"]),
                )
            )
            batch_id = str(batch.batch_key)
        return send(env, body(source, batch_id=batch_id))


@pytest.mark.parametrize("state", ["pending", "failed", "done"])
@pytest.mark.parametrize("operation", ["register", "source", "completion", "complete", "ingest"])
def test_expired_source_operations_never_return_metadata_or_old_acknowledgements(
    source_storage, state, operation
):
    env, source, completion = source_storage
    mark_expired(source_storage, state)
    before = domain_snapshot(env)
    response = request_operation(env, source, completion, operation)
    assert response.status_code == 410, response.text
    assert response.json()["error"] == {
        "code": "source_expired",
        "message": "Source metadata has expired",
    }
    assert response.headers["cache-control"] == "no-store" and "retry-after" not in response.headers
    assert env.token not in response.text and source["id"] not in response.text
    assert "SyntheticC001" not in response.text
    assert domain_snapshot(env) == before
    with transaction(env.auth.engine) as session:
        assert verify_chain(session, env.auth.scope).valid


@pytest.mark.parametrize("operation", ["source", "completion", "complete", "ingest"])
@pytest.mark.parametrize("foreign", [False, True])
def test_other_sensor_or_tenant_cannot_discover_expiry(source_storage, foreign, operation):
    env, source, completion = source_storage
    mark_expired(source_storage)
    other = another_sensor(env, foreign=foreign)
    response = request_operation(replace(env, token=other["token"]), source, completion, operation)
    assert response.status_code == 404 and response.json()["error"]["code"] == "not_found"
    assert "expired" not in response.text


@pytest.mark.parametrize("operation", ["source", "completion", "complete", "ingest"])
def test_revoked_token_cannot_discover_expiry(source_storage, operation):
    env, source, completion = source_storage
    mark_expired(source_storage)
    response = env.auth.client.post(
        "/api/v1/sensors/" + env.sensor["id"] + "/revoke-token",
        headers=mutation_headers(env.info),
        json={"version": 1, "rationale": "Synthetic source expiry credential test"},
    )
    assert response.status_code == 200
    response = request_operation(env, source, completion, operation)
    assert response.status_code == 401 and "expired" not in response.text


def test_unexpired_receipts_and_explicit_separate_run_remain_supported(source_storage):
    env, source, completion = source_storage
    assert register(env).json()["source"] == source
    assert complete(env, source, completion["completion_key"]).json() == completion
    mark_expired(source_storage)
    created = register(env, simulation_run_id=str(uuid4()))
    assert created.status_code == 200 and created.json()["source"]["id"] != source["id"]
    assert created.json()["outcome"] == "registered"


def test_expiry_precedes_row_parsing_and_batch_receipt_lookup(source_storage, monkeypatch):
    env, source, completion = source_storage
    mark_expired(source_storage)

    def unexpected(*args, **kwargs):
        pytest.fail("expired source must stop before row parsing or old receipt lookup")

    monkeypatch.setattr("mediguard_api.ingestion.service.parse_row", unexpected)
    monkeypatch.setattr("mediguard_api.ingestion.service.receipt", unexpected)
    response = send(env, body(source))
    assert response.status_code == 410


def test_forwarder_keeps_pending_bytes_on_expiry_and_never_reregisters(source_storage, tmp_path):
    env, source, completion = source_storage
    calls = []
    forwarder = runner(env, tmp_path, callback=lambda request: calls.append(request.url.path))
    try:
        state = forwarder.start()
        mark_expired(source_storage)
        calls.clear()
        before = domain_snapshot(env)
        with pytest.raises(ForwarderError, match="^source_expired$"):
            forwarder.step(state)
        pending = forwarder.store.load()
        assert pending.offset == 0 and pending.pending is not None and pending.quarantine_count == 0
        saved = forwarder.store.path.read_bytes()
        assert calls == ["/api/v1/ingest/zeek/connections"]
        with pytest.raises(ForwarderError, match="^source_expired$"):
            forwarder.start()
        assert forwarder.store.path.read_bytes() == saved
        assert not list(forwarder.store.quarantine.iterdir())
        assert domain_snapshot(env) == before
    finally:
        forwarder.transport.close()


def test_expired_source_real_tcp_cli_halts_without_altering_completed_checkpoint(
    source_storage, tcp_pipeline, tmp_path
):
    env, source, completion = source_storage
    prepare_cli_workspace(tmp_path, env.token)
    directory = tmp_path / "data/generated/forwarder/metadata-v1-normal-canonical"
    ensure_private_directory(directory.parent)
    store = Store(directory)
    input_path = directory / "connections.jsonl"
    write_private_once(input_path, (RAW + "\n").encode())
    transport = Transport(tcp_pipeline, SecretStr(env.token))
    try:
        forwarder = Forwarder(transport, store, input_path, "metadata-v1-normal")
        state = forwarder.start()
        state = forwarder.step(state)
        state = forwarder.step(state)
        assert state.completion_id is not None
        deadline = monotonic() + 30
        while True:
            with transaction(env.auth.engine) as session:
                clock = session.get(
                    SourceWindowClock, (env.auth.scope.tenant_id, UUID(source["id"]))
                )
                pending = sum(
                    session.scalar(
                        select(func.count())
                        .select_from(model)
                        .where(
                            model.tenant_id == env.auth.scope.tenant_id,
                            model.source_session_id == UUID(source["id"]),
                            model.state != final,
                        )
                    )
                    for model, final in [(EvaluationJob, "dispatched"), (RuleTask, "done")]
                )
                if not pending and clock.finalized_at is not None:
                    break
            assert monotonic() < deadline, "owned expiry test source did not finalize"
            sleep(0.05)
        mark_expired(source_storage)
        before = domain_snapshot(env)
        checkpoint = store.path.read_bytes()
        result = subprocess.run(
            [
                sys.executable,
                "-m",
                "mediguard_forwarder",
                "--fixture",
                "metadata-v1-normal",
                "--api-port",
                str(urlsplit(tcp_pipeline).port),
            ],
            cwd=tmp_path,
            env=browser_environment(),
            capture_output=True,
            text=True,
            timeout=30,
        )
        assert result.returncode == 1 and "error: source_expired" in result.stdout
        assert env.token not in result.stdout + result.stderr
        assert store.path.read_bytes() == checkpoint and not list(store.quarantine.iterdir())
        assert domain_snapshot(env) == before
    finally:
        transport.close()


@pytest.mark.parametrize("operation", ["register", "source"])
def test_expiry_lookup_failure_cannot_fall_back_to_active_source(source_storage, operation):
    env, source, completion = source_storage

    def fail_lookup(connection, cursor, statement, parameters, context, executemany):
        if statement.lstrip().upper().startswith("SELECT") and "retention_runs" in statement:
            raise OperationalError(
                "synthetic expiry lookup failure", {}, RuntimeError("private-error-canary")
            )

    before = domain_snapshot(env)
    event.listen(env.auth.engine, "before_cursor_execute", fail_lookup)
    try:
        response = request_operation(env, source, completion, operation)
    finally:
        event.remove(env.auth.engine, "before_cursor_execute", fail_lookup)
    assert response.status_code == 503
    assert "private-error-canary" not in response.text and env.token not in response.text
    assert domain_snapshot(env) == before


@pytest.mark.parametrize("operation", ["register", "source"])
def test_missing_expiry_table_never_reactivates_source(source_storage, operation):
    env, source, completion = source_storage
    before = domain_snapshot(env)
    with env.auth.engine.begin() as connection:
        connection.execute(text("ALTER TABLE retention_runs RENAME TO held_retention_runs"))
    try:
        response = request_operation(env, source, completion, operation)
        assert response.status_code == 503
        assert env.token not in response.text and "retention_runs" not in response.text
    finally:
        with env.auth.engine.begin() as connection:
            connection.execute(text("ALTER TABLE held_retention_runs RENAME TO retention_runs"))
    assert domain_snapshot(env) == before
    assert request_operation(env, source, completion, operation).status_code == 200
