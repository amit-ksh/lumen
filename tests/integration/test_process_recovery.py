"""Installed API/worker/forwarder process recovery over isolated synthetic TCP."""

import json
import os
import re
import subprocess
import sys
from datetime import UTC, datetime
from time import monotonic, sleep
from uuid import UUID, uuid4

import httpx
import pytest
from dotenv import dotenv_values
from mediguard_api.audit.models import AuditHead
from mediguard_api.audit.service import verify_chain
from mediguard_api.db import transaction
from mediguard_api.detection.models import (
    AlertMatch,
    NetworkAlert,
    NetworkIncident,
    RuleEvaluation,
    RuleTask,
)
from mediguard_api.detection.temporal_models import SourceWindowClock
from mediguard_api.ingestion.models import EvaluationJob, IngestBatch, IngestResult, NetworkEvent
from mediguard_api.sources.models import SourceCompletion
from mediguard_forwarder.errors import Retryable
from mediguard_forwarder.state import Store
from sqlalchemy import func, inspect, select, text
from sqlalchemy.engine import make_url

from scripts.app_e2e import browser_environment
from tests.conftest import ROOT
from tests.integration.auth_support import COOKIE, ORIGIN
from tests.integration.process_support import prepare_cli_workspace, stop_owned_process
from tests.integration.test_failure_windows import prepare

pytestmark = pytest.mark.postgres


@pytest.mark.parametrize(
    ("fixture", "expected_records", "expected_rule", "expected_matches"),
    [("new-peer", 1, "NET-001", 1), ("failures", 6, "NET-003", 2)],
)
def test_installed_api_worker_crashes_preserve_admission_lease_and_human_state(
    sensor_env, tmp_path, fixture, expected_records, expected_rule, expected_matches
):
    verify_installed_recovery(
        sensor_env, tmp_path, fixture, expected_records, expected_rule, expected_matches
    )


def configured_test_port() -> int | None:
    """The port of the configured isolated test database (per-worktree ports, 88bec1f)."""
    raw = os.environ.get("TEST_DATABASE_URL") or dotenv_values(ROOT / ".env.test").get(
        "TEST_DATABASE_URL"
    )
    return make_url(raw).port if raw else None


