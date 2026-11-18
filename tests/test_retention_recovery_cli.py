import json

import pytest
from sqlalchemy.engine import make_url

from scripts import check_retention_recovery as cli


@pytest.mark.parametrize(
    ("reference", "candidate", "reason"),
    [
        ("", "", "recovery_configuration_required"),
        (
            "postgresql+psycopg://role@example.invalid/reference",
            "postgresql+psycopg://role@127.0.0.1/candidate",
            "local_recovery_database_required",
        ),
        (
            "postgresql+psycopg://role@localhost/identical",
            "postgresql+psycopg://other@127.0.0.1:5432/identical",
            "distinct_recovery_databases_required",
        ),
    ],
)
def test_recovery_cli_rejects_invalid_targets_before_connecting(
    monkeypatch, capsys, reference, candidate, reason
):
    value = "fixture-password"
    for name, raw in (("REFERENCE", reference), ("CANDIDATE", candidate)):
        dsn = make_url(raw).set(password=value).render_as_string(hide_password=False) if raw else ""
        monkeypatch.setenv("MEDIGUARD_RECOVERY_" + name + "_URL", dsn)

    def forbidden(*args):
        pytest.fail("Unsafe recovery config must never connect")

    monkeypatch.setattr(cli, "database_engine", forbidden)
    assert cli.main() == 1
    captured = capsys.readouterr()
    assert captured.err == "" and value not in captured.out
    assert json.loads(captured.out) == {"status": "blocked", "reason": reason}


@pytest.mark.parametrize(
    ("mode", "values", "reason"),
    [
        ("check-record", {}, "trusted_recovery_digest_required"),
        ("capture-record", {"RECORD_PATH": "relative.json"}, "private_recovery_path_required"),
        ("unexpected", {}, "invalid_recovery_arguments"),
    ],
)
def test_record_cli_requires_an_independent_fingerprint_and_private_path(
    monkeypatch, capsys, mode, values, reason
):
    for name in ("RECORD_PATH", "RECORD_SHA256"):
        monkeypatch.delenv("MEDIGUARD_RECOVERY_" + name, raising=False)
    for name, value in values.items():
        monkeypatch.setenv("MEDIGUARD_RECOVERY_" + name, value)

    def forbidden(*args):
        pytest.fail("Invalid record configuration must never access a database")

    monkeypatch.setattr(cli, "database_engine", forbidden)
    assert cli.main([mode]) == 1
    assert json.loads(capsys.readouterr().out) == {"status": "blocked", "reason": reason}
