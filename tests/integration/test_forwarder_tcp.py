"""Real loopback TCP for reviewed fixture forwarding; no packet/capture input."""

import json
import socket
import threading
from time import monotonic, sleep
from uuid import UUID

import httpx
import pytest
import uvicorn
from mediguard_api.audit.service import verify_chain
from mediguard_api.db import transaction
from mediguard_api.detection.__main__ import follow
from mediguard_api.detection.models import (
    AlertMatch,
    NetworkAlert,
    NetworkIncident,
    RuleEvaluation,
    RuleTask,
)
from mediguard_api.detection.temporal_models import SourceWindowClock
from mediguard_api.factory import create_app
from mediguard_api.ingestion.models import EvaluationJob, NetworkEvent
from mediguard_api.sources.models import SourceCompletion
from mediguard_forwarder.engine import Forwarder
from mediguard_forwarder.state import Store
from mediguard_forwarder.transport import Transport
from pydantic import SecretStr
from sqlalchemy import func, inspect, select

from tests.integration.auth_support import ORIGIN
from tests.integration.test_failure_windows import FIXTURES, prepare

pytestmark = pytest.mark.postgres


class WorkerStopped(Exception):
    pass


@pytest.fixture
def tcp_pipeline(sensor_env):
    env = sensor_env
    settings = env.auth.settings.model_copy(update={"api_allowed_hosts": ["127.0.0.1"]})
    assert settings.app_env == "test" and not settings.ai_enabled
    app = create_app(settings, engine=env.auth.engine)
    app.state.auth.clock = env.auth.clock
    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    listener.listen(128)
    port = listener.getsockname()[1]
    server = uvicorn.Server(
        uvicorn.Config(
            app,
            host="127.0.0.1",
            port=port,
            access_log=False,
            proxy_headers=False,
            log_level="warning",
            timeout_graceful_shutdown=5,
        )
    )
    stop = threading.Event()

    def pause(seconds):
        if stop.wait(seconds):
            raise WorkerStopped

    def run_worker():
        try:
            follow(
                env.auth.engine,
                env.auth.clock,
                max_jobs=200,
                max_tenants=100,
                after=None,
                poll_seconds=1,
                sleep=pause,
            )
        except WorkerStopped:
            pass

    api = threading.Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True)
    worker = threading.Thread(target=run_worker, daemon=True)
    try:
        api.start()
        deadline = monotonic() + 30
        while not server.started:
            assert api.is_alive() and monotonic() < deadline, "owned_tcp_api_not_ready"
            sleep(0.05)
        worker.start()
        yield f"http://127.0.0.1:{port}"
    finally:
        stop.set()
        if worker.ident is not None:
            worker.join(40)
        server.should_exit = True
        if api.ident is not None:
            api.join(10)
        assert not worker.is_alive() and not api.is_alive(), "owned_tcp_pipeline_not_stopped"
        listener.close()


