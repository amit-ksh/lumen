from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from scripts import secrets_rotate

NOW = datetime(2026, 11, 20, 12, 0, tzinfo=UTC)
OLD_SESSION = "s" * 40
OLD_PEPPER = "p" * 40


def env_text(*extra: str) -> str:
    return (
        "\n".join(
            [
                "APP_ENV=development",
                f"SESSION_SECRET={OLD_SESSION}",
                f"SENSOR_TOKEN_PEPPER={OLD_PEPPER}",
                *extra,
            ]
        )
        + "\n"
    )


def test_plan_promotes_current_to_previous_with_deadline() -> None:
    plan = secrets_rotate.build_plan(env_text(), NOW, timedelta(hours=24), retire=False)
    assert not plan.refusals and len(plan.actions) == 2
    values = dict(line.split("=", 1) for line in plan.text.splitlines())
    assert values["SESSION_SECRET_PREVIOUS"] == OLD_SESSION
    assert values["SENSOR_TOKEN_PEPPER_PREVIOUS"] == OLD_PEPPER
    assert values["SESSION_SECRET"] != OLD_SESSION and len(values["SESSION_SECRET"]) == 64
    assert values["SENSOR_TOKEN_PEPPER_PREVIOUS_UNTIL"] == "2026-11-21T12:00:00+00:00"
    assert OLD_SESSION not in "".join(plan.actions) and values["SESSION_SECRET"] not in "".join(
        plan.actions
    )


def test_refuses_refs_placeholders_and_unretired_previous() -> None:
    managed = secrets_rotate.build_plan(
        "SESSION_SECRET_REF=file:/run/secrets/x\nSENSOR_TOKEN_PEPPER=replace-with-generated\n",
        NOW,
        timedelta(hours=1),
        retire=False,
    )
    assert not managed.actions and len(managed.refusals) == 2
    pending = secrets_rotate.build_plan(
        env_text("SESSION_SECRET_PREVIOUS=" + "x" * 40), NOW, timedelta(hours=1), retire=False
    )
    assert any("retire it first" in line for line in pending.refusals)


def test_retire_drops_previous_entries() -> None:
    rotated = secrets_rotate.build_plan(env_text(), NOW, timedelta(hours=1), retire=False)
    retired = secrets_rotate.build_plan(rotated.text, NOW, timedelta(hours=1), retire=True)
    assert "_PREVIOUS" not in retired.text and "SESSION_SECRET=" in retired.text


def test_cli_dry_run_writes_nothing_and_apply_replaces_atomically(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = tmp_path / ".env"
    path.write_text(env_text(), encoding="utf-8")
    assert secrets_rotate.main(["--dry-run", "--env-file", str(path)]) == 0
    assert path.read_text(encoding="utf-8") == env_text()
    assert secrets_rotate.main(["--apply", "--env-file", str(path)]) == 0
    applied = path.read_text(encoding="utf-8")
    assert f"SESSION_SECRET_PREVIOUS={OLD_SESSION}" in applied
    printed = capsys.readouterr().out
    assert OLD_SESSION not in printed and OLD_PEPPER not in printed
    assert [p.name for p in tmp_path.iterdir()] == [".env"]
    assert secrets_rotate.main(["--apply", "--env-file", str(path)]) == 1  # previous pending
    assert secrets_rotate.main(["--apply", "--grace-hours", "0", "--env-file", str(path)]) == 2
    assert secrets_rotate.main(["--dry-run", "--env-file", str(tmp_path / "missing")]) == 1
