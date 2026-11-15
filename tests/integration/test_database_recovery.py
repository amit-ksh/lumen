"""Actual PostgreSQL crash/restart in a uniquely owned disposable persistent lab."""

import json
import os
import secrets
import shutil
import socket
import subprocess
from pathlib import Path
from time import monotonic, sleep
from uuid import uuid4

import pytest
import yaml
from sqlalchemy.engine import URL

from scripts.app_e2e import browser_environment
from tests.integration.auth_support import COOKIE
from tests.integration.test_process_recovery import verify_installed_recovery

pytestmark = pytest.mark.postgres
ROOT = Path(__file__).resolve().parents[2]


def wait_until(check, reason, seconds=60):
    deadline = monotonic() + seconds
    while not check():
        assert monotonic() < deadline, reason
        sleep(0.1)


@pytest.fixture(autouse=True)
def database_lab(request, monkeypatch):
    # Autouse precedes the existing schema/auth fixtures and outlives their cleanup.
    environment = browser_environment()
    executable = shutil.which("docker", path=environment["PATH"])
    if executable is None:
        if request.config.getoption("--require-postgres"):
            pytest.fail("Docker is required for isolated database-crash acceptance", pytrace=False)
        pytest.skip("Docker is unavailable for the PostgreSQL crash lab")
    token = uuid4().hex
    name, volume = "mg-db-recovery-" + token, "mg-db-recovery-data-" + token
    with socket.socket() as reservation:
        reservation.bind(("127.0.0.1", 0))
        port = reservation.getsockname()[1]
    assert 1 <= port <= 65535 and port not in {5432, 55432}
    label = "org.mediguard.recovery=" + token
    password = secrets.token_urlsafe(32)
    environment["POSTGRES_PASSWORD"] = password
    image = yaml.safe_load((ROOT / "infra/compose/test.yaml").read_text(encoding="utf-8"))[
        "services"
    ]["db-test"]["image"]
    assert image.startswith("postgres:18.6@sha256:") and len(image.rsplit(":", 1)[1]) == 64

    def docker(*arguments):
        return subprocess.run(
            [executable, *arguments],
            env=environment,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
        )

    created = docker("volume", "create", "--label", label, volume)
    assert created.returncode == 0 and created.stdout.strip() == volume
    container = None

    def owned():
        assert container is not None
        result = docker("container", "inspect", container)
        assert result.returncode == 0, "owned_database_inspection_failed"
        (info,) = json.loads(result.stdout)
        assert info["Id"] == container and info["Name"] == "/" + name
        assert info["Config"]["Labels"].get("org.mediguard.recovery") == token
        assert info["Config"]["Image"] == image
        (binding,) = info["HostConfig"]["PortBindings"]["5432/tcp"]
        assert binding == {"HostIp": "127.0.0.1", "HostPort": str(port)}
        if info["State"]["Running"]:
            assert info["NetworkSettings"]["Ports"]["5432/tcp"] == [binding]
        assert any(
            mount["Type"] == "volume"
            and mount["Name"] == volume
            and mount["Destination"] == "/var/lib/postgresql"
            for mount in info["Mounts"]
        )
        return info

    def ready():
        return (
            docker(
                "exec",
                container,
                "pg_isready",
                "-h",
                "127.0.0.1",
                "-U",
                "mediguard_test",
                "-d",
                "mediguard_test",
            ).returncode
            == 0
        )

    def crash():
        assert owned()["State"]["Running"]
        assert docker("kill", "--signal", "KILL", container).returncode == 0
        wait_until(lambda: not owned()["State"]["Running"], "owned_database_did_not_crash", 15)
        info = owned()
        assert not info["State"]["Running"] and info["State"]["ExitCode"] == 137

    def restart():
        assert not owned()["State"]["Running"]
        assert docker("start", container).returncode == 0
        wait_until(ready, "owned_database_did_not_restart")
        assert owned()["State"]["Running"]

    try:
        result = docker(
            "run",
            "--detach",
            "--pull",
            "never",
            "--name",
            name,
            "--label",
            label,
            "--publish",
            f"127.0.0.1:{port}:5432",
            "--mount",
            f"type=volume,source={volume},target=/var/lib/postgresql",
            "--memory",
            "512m",
            "--cpus",
            "2",
            "--pids-limit",
            "256",
            "--env",
            "POSTGRES_PASSWORD",
            "--env",
            "POSTGRES_USER=mediguard_test",
            "--env",
            "POSTGRES_DB=mediguard_test",
            image,
        )
        if result.returncode != 0:
            inspection = docker("container", "inspect", name)
            if inspection.returncode == 0:
                (info,) = json.loads(inspection.stdout)
                assert info["Config"]["Labels"].get("org.mediguard.recovery") == token
                container = info["Id"]
            pytest.fail("owned_database_did_not_start", pytrace=False)
        container = result.stdout.strip()
        assert len(container) == 64 and all(c in "0123456789abcdef" for c in container)
        info = owned()
        (binding,) = info["NetworkSettings"]["Ports"]["5432/tcp"]
        assert binding["HostIp"] == "127.0.0.1"
        assert int(binding["HostPort"]) == port
        wait_until(ready, "owned_database_not_ready")
        target = URL.create(
            "postgresql+psycopg",
            username="mediguard_test",
            password=password,
            host="127.0.0.1",
            port=port,
            database="mediguard_test",
        )
        monkeypatch.setenv("TEST_DATABASE_URL", target.render_as_string(hide_password=False))
        yield port, crash, restart
    finally:
        if container is not None:
            owned()
            assert docker("rm", "--force", container).returncode == 0
            assert docker("container", "inspect", container).returncode != 0
        inspection = docker("volume", "inspect", volume)
        assert inspection.returncode == 0
        (info,) = json.loads(inspection.stdout)
        assert info["Name"] == volume and info["Labels"].get("org.mediguard.recovery") == token
        assert docker("volume", "rm", volume).returncode == 0


