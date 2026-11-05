import pytest
from mediguard_api.detection.__main__ import main


@pytest.mark.parametrize(
    "argv",
    [
        ["--max-jobs", "0"],
        ["--max-tenants", "1001"],
        ["--max-jobs", "10001"],
        ["--after-tenant", "arbitrary-private-value"],
        ["--unexpected", "arbitrary-private-value"],
        ["--max-jobs", "arbitrary-private-value"],
    ],
)
def test_invalid_worker_arguments_never_echo_values_or_connect(argv, capsys, monkeypatch):
    def forbidden():
        raise AssertionError("invalid arguments must not read configuration")

    monkeypatch.setattr("mediguard_api.detection.__main__.Settings", forbidden)
    with pytest.raises(SystemExit) as result:
        main(argv)
    assert result.value.code == 2
    output = capsys.readouterr()
    assert "worker_usage" in output.out
    assert "arbitrary-private-value" not in output.out + output.err
