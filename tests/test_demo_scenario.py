"""Demo scenario seed: refusal of non-lab configuration and fixture re-basing (no database)."""

import json
from types import SimpleNamespace

import httpx
import pytest
from lumen_contracts.dns_catalog import reviewed_dns_input

from scripts import demo_scenario
from scripts.demo_scenario import ScenarioError, refuse_non_lab

LAB_URL = "postgresql+psycopg://lumen:x@127.0.0.1:55440/lumen_dev"


class Secret:
    def __init__(self, value: str) -> None:
        self.value = value

    def get_secret_value(self) -> str:
        return self.value


def settings(**overrides):
    base = {
        "app_env": "development",
        "ai_enabled": False,
        "database_url": Secret(LAB_URL),
        "session_secret": Secret("s" * 40),
        "demo_mode": True,
        "web_origin": "http://127.0.0.1:3010",
    }
    return SimpleNamespace(**{**base, **overrides})


def test_the_lab_configuration_is_accepted():
    refuse_non_lab(settings(), 8010)


@pytest.mark.parametrize(
    "overrides",
    [
        {"app_env": "test"},
        {"app_env": "demo"},
        {"app_env": "production"},
        {"ai_enabled": True},
        {"demo_mode": False},
        {"database_url": None},
        {"database_url": Secret(LAB_URL.replace("127.0.0.1", "db.example.test"))},
        {"database_url": Secret(LAB_URL.replace("lumen_dev", "lumen_prod"))},
        {"database_url": Secret(LAB_URL.replace("55440", "6543"))},
        {"web_origin": "https://app.example.test"},
    ],
)
def test_anything_but_the_local_lab_is_refused(overrides):
    with pytest.raises(ScenarioError) as refusal:
        refuse_non_lab(settings(**overrides), 8010)
    assert refusal.value.code == "lab_configuration_required"


def test_a_privileged_port_is_refused():
    with pytest.raises(ScenarioError):
        refuse_non_lab(settings(), 80)


def test_main_refuses_before_any_request(monkeypatch, capsys):
    def forbidden(*args, **kwargs):
        raise AssertionError("no HTTP client may be created")

    monkeypatch.setattr(httpx, "Client", forbidden)
    monkeypatch.setenv("APP_ENV", "test")
    assert demo_scenario.main([]) == 1
    assert "error:" in capsys.readouterr().out


def test_rebasing_changes_only_the_clock():
    _, rows = reviewed_dns_input("dns-v1-positive")
    for _, raw, _ in rows:
        moved = json.loads(demo_scenario._rebase(raw, 1_800_000_000))
        original = json.loads(raw)
        assert moved.pop("ts") == 1_800_000_000
        original.pop("ts")
        assert moved == original


def test_operation_ids_are_deterministic_and_distinct():
    assert demo_scenario._op("incident", "create") == demo_scenario._op("incident", "create")
    assert demo_scenario._op("incident", "note", "1") != demo_scenario._op("incident", "note", "2")


def test_worm_conflict_reports_fresh_bucket_without_echoing_subprocess_output(monkeypatch):
    endpoint = "http://127.0.0.1:19000"
    monkeypatch.setattr(
        httpx,
        "get",
        lambda url, **kwargs: httpx.Response(200, request=httpx.Request("GET", url)),
    )
    monkeypatch.setattr(
        demo_scenario,
        "_run",
        lambda command: SimpleNamespace(
            returncode=1,
            stdout="tenant=synthetic-lab status=refused code=anchor_object_conflict\n",
            stderr="arbitrary subprocess output",
        ),
    )
    status, detail = demo_scenario.real_effects(8012, endpoint).anchor()
    assert status == "refused"
    assert detail == "anchor_object_conflict. Set AUDIT_ANCHOR_BUCKET to a fresh lab bucket name."
