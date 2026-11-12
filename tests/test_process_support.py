"""A concurrently exited child needs no kill; a still-running child must fail cleanup."""

from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from tests.integration import process_support


@pytest.mark.parametrize("exit_during_kill", [True, False])
def test_windows_cleanup_retains_running_process_failure(monkeypatch, exit_during_kill):
    process = Mock(pid=123)
    process.poll.side_effect = [None, 1 if exit_during_kill else None]
    process.wait.return_value = 1
    monkeypatch.setattr(process_support, "os", SimpleNamespace(name="nt"))
    monkeypatch.setattr(process_support.shutil, "which", lambda *args, **kwargs: "taskkill")
    monkeypatch.setattr(process_support.subprocess, "CREATE_NO_WINDOW", 0, raising=False)
    kill = Mock(return_value=SimpleNamespace(returncode=1))
    monkeypatch.setattr(process_support.subprocess, "run", kill)
    if exit_during_kill:
        process_support.stop_owned_process(process, {"PATH": "owned-runtime"})
        process.wait.assert_called_once_with(timeout=10)
    else:
        with pytest.raises(AssertionError, match="owned_process_tree_did_not_stop"):
            process_support.stop_owned_process(process, {"PATH": "owned-runtime"})
        process.wait.assert_not_called()
    assert kill.call_args.args[0] == ["taskkill", "/PID", "123", "/T", "/F"]
