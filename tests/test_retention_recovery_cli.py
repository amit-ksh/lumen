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