@pytest.mark.parametrize(
    ("fixture", "expected_records", "matches"),
    [
        ("normal", 1, {}),
        ("new-peer", 1, {"NET-001": 1}),
        ("new-port", 1, {"NET-002": 1}),
        ("failures", 6, {"NET-003": 2}),
        ("unknown-origin", 1, {}),
    ],
)
def test_reviewed_forwarder_tcp_worker_restart_and_fresh_uid_replay(
    sensor_env, tcp_pipeline, tmp_path, fixture, expected_records, matches
):
    env = sensor_env
    source = prepare(env, fixture)
    path = tmp_path / "reviewed.jsonl"
    path.write_bytes((FIXTURES / (fixture + ".jsonl")).read_bytes())
    store = Store(tmp_path / "checkpoint")
    transport = Transport(tcp_pipeline, SecretStr(env.token))

    def forward():
        return Forwarder(transport, store, path, "metadata-v1-" + fixture)

    def completed(forwarder):
        state = forwarder.pulse(forwarder.start())
        for _ in range(10):
            state = forwarder.step(state)
            if state.completion_id is not None:
                return state
        raise AssertionError("reviewed_tcp_forwarder_did_not_complete")

    models = (
        NetworkEvent,
        RuleEvaluation,
        AlertMatch,
        NetworkAlert,
        NetworkIncident,
        SourceCompletion,
    )

    def drained_snapshot():
        deadline = monotonic() + 60
        while True:
            with transaction(env.auth.engine) as session:
                pending = sum(
                    session.scalar(
                        select(func.count())
                        .select_from(model)
                        .where(model.tenant_id == env.auth.scope.tenant_id, model.state != final)
                    )
                    for model, final in ((EvaluationJob, "dispatched"), (RuleTask, "done"))
                )
                if not pending:
                    clock = session.scalar(
                        select(SourceWindowClock).where(
                            SourceWindowClock.tenant_id == env.auth.scope.tenant_id,
                            SourceWindowClock.source_session_id == UUID(source["id"]),
                        )
                    )
                    assert clock is not None and clock.finalized_at is not None
                    assert str(clock.completion_id) == str(store.load().completion_id)
                    assert verify_chain(session, env.auth.scope).valid
                    assert verify_chain(session, env.auth.foreign_scope).valid
                    result = {}
                    for model in models:
                        rows = session.scalars(
                            select(model).where(model.tenant_id == env.auth.scope.tenant_id)
                        ).all()
                        result[model.__tablename__] = {inspect(row).identity for row in rows}
                        assert (
                            session.scalar(
                                select(func.count())
                                .select_from(model)
                                .where(model.tenant_id == env.auth.foreign_scope.tenant_id)
                            )
                            == 0
                        )
                    result["fingerprints"] = set(
                        session.execute(
                            select(NetworkEvent.id, NetworkEvent.event_fingerprint).where(
                                NetworkEvent.tenant_id == env.auth.scope.tenant_id
                            )
                        )
                    )
                    actual = dict(
                        session.execute(
                            select(NetworkAlert.rule_id, NetworkAlert.match_count).where(
                                NetworkAlert.tenant_id == env.auth.scope.tenant_id
                            )
                        ).all()
                    )
                    assert actual == matches
                    return result
            assert monotonic() < deadline, "owned_tcp_worker_did_not_drain"
            sleep(0.05)

    try:
        initial = completed(forward())
        assert str(initial.source.id) == source["id"] and initial.quarantine_count == 0
        original = drained_snapshot()
        assert len(original[NetworkEvent.__tablename__]) == expected_records
        assert len(original[RuleEvaluation.__tablename__]) == expected_records * 3
        assert len(original[AlertMatch.__tablename__]) == sum(matches.values())
        assert len(original[NetworkAlert.__tablename__]) == len(matches)
        assert len(original[NetworkIncident.__tablename__]) == len(matches)
        assert len(original[SourceCompletion.__tablename__]) == 1
        restarted = forward()
        assert restarted.start() == initial and restarted.step(initial) == initial
        path.rename(path.with_suffix(".old"))
        rows = [json.loads(line) for line in path.with_suffix(".old").read_text().splitlines()]
        for index, row in enumerate(rows):
            row["uid"] = f"TcpReplay{index:04d}"
        path.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
        replay = completed(forward())
        assert replay.generation != initial.generation
        assert (
            replay.source.id == initial.source.id and replay.completion_id == initial.completion_id
        )
        assert drained_snapshot() == original
        assert env.token not in store.path.read_text()
        with httpx.Client(base_url=tcp_pipeline, trust_env=False, timeout=5) as client:
            assert client.get("/api/v1/events").status_code == 401
            login = client.post(
                "/api/v1/auth/login",
                headers={"Origin": ORIGIN},
                json={
                    "tenant_slug": "lab-a",
                    "username": "analyst",
                    "password": env.auth.passphrase,
                },
            )
            assert login.status_code == 200
            page = client.get("/api/v1/events")
            assert page.status_code == 200 and len(page.json()["items"]) == expected_records
            for item in page.json()["items"]:
                assert item["source_session_id"] == source["id"]
                assert item["identity_status"] == (
                    "unknown" if fixture == "unknown-origin" else "resolved"
                )
                assert item["source_type"] == "fixture"
                detail = client.get("/api/v1/events/" + item["id"])
                assert detail.status_code == 200 and detail.json()["service"] is None
                assert detail.json()["source_session_id"] == source["id"]
            alerts = client.get("/api/v1/alerts")
            assert alerts.status_code == 200
            assert {
                item["rule_id"]: item["match_count"] for item in alerts.json()["items"]
            } == matches
            for alert in alerts.json()["items"]:
                evidence = client.get(
                    f"/api/v1/alerts/{alert['id']}/evidence", params={"kind": "network"}
                )
                assert evidence.status_code == 200
                assert evidence.json()["total_matches"] == matches[alert["rule_id"]]
                assert all(
                    item["event"]["source_session_id"] == source["id"]
                    for item in evidence.json()["items"]
                )
            assert env.token not in page.text and env.token not in alerts.text
    finally:
        transport.close()
