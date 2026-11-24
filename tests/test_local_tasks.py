import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from types import SimpleNamespace

import pytest
from mediguard_api.settings import Settings, local_settings

from scripts import doctor, mg


@pytest.mark.parametrize(
    ("origin", "port"),
    [
        ("http://127.0.0.1:3000", 3000),
        ("http://127.0.0.1:3001", 3001),
        ("http://localhost:4310", 4310),
    ],
)
def test_local_web_port_uses_configured_loopback_origin(origin, port):
    assert Settings(_env_file=None, web_origin=origin).development_web_port == port


@pytest.mark.parametrize(
    "origin",
    [
        "https://localhost:3001",
        "http://remote.invalid:3001",
        "http://127.0.0.1",
        "http://127.0.0.1:0",
        "http://127.0.0.1:65536",
    ],
)
def test_local_web_task_rejects_nonlocal_or_unusable_origin(origin):
    with pytest.raises(ValueError):
        _ = Settings(_env_file=None, web_origin=origin).development_web_port


def test_web_task_passes_the_configured_port_without_selecting_another(tmp_path, monkeypatch):
    (tmp_path / ".env").write_text("APP_ENV=test\nWEB_ORIGIN=http://127.0.0.1:4310\n")
    monkeypatch.setattr(mg, "ROOT", tmp_path)
    monkeypatch.setattr(mg.sys, "argv", ["mg", "web"])
    monkeypatch.delenv("MEDIGUARD_API_PORT", raising=False)
    monkeypatch.setattr(mg.shutil, "which", lambda name: name)
    calls = []
    monkeypatch.setattr(
        mg.subprocess,
        "run",
        lambda args, **kwargs: calls.append((args, kwargs)) or SimpleNamespace(returncode=0),
    )
    assert mg.main() == 0
    assert [args for args, _ in calls] == [["pnpm", "dev", "--port", "4310"]]
    kwargs = calls[0][1]
    assert {key: value for key, value in kwargs.items() if key != "env"} == {
        "cwd": tmp_path,
        "check": False,
    }
    # The child also receives the per-worktree API port for the web rewrite (88bec1f).
    assert kwargs["env"]["MEDIGUARD_API_PORT"] == "8000"


def test_invalid_web_configuration_never_starts_a_process(tmp_path, monkeypatch, capsys):
    (tmp_path / ".env").write_text("APP_ENV=test\nWEB_ORIGIN=https://remote.invalid\n")
    monkeypatch.setattr(mg, "ROOT", tmp_path)
    monkeypatch.setattr(mg.sys, "argv", ["mg", "web"])
    monkeypatch.setattr(
        mg.subprocess, "run", lambda *args, **kwargs: pytest.fail("unexpected_process")
    )
    assert mg.main() == 1
    assert capsys.readouterr().out == "error: local_web_configuration_invalid\n"


@pytest.mark.parametrize(
    "line",
    [
        "AI_ENABLED=true",
        # pragma: allowlist nextline secret -- invalid synthetic local configuration
        "SESSION_SECRET=local-config-sentinel",
    ],
)
def test_local_settings_preserves_ai_and_secret_guards(tmp_path, monkeypatch, line):
    monkeypatch.delenv("AI_ENABLED", raising=False)
    (tmp_path / ".env").write_text("APP_ENV=test\n" + line + "\n")
    with pytest.raises(ValueError) as error:
        local_settings(tmp_path)
    assert "local-config-sentinel" not in str(error.value)


@pytest.fixture
def health_server():
    responses = {
        "/api": (200, "application/json", b'{"status":"ok","stage":"schema"}'),
        "/wrong-api": (200, "application/json", b'{"status":"ok","stage":"other"}'),
        "/web": (
            200,
            "text/html",
            b"<html><head><title>MediGuard - Lab workspace</title></head></html>",
        ),
        "/foreign": (200, "text/html", b"<html><title>Another application</title></html>"),
        "/redirect": (302, "text/html", b""),
        "/fake-type": (200, "application/json", b"<title>MediGuard</title>"),
        "/oversized": (200, "text/html", b"<title>MediGuard</title>" + b" " * 262145),
        "/unready": (503, "application/json", b'{"status":"not_ready","stage":"schema"}'),
    }

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            status, content_type, body = responses[self.path]
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            if status == 302:
                self.send_header("Location", "/web")
            self.end_headers()
            try:
                self.wfile.write(body)
            except (BrokenPipeError, ConnectionResetError):
                pass

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(
        target=server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True
    )
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}"
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)
        assert not thread.is_alive()


@pytest.mark.parametrize(
    ("path", "web", "expected"),
    [
        ("/api", False, True),
        ("/wrong-api", False, False),
        ("/foreign", False, False),
        ("/web", True, True),
        ("/foreign", True, False),
        ("/redirect", True, False),
        ("/fake-type", True, False),
        ("/oversized", True, False),
        ("/unready", False, False),
    ],
)
def test_service_health_checks_actual_bounded_identity(health_server, path, web, expected):
    assert doctor.service_ready(health_server + path, web=web) is expected


def test_loopback_health_never_uses_an_external_proxy(health_server, monkeypatch):
    monkeypatch.setenv("HTTP_PROXY", "http://127.0.0.1:1")
    monkeypatch.setenv("NO_PROXY", "")
    assert doctor.service_ready(health_server + "/api")


def test_doctor_uses_the_configured_origin(tmp_path, monkeypatch):
    (tmp_path / ".env").write_text("APP_ENV=test\nWEB_ORIGIN=http://127.0.0.1:4310\n")
    (tmp_path / "package.json").write_text(
        json.dumps({"volta": {"node": "24.22.2", "pnpm": "10.33.4"}})
    )
    (tmp_path / "uv.lock").touch()
    (tmp_path / "pnpm-lock.yaml").touch()
    monkeypatch.setattr(doctor, "ROOT", tmp_path)
    monkeypatch.setattr(doctor.sys, "argv", ["doctor", "--services"])
    monkeypatch.setattr(doctor, "check", lambda *args: True)
    calls = []
    monkeypatch.setattr(
        doctor,
        "service_ready",
        lambda url, **kwargs: calls.append((url, kwargs)) or True,
        raising=False,
    )
    assert doctor.main() == 0
    assert calls[-1] == ("http://127.0.0.1:4310", {"web": True})


def test_doctor_rejects_remote_origin_before_any_http_probe(tmp_path, monkeypatch, capsys):
    (tmp_path / ".env").write_text("APP_ENV=test\nWEB_ORIGIN=https://remote.invalid\n")
    (tmp_path / "package.json").write_text(
        json.dumps({"volta": {"node": "24.22.2", "pnpm": "10.33.4"}})
    )
    monkeypatch.setattr(doctor, "ROOT", tmp_path)
    monkeypatch.setattr(doctor.sys, "argv", ["doctor", "--services"])
    monkeypatch.setattr(doctor, "check", lambda *args: True)
    monkeypatch.setattr(
        doctor, "service_ready", lambda *args, **kwargs: pytest.fail("unexpected_http")
    )
    assert doctor.main() == 1
    assert capsys.readouterr().out == "error: local_web_configuration_invalid\n"
