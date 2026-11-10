"""Real loopback TCP for reviewed fixture forwarding; no packet/capture input."""

import json
import socket
import threading
from datetime import timedelta
from time import monotonic, sleep
from uuid import UUID, uuid4

import httpx
import pytest
import uvicorn
from mediguard_api.audit.service import verify_chain
from mediguard_api.db import transaction
from mediguard_api.detection.__main__ import follow
from mediguard_api.detection.gap_models import (
    HeartbeatGapJob,
    SensorGapAlert,
    SensorGapEpisode,
    SensorGapIncident,
    SensorGapTimer,
)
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
from mediguard_contracts.network import MAX_LINE_BYTES
from mediguard_forwarder.engine import Forwarder
from mediguard_forwarder.state import Store
from mediguard_forwarder.transport import Transport
from pydantic import SecretStr
from sqlalchemy import and_, func, inspect, or_, select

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


@pytest.mark.parametrize("invalid_kind", ["malformed", "oversized"])
def test_combined_tcp_approval_quarantine_repair_and_human_gap_recovery(
    sensor_env, tcp_pipeline, tmp_path, invalid_kind
):
    env = sensor_env
    source = prepare(env, "baseline-change")
    content = (FIXTURES / "baseline-change.jsonl").read_bytes()
    lines = content.splitlines(keepends=True)
    path = tmp_path / "combined.jsonl"
    path.write_bytes(lines[0])
    store = Store(tmp_path / "checkpoint")
    transport = Transport(tcp_pipeline, SecretStr(env.token))
    forwarder = Forwarder(transport, store, path, "metadata-v1-baseline-change")

    def settle():
        deadline = monotonic() + 60
        while True:
            with transaction(env.auth.engine) as session:
                pending = 0
                for model in (EvaluationJob, RuleTask, HeartbeatGapJob, SensorGapTimer):
                    owned = model.tenant_id == env.auth.scope.tenant_id
                    assert (
                        session.scalar(
                            select(func.count())
                            .select_from(model)
                            .where(owned, model.state == "failed")
                        )
                        == 0
                    )
                    pending += session.scalar(
                        select(func.count())
                        .select_from(model)
                        .where(
                            owned,
                            or_(
                                model.state == "leased",
                                and_(
                                    model.state == "pending", model.available_at <= env.auth.clock()
                                ),
                            ),
                        )
                    )
                if not pending:
                    return
            assert monotonic() < deadline, "combined_tcp_worker_not_drained"
            sleep(0.05)

    def rows(model):
        with transaction(env.auth.engine) as session:
            return session.scalars(
                select(model).where(model.tenant_id == env.auth.scope.tenant_id)
            ).all()

    def snapshot():
        result = {}
        for model in (
            NetworkEvent,
            RuleEvaluation,
            AlertMatch,
            NetworkAlert,
            NetworkIncident,
            SourceCompletion,
            SensorGapEpisode,
            SensorGapAlert,
            SensorGapIncident,
        ):
            result[model.__tablename__] = {inspect(row).identity for row in rows(model)}
        result["event_facts"] = {
            (row.id, row.event_fingerprint, row.mapping_revision_id, row.baseline_revision_id)
            for row in rows(NetworkEvent)
        }
        return result

    try:
        state = forwarder.pulse(forwarder.start())
        state = forwarder.step(state)
        assert state.line_index == 1 and state.completion_id is None
        assert str(state.source.id) == source["id"]
        settle()
        first = rows(NetworkEvent)[0]
        assert first.stable_record_key == "baseline-before"
        old_revision = first.baseline_revision_id
        assert old_revision is not None and len(rows(AlertMatch)) == len(rows(NetworkAlert)) == 1
        old_alert = rows(NetworkAlert)[0]
        assert old_alert.rule_id == "NET-001" and old_alert.match_count == 1
        device = first.device_id
        initial_clock = env.auth.clock()

        with httpx.Client(base_url=tcp_pipeline, trust_env=False, timeout=5) as admin:
            login = admin.post(
                "/api/v1/auth/login",
                headers={"Origin": ORIGIN},
                json={"tenant_slug": "lab-a", "username": "admin", "password": env.auth.passphrase},
            )
            assert login.status_code == 200
            headers = {"Origin": ORIGIN, "X-CSRF-Token": login.json()["csrf_token"]}
            params = {"capture_segment_id": env.segment["id"]}
            endpoint = f"/api/v1/devices/{device}/baseline"
            current = admin.get(endpoint, params=params)
            assert current.status_code == 200 and current.json()["selected"]["id"] == str(
                old_revision
            )
            env.auth.clock.now = initial_clock + timedelta(microseconds=500_000)
            published = admin.post(
                endpoint + "/revisions",
                params=params,
                headers=headers,
                json={
                    "expected_version": current.json()["published_version"],
                    "peers": [{"address": "198.51.100.20"}, {"address": "198.51.100.21"}],
                    "services": [{"transport": "tcp", "port": 443}],
                    "rationale": "Human approves this synthetic peer for future observations",
                },
            )
            assert published.status_code == 201
            new_revision = published.json()["id"]
            assert new_revision != str(old_revision)
            assert published.json()["approved_by_user_id"] == str(env.auth.ids["admin"])

            marker = b"SCN010_synthetic_invalid_metadata"
            invalid = b'{"unexpected_metadata":"' + marker + b'"}\n'
            if invalid_kind == "oversized":
                invalid = marker + b"x" * MAX_LINE_BYTES + b"\n"
            with path.open("ab") as output:
                output.write(invalid)
            state = forwarder.step(state)
            assert state.quarantine_count == 1 and state.completion_id is None
            assert forwarder.step(state) == state
            assert len(rows(NetworkEvent)) == len(rows(AlertMatch)) == 1
            assert rows(SourceCompletion) == []
            rejected = list(store.quarantine.iterdir())
            assert len(rejected) == 1 and marker not in rejected[0].read_bytes()
            quarantine = json.loads(rejected[0].read_bytes())
            assert quarantine["reason"] == (
                "line_too_large" if invalid_kind == "oversized" else "invalid_connection"
            )

            path.rename(path.with_suffix(".rejected"))
            path.write_bytes(content)
            env.auth.clock.now = initial_clock + timedelta(seconds=1)
            repaired = Forwarder(transport, store, path, "metadata-v1-baseline-change")
            repaired_state = repaired.start()
            for _ in range(5):
                repaired_state = repaired.step(repaired_state)
                if repaired_state.completion_id is not None:
                    break
            assert repaired_state.completion_id is not None and repaired_state.quarantine_count == 0
            assert repaired_state.generation != state.generation
            assert repaired_state.source.id == state.source.id
            repaired_state = repaired.pulse(repaired_state)
            settle()
            events = {row.stable_record_key: row for row in rows(NetworkEvent)}
            assert len(events) == 2 and events["baseline-before"].id == first.id
            assert events["baseline-before"].baseline_revision_id == old_revision
            assert str(events["baseline-after"].baseline_revision_id) == new_revision
            assert len(rows(RuleEvaluation)) == 6
            assert (
                len(rows(AlertMatch)) == len(rows(NetworkAlert)) == len(rows(NetworkIncident)) == 1
            )
            assert (
                rows(NetworkAlert)[0].id == old_alert.id and rows(NetworkAlert)[0].match_count == 1
            )
            evaluations = {(row.event_id, row.rule_id): row for row in rows(RuleEvaluation)}
            assert evaluations[(first.id, "NET-001")].outcome == "matched"
            assert evaluations[(events["baseline-after"].id, "NET-001")].outcome == "not_matched"
            receipt = rows(SourceCompletion)[0]
            clock = rows(SourceWindowClock)[0]
            assert clock.finalized_at is not None and clock.completion_id == receipt.id
            assert receipt.id == repaired_state.completion_id

            before_replay = snapshot()
            path.rename(path.with_suffix(".reviewed"))
            replay_rows = [json.loads(line) for line in lines]
            for index, row in enumerate(replay_rows):
                row["uid"] = f"CombinedReplay{index:03d}"
            path.write_bytes(("".join(json.dumps(row) + "\n" for row in replay_rows)).encode())
            replay = Forwarder(transport, store, path, "metadata-v1-baseline-change")
            replay_state = replay.start()
            for _ in range(5):
                replay_state = replay.step(replay_state)
                if replay_state.completion_id is not None:
                    break
            assert replay_state.completion_id == receipt.id
            settle()
            assert snapshot() == before_replay

            env.auth.clock.now += timedelta(seconds=180)
            settle()
            sensor_path = "/api/v1/sensors/" + env.sensor["id"]
            contact = admin.get(sensor_path)
            assert contact.status_code == 200 and contact.json()["health"]["state"] == "recent"
            assert rows(SensorGapEpisode) == []
            env.auth.clock.now += timedelta(microseconds=1)
            settle()
            assert (
                len(rows(SensorGapEpisode))
                == len(rows(SensorGapAlert))
                == len(rows(SensorGapIncident))
                == 1
            )
            episode = rows(SensorGapEpisode)[0]
            assert episode.started_at == env.auth.clock() and episode.recovery_at is None
            incident = rows(SensorGapIncident)[0]
            incident_path = f"/api/v1/incidents/{incident.id}"
            changed = admin.patch(
                incident_path + "/status",
                params={"kind": "sensor"},
                headers=headers,
                json={
                    "operation_id": str(uuid4()),
                    "expected_version": incident.version,
                    "status": "under_review",
                    "rationale": "Human reviews a synthetic sensor visibility gap",
                },
            )
            assert changed.status_code == 200
            human_version = changed.json()["resulting_version"]
            recovered = replay.pulse(replay_state)
            assert recovered.pending_heartbeat is None
            settle()
            assert (
                len(rows(SensorGapEpisode))
                == len(rows(SensorGapAlert))
                == len(rows(SensorGapIncident))
                == 1
            )
            assert rows(SensorGapEpisode)[0].id == episode.id
            assert rows(SensorGapEpisode)[0].recovery_at == env.auth.clock()
            human = admin.get(incident_path, params={"kind": "sensor"})
            assert human.status_code == 200
            assert (
                human.json()["status"] == "under_review"
                and human.json()["version"] == human_version
            )
            assert admin.get(sensor_path).json()["health"]["state"] == "recent"
            evidence = admin.get(
                f"/api/v1/alerts/{old_alert.id}/evidence", params={"kind": "network"}
            )
            assert evidence.status_code == 200 and evidence.json()["total_matches"] == 1
            assert evidence.json()["items"][0]["event"]["baseline_revision_id"] == str(old_revision)
            assert env.token not in evidence.text

        with transaction(env.auth.engine) as session:
            assert verify_chain(session, env.auth.scope).valid
            assert verify_chain(session, env.auth.foreign_scope).valid
            for model in (
                NetworkEvent,
                RuleEvaluation,
                NetworkAlert,
                NetworkIncident,
                SensorGapEpisode,
                SensorGapAlert,
                SensorGapIncident,
            ):
                assert (
                    session.scalar(
                        select(func.count())
                        .select_from(model)
                        .where(model.tenant_id == env.auth.foreign_scope.tenant_id)
                    )
                    == 0
                )
    finally:
        transport.close()
