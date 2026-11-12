"""Actual ENOSPC in an explicitly bounded Linux test tmpfs, never host storage."""

import errno
import os
import stat
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest

from tests.integration.test_forwarder_tcp import tcp_ingestion_ack as tcp_ingestion_ack
from tests.integration.test_forwarder_tcp import tcp_pipeline as tcp_pipeline
from tests.integration.test_forwarder_tcp import verify_cli_recovery

pytestmark = [pytest.mark.postgres, pytest.mark.capacity]
SPOOL = Path("/spool")
LIMIT = 4 * 1024 * 1024


@pytest.mark.parametrize(
    ("fixture", "expected_records", "matches"),
    [("new-peer", 1, {"NET-001": 1}), ("failures", 6, {"NET-003": 2})],
)
def test_cli_disk_full_after_commit_retains_pending_and_recovers_exactly(
    sensor_env, tcp_pipeline, tcp_ingestion_ack, tmp_path, fixture, expected_records, matches
):
    assert sys.platform == "linux", "requires_the_isolated_linux_resource_profile"
    info = SPOOL.lstat()
    assert stat.S_ISDIR(info.st_mode) and not SPOOL.is_symlink()
    assert SPOOL.resolve() == SPOOL and info.st_uid == os.getuid()
    assert stat.S_IMODE(info.st_mode) == 0o700 and not list(SPOOL.iterdir())
    assert (
        subprocess.check_output(["stat", "--file-system", "--format=%T", str(SPOOL)]) == b"tmpfs\n"
    )
    assert info.st_dev not in {Path("/").stat().st_dev, tmp_path.stat().st_dev}
    capacity = os.statvfs(SPOOL)
    assert 0 < capacity.f_blocks * capacity.f_frsize <= LIMIT
    with TemporaryDirectory(prefix="mg-disk-", dir=SPOOL) as name:
        directory = Path(name)
        assert directory.resolve().is_relative_to(SPOOL)
        filler = directory / "owned-zero-filler"
        owned = False

        def fill():
            nonlocal owned
            assert not filler.exists() and not owned
            exhausted = False
            with filler.open("xb", buffering=0) as stream:
                owned = True
                for _ in range(LIMIT // 65_536 + 1):
                    try:
                        stream.write(b"\0" * 65_536)
                    except OSError as error:
                        assert error.errno == errno.ENOSPC
                        exhausted = True
                        break
                assert exhausted, "bounded_tmpfs_did_not_return_enospc"
            full = os.statvfs(SPOOL)
            assert full.f_bavail * full.f_frsize == 0
            assert filler.stat().st_size <= LIMIT

        def free():
            nonlocal owned
            if owned:
                assert filler.is_file() and not filler.is_symlink()
                filler.unlink()
                owned = False
                available = os.statvfs(SPOOL)
                assert available.f_bavail * available.f_frsize > LIMIT // 2

        verify_cli_recovery(
            sensor_env,
            tcp_pipeline,
            tcp_ingestion_ack,
            directory,
            fixture,
            expected_records,
            matches,
            log_directory=tmp_path,
            storage_fault=(fill, free),
        )
    assert not list(SPOOL.iterdir())