@pytest.mark.parametrize(
    ("fixture", "expected_records", "expected_rule", "expected_matches"),
    [("new-peer", 1, "NET-001", 1), ("failures", 6, "NET-003", 2)],
)
@pytest.mark.parametrize("outage_seconds", [0, 90], ids=["brief", "prolonged"])
@pytest.mark.parametrize("interrupt_admission", [True, False], ids=["inflight", "committed"])
def test_postgres_crash_preserves_installed_pipeline_and_human_state(
    database_lab,
    sensor_env,
    tmp_path,
    fixture,
    expected_records,
    expected_rule,
    expected_matches,
    interrupt_admission,
    outage_seconds,
):
    port, crash, restart = database_lab

    def outage(api, worker, worker_log, admin, incident_id, human_version, headers):
        cookie = admin.cookies.get(COOKIE)
        assert cookie
        assert "worker_unavailable" not in worker_log.read_text()
        crash()
        assert api.poll() is None and worker.poll() is None
        assert admin.get("/health/live").status_code == 200
        readiness = admin.get("/health/ready")
        assert readiness.status_code == 503 and readiness.json() == {
            "status": "not_ready",
            "stage": "schema",
        }
        for response in (
            admin.get("/api/v1/auth/me"),
            admin.patch(
                f"/api/v1/incidents/{incident_id}/status",
                params={"kind": "network"},
                headers=headers,
                json={
                    "operation_id": str(uuid4()),
                    "expected_version": human_version,
                    "status": "resolved",
                    "rationale": "Synthetic unavailable write must not commit",
                },
            ),
        ):
            assert response.status_code == 503
            assert response.json()["error"]["code"] == "unavailable"
            assert "set-cookie" not in response.headers
        assert admin.cookies.get(COOKIE) == cookie
        wait_until(
            lambda: "error: worker_unavailable" in worker_log.read_text(),
            "continuous_worker_did_not_observe_database_outage",
        )
        assert worker_log.read_text().count("error: worker_unavailable") == 1
        started = monotonic()
        probes = 0
        while monotonic() - started < outage_seconds:
            assert api.poll() is None and worker.poll() is None
            assert admin.get("/health/live").status_code == 200
            readiness = admin.get("/health/ready")
            assert readiness.status_code == 503 and readiness.json() == {
                "status": "not_ready",
                "stage": "schema",
            }
            unavailable = admin.get("/api/v1/auth/me")
            assert unavailable.status_code == 503
            assert unavailable.json()["error"]["code"] == "unavailable"
            assert "set-cookie" not in unavailable.headers
            assert admin.cookies.get(COOKIE) == cookie
            assert worker_log.read_text().count("error: worker_unavailable") == 1
            probes += 1
            sleep(min(5, max(0, outage_seconds - (monotonic() - started))))
        if outage_seconds:
            elapsed = monotonic() - started
            assert elapsed >= outage_seconds and probes >= 3
            print(
                "prolonged_database_outage:",
                json.dumps({"seconds": round(elapsed, 2), "probes": probes}),
            )
        assert api.poll() is None and worker.poll() is None
        restart()
        wait_until(
            lambda: admin.get("/health/ready").status_code == 200,
            "same_api_did_not_recover_database_pool",
        )
        wait_until(
            lambda: "status: worker_reconnected" in worker_log.read_text(),
            "same_worker_did_not_reconnect",
        )
        assert api.poll() is None and worker.poll() is None
        assert admin.cookies.get(COOKIE) == cookie
        assert admin.get("/api/v1/auth/me").status_code == 200
        human = admin.get(f"/api/v1/incidents/{incident_id}", params={"kind": "network"})
        assert human.status_code == 200 and human.json()["status"] == "under_review"
        assert human.json()["version"] == human_version

    verify_installed_recovery(
        sensor_env,
        tmp_path,
        fixture,
        expected_records,
        expected_rule,
        expected_matches,
        database_outage=outage,
        database_port=port,
        admission_outage=(crash, restart) if interrupt_admission else None,
    )