def verify_installed_recovery(
    sensor_env,
    tmp_path,
    fixture,
    expected_records,
    expected_rule,
    expected_matches,
    *,
    database_outage=None,
    database_port=None,
    admission_outage=None,
):
    env = sensor_env
    source = prepare(env, fixture)
    prepare_cli_workspace(tmp_path, env.token)
    with transaction(env.auth.engine) as session:
        schema = session.scalar(text("SELECT current_schema()"))
    target = env.auth.engine.url
    assert re.fullmatch(r"mg_test_[a-f0-9]{32}", schema)
    assert target.drivername == "postgresql+psycopg" and not target.query
    assert target.database == target.username == "mediguard_test"
    assert target.host in {"127.0.0.1", "localhost"}
    assert target.port in {5432, 55432, configured_test_port()} or (
        database_outage is not None and target.port == database_port and 1 <= database_port <= 65535
    )
    settings = env.auth.settings
    assert settings.session_secret and settings.sensor_token_pepper
    child_env = {
        **browser_environment(),
        "APP_ENV": "test",
        "AI_ENABLED": "false",
        "PYTHONUNBUFFERED": "1",
        "DATABASE_URL": target.set(
            query={"options": "-csearch_path=" + schema, "application_name": schema}
        ).render_as_string(hide_password=False),
        "SESSION_SECRET": settings.session_secret.get_secret_value(),
        "SENSOR_TOKEN_PEPPER": settings.sensor_token_pepper.get_secret_value(),
        "SESSION_COOKIE_SECURE": "false",
        "WEB_ORIGIN": ORIGIN,
        "API_ALLOWED_HOSTS": json.dumps(["127.0.0.1"]),
    }
    processes, logs, clients = [], [], []
    private_values = [
        env.token,
        env.auth.passphrase,
        target.password,
        child_env["SESSION_SECRET"],
        child_env["SENSOR_TOKEN_PEPPER"],
    ]

    def launch(label, arguments):
        log = tmp_path / f"{label}-{len(processes)}.log"
        with log.open("wb") as output:
            process = subprocess.Popen(
                [sys.executable, *arguments],
                cwd=tmp_path,
                env=child_env,
                stdin=subprocess.DEVNULL,
                stdout=output,
                stderr=output,
                creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
            )
        processes.append(process)
        logs.append(log)
        return process, log

    def wait_until(check, reason, seconds=60):
        deadline = monotonic() + seconds
        while True:
            result = check()
            if result:
                return result
            assert monotonic() < deadline, reason
            sleep(0.05)

    def start_api(port=0):
        process, log = launch(
            "api",
            [
                "-m",
                "uvicorn",
                "mediguard_api.main:app",
                "--host",
                "127.0.0.1",
                "--port",
                str(port),
                "--no-access-log",
                "--no-proxy-headers",
            ],
        )

        def ready():
            assert process.poll() is None, "owned_api_exited"
            match = re.search(r"Uvicorn running on http://127\.0\.0\.1:(\d+)", log.read_text())
            if match is None:
                return None
            actual = int(match.group(1))
            with httpx.Client(trust_env=False, timeout=2) as probe:
                try:
                    if probe.get(f"http://127.0.0.1:{actual}/health/ready").status_code == 200:
                        return actual
                except httpx.HTTPError:
                    pass
            return None

        actual = wait_until(ready, "owned_api_not_ready")
        assert not port or actual == port
        return process, actual

    def browser(cookies=None):
        client = httpx.Client(base_url=origin, cookies=cookies, trust_env=False, timeout=10)
        clients.append(client)
        return client

    def start_cli():
        return launch(
            "forwarder",
            [
                "-m",
                "mediguard_forwarder",
                "--fixture",
                "metadata-v1-" + fixture,
                "--api-port",
                str(port),
            ],
        )

    def cli():
        process, log = start_cli()
        assert process.wait(timeout=180) == 0, "owned_forwarder_did_not_complete"
        assert json.loads(log.read_text()) == {
            "status": "complete",
            "synthetic_only": True,
            "source_session_id": source["id"],
        }

    def one(model, *predicates):
        with transaction(env.auth.engine) as session:
            return session.scalar(
                select(model).where(model.tenant_id == env.auth.scope.tenant_id, *predicates)
            )

    def admitted_facts():
        columns = (
            (
                NetworkEvent,
                (
                    NetworkEvent.id,
                    NetworkEvent.event_fingerprint,
                    NetworkEvent.mapping_revision_id,
                    NetworkEvent.baseline_revision_id,
                    NetworkEvent.source_session_id,
                    NetworkEvent.observed_at,
                    NetworkEvent.received_at,
                ),
            ),
            (
                IngestBatch,
                (
                    IngestBatch.id,
                    IngestBatch.batch_key,
                    IngestBatch.request_hash,
                    IngestBatch.input_count,
                ),
            ),
            (
                SourceCompletion,
                (
                    SourceCompletion.id,
                    SourceCompletion.completion_key,
                    SourceCompletion.facts_sha256,
                ),
            ),
        )
        with transaction(env.auth.engine) as session:
            return {
                model.__tablename__: set(
                    session.execute(
                        select(*fields).where(model.tenant_id == env.auth.scope.tenant_id)
                    )
                )
                for model, fields in columns
            }

    def results():
        models = (
            NetworkEvent,
            RuleEvaluation,
            AlertMatch,
            NetworkAlert,
            NetworkIncident,
            SourceCompletion,
        )
        with transaction(env.auth.engine) as session:
            assert verify_chain(session, env.auth.scope).valid
            assert verify_chain(session, env.auth.foreign_scope).valid
            found = {}
            for model in models:
                found[model.__tablename__] = {
                    inspect(row).identity
                    for row in session.scalars(
                        select(model).where(model.tenant_id == env.auth.scope.tenant_id)
                    )
                }
                assert (
                    session.scalar(
                        select(func.count())
                        .select_from(model)
                        .where(model.tenant_id == env.auth.foreign_scope.tenant_id)
                    )
                    == 0
                )
            return found

    try:
        api, port = start_api()
        origin = f"http://127.0.0.1:{port}"
        admin = browser()
        assert admin.get("/api/v1/events").status_code == 401
        login = admin.post(
            "/api/v1/auth/login",
            headers={"Origin": ORIGIN},
            json={"tenant_slug": "lab-a", "username": "admin", "password": env.auth.passphrase},
        )
        assert login.status_code == 200
        headers = {"Origin": ORIGIN, "X-CSRF-Token": login.json()["csrf_token"]}
        private_values.extend((login.json()["csrf_token"], admin.cookies.get(COOKIE)))
        with transaction(env.auth.engine) as blocker:
            # Hold receipt insertion after real event writes, before the admission commits.
            blocker.execute(text("LOCK TABLE ingest_results IN SHARE MODE"))
            blocker_pid = blocker.scalar(text("SELECT pg_backend_pid()"))
            interrupted_cli, interrupted_log = start_cli()

            def admission_blocked():
                assert api.poll() is None and interrupted_cli.poll() is None
                with transaction(env.auth.engine) as observer:
                    queries = observer.scalars(
                        text(
                            "SELECT query FROM pg_stat_activity "
                            "WHERE datname = current_database() AND application_name = :owner "
                            "AND backend_xid IS NOT NULL AND state = 'active' "
                            "AND :blocker = ANY(pg_blocking_pids(pid))"
                        ),
                        {"owner": schema, "blocker": blocker_pid},
                    ).all()
                if not queries:
                    return False
                assert len(queries) == 1
                assert queries[0].startswith("INSERT INTO ingest_results ")
                return True

            # Windows private-file ACL checks run before the first send on a loaded host.
            wait_until(
                admission_blocked, "owned_api_not_blocked_during_receipt_insert", seconds=180
            )
            store = Store(
                tmp_path / "data/generated/forwarder" / ("metadata-v1-" + fixture + "-canonical")
            )
            pending = store.load()
            assert pending.pending is not None and pending.line_index == pending.offset == 0
            assert pending.completion_id is None
            assert len(pending.pending.entries) == expected_records
            with transaction(env.auth.engine) as observer:
                head = observer.get(AuditHead, env.auth.scope.tenant_id)
                original_head = (head.last_sequence, head.last_hash)
            if admission_outage is None:
                stop_owned_process(api, child_env)
            else:
                crash, _ = admission_outage
                crash()
                assert api.poll() is None
                # The real crash ended the lock transaction; discard its dead observer socket.
                blocker.invalidate()
                assert admin.get("/health/live").status_code == 200
                assert admin.get("/health/ready").status_code == 503
                assert interrupted_cli.wait(timeout=180) == 1
                assert interrupted_log.read_text() in {
                    "error: service_unavailable\n"
                    "checkpoint_retained: true; external_ai: disabled\n",
                    "error: transport_unknown\ncheckpoint_retained: true; external_ai: disabled\n",
                }
            stop_owned_process(interrupted_cli, child_env)
            assert store.load() == pending

        if admission_outage is not None:
            _, restart = admission_outage
            restart()

        def disconnected():
            # PostgreSQL can observe the dead client only after the held statement unblocks.
            with transaction(env.auth.engine) as observer:
                return (
                    observer.scalar(
                        text(
                            "SELECT count(*) FROM pg_stat_activity "
                            "WHERE datname = current_database() AND application_name = :owner"
                        ),
                        {"owner": schema},
                    )
                    == 0
                )

        wait_until(disconnected, "interrupted_api_connections_not_released")
        with transaction(env.auth.engine) as observer:
            for model in (NetworkEvent, IngestBatch, IngestResult, EvaluationJob):
                query = (
                    select(func.count())
                    .select_from(model)
                    .where(model.tenant_id == env.auth.scope.tenant_id)
                )
                if model is EvaluationJob:
                    query = query.where(EvaluationJob.kind == "event_ingested")
                assert observer.scalar(query) == 0
            head = observer.get(AuditHead, env.auth.scope.tenant_id)
            assert (head.last_sequence, head.last_hash) == original_head
            assert verify_chain(observer, env.auth.scope).valid
        assert one(SourceWindowClock) is None
        if admission_outage is None:
            api, _ = start_api(port)
        else:
            assert api.poll() is None
            wait_until(
                lambda: admin.get("/health/ready").status_code == 200,
                "same_api_not_ready_after_uncommitted_database_crash",
            )

            def backoff_released():
                try:
                    store.retry_ready(origin)
                except Retryable as error:
                    assert error.code == "backoff_active"
                    return False
                return True

            wait_until(backoff_released, "persisted_forwarder_backoff_not_elapsed", seconds=30)
        assert admin.get("/api/v1/auth/me").status_code == 200
        cli()
        assert one(IngestBatch).batch_key == pending.pending.batch_id
        complete = store.load()
        assert complete.completion_id is not None and complete.line_index == expected_records
        before = admitted_facts()
        assert len(before[NetworkEvent.__tablename__]) == expected_records
        assert (
            len(before[IngestBatch.__tablename__])
            == len(before[SourceCompletion.__tablename__])
            == 1
        )
        assert one(RuleEvaluation) is None
        cookies = admin.cookies
        admin.close()
        stop_owned_process(api, child_env)
        api, _ = start_api(port)
        admin = browser(cookies)
        assert admin.get("/api/v1/auth/me").json()["user"]["id"] == str(env.auth.ids["admin"])
        assert admitted_facts() == before

        with transaction(env.auth.engine) as blocker:
            assert (
                blocker.scalar(
                    select(AuditHead)
                    .where(AuditHead.tenant_id == env.auth.scope.tenant_id)
                    .with_for_update()
                )
                is not None
            )
            crashed_worker, _ = launch("worker", ["-m", "mediguard_api.detection", "--follow"])
            lease = wait_until(
                lambda: one(
                    EvaluationJob,
                    EvaluationJob.state == "leased",
                    EvaluationJob.kind == "event_ingested",
                ),
                "worker_claim_not_committed",
            )
            assert lease.lease_token is not None and lease.lease_until > datetime.now(UTC)
            assert lease.attempts == 1 and crashed_worker.poll() is None
            stop_owned_process(crashed_worker, child_env)
            retained = one(EvaluationJob, EvaluationJob.id == lease.id)
            assert retained.state == "leased" and retained.lease_token == lease.lease_token
            assert one(RuleTask) is None and one(RuleEvaluation) is None

        worker, worker_log = launch("worker", ["-m", "mediguard_api.detection", "--follow"])

        def reported():
            assert worker.poll() is None, "replacement_worker_exited"
            return "status:" in worker_log.read_text()

        wait_until(reported, "replacement_worker_not_started")
        assert datetime.now(UTC) < lease.lease_until, "replacement_not_ready_before_original_expiry"
        retained = one(EvaluationJob, EvaluationJob.id == lease.id)
        assert retained.state == "leased" and retained.lease_token == lease.lease_token
        assert retained.attempts == 1
        clock = one(SourceWindowClock, SourceWindowClock.source_session_id == UUID(source["id"]))
        assert clock is None or clock.finalized_at is None

        def finished():
            assert worker.poll() is None
            row = one(EvaluationJob, EvaluationJob.id == lease.id)
            clock = one(
                SourceWindowClock, SourceWindowClock.source_session_id == UUID(source["id"])
            )
            if row.state == "dispatched" and clock is not None and clock.finalized_at is not None:
                with transaction(env.auth.engine) as session:
                    # Source finalization covers NET-003; observe all rule tasks before totals.
                    for model, final in ((EvaluationJob, "dispatched"), (RuleTask, "done")):
                        states = session.scalars(
                            select(model.state).where(
                                model.tenant_id == env.auth.scope.tenant_id,
                                model.source_session_id == UUID(source["id"]),
                            )
                        ).all()
                        assert "failed" not in states, "owned_source_work_failed"
                        if any(state != final for state in states):
                            return False
                assert row.attempts == 2 and row.error_code is None and row.lease_token is None
                assert row.finished_at >= lease.lease_until
                assert clock.completion_id == complete.completion_id
                return True
            return False

        wait_until(finished, "expired_worker_lease_not_recovered", seconds=90)
        original = results()
        assert len(original[RuleEvaluation.__tablename__]) == expected_records * 3
        assert len(original[AlertMatch.__tablename__]) == expected_matches
        assert (
            len(original[NetworkAlert.__tablename__])
            == len(original[NetworkIncident.__tablename__])
            == 1
        )
        alert, incident = one(NetworkAlert), one(NetworkIncident)
        assert alert.rule_id == expected_rule and alert.match_count == expected_matches
        assert admitted_facts() == before
        changed = admin.patch(
            f"/api/v1/incidents/{incident.id}/status",
            params={"kind": "network"},
            headers=headers,
            json={
                "operation_id": str(uuid4()),
                "expected_version": incident.version,
                "status": "under_review",
                "rationale": "Human reviews synthetic process recovery",
            },
        )
        assert changed.status_code == 200
        human_version = changed.json()["resulting_version"]
        if database_outage is not None:
            database_outage(api, worker, worker_log, admin, incident.id, human_version, headers)
            assert admitted_facts() == before and results() == original
        cookies = admin.cookies
        admin.close()
        stop_owned_process(worker, child_env)
        stop_owned_process(api, child_env)
        api, _ = start_api(port)
        worker, worker_log = launch("worker", ["-m", "mediguard_api.detection", "--follow"])
        admin = browser(cookies)
        assert admin.get("/api/v1/auth/me").status_code == 200
        wait_until(
            lambda: "status: idle_supported" in worker_log.read_text(), "restarted_worker_not_idle"
        )
        cli()
        assert admitted_facts() == before and results() == original
        human = admin.get(f"/api/v1/incidents/{incident.id}", params={"kind": "network"})
        assert human.status_code == 200 and human.json()["status"] == "under_review"
        assert human.json()["version"] == human_version
        events = admin.get("/api/v1/events")
        assert events.status_code == 200 and len(events.json()["items"]) == expected_records
        event_id = events.json()["items"][0]["id"]
        evidence = admin.get(f"/api/v1/alerts/{alert.id}/evidence", params={"kind": "network"})
        assert evidence.status_code == 200 and evidence.json()["total_matches"] == expected_matches
        foreign = browser()
        foreign_login = foreign.post(
            "/api/v1/auth/login",
            headers={"Origin": ORIGIN},
            json={"tenant_slug": "lab-b", "username": "foreign", "password": env.auth.passphrase},
        )
        assert foreign_login.status_code == 200
        private_values.extend((foreign_login.json()["csrf_token"], foreign.cookies.get(COOKIE)))
        assert foreign.get("/api/v1/events").json()["items"] == []
        assert foreign.get(f"/api/v1/events/{event_id}").status_code == 404
        assert (
            foreign.get(
                f"/api/v1/alerts/{alert.id}/evidence", params={"kind": "network"}
            ).status_code
            == 404
        )
        assert (
            foreign.patch(
                f"/api/v1/incidents/{incident.id}/status",
                params={"kind": "network"},
                headers={"Origin": ORIGIN, "X-CSRF-Token": foreign_login.json()["csrf_token"]},
                json={
                    "operation_id": str(uuid4()),
                    "expected_version": human_version,
                    "status": "resolved",
                    "rationale": "Foreign synthetic tenant cannot alter this case",
                },
            ).status_code
            == 404
        )
        assert results() == original and one(NetworkIncident).status == "under_review"
        assert one(NetworkIncident).version == human_version
        for log in logs:
            output = log.read_text()
            assert all(value not in output for value in private_values if value)
    finally:
        for client in clients:
            client.close()
        for process in processes:
            stop_owned_process(process, child_env)
        assert all(process.poll() is not None for process in processes)
