from datetime import UTC, datetime
from uuid import uuid4

import pytest
from mediguard_contracts.fixture_catalog import approved_fixtures
from mediguard_contracts.machine import SourceView
from mediguard_forwarder.state import Entry, State, Store
from mediguard_runtime.durable import atomic_private, exclusive_state
from mediguard_runtime.private_files import PrivateFileError, read_private, write_private_once


def state():
    source = SourceView(
        **approved_fixtures()[0].model_dump(),
        id=uuid4(),
        tenant_id=uuid4(),
        sensor_id=uuid4(),
        capture_segment_id=uuid4(),
        created_credential_id=uuid4(),
        simulation_run_id=None,
        created_at=datetime(2026, 11, 5, tzinfo=UTC),
    )
    return State(
        origin="http://127.0.0.1:8000",
        source=source,
        generation=uuid4(),
        file_device=1,
        file_inode=2,
        completion_key=uuid4(),
    )


def test_native_private_checkpoint_and_exclusive_owner(tmp_path):
    store = Store(tmp_path / "private")
    checkpoint = state()
    with exclusive_state(store.directory):
        store.save(checkpoint)
        assert store.load() == checkpoint
        with pytest.raises(PrivateFileError, match="state_busy"):
            with exclusive_state(store.directory):
                pass
    with exclusive_state(store.directory):
        assert store.load() == checkpoint


@pytest.mark.parametrize("phase", ["flush", "replace"])
def test_failed_durability_does_not_overwrite_old_checkpoint(tmp_path, monkeypatch, phase):
    store = Store(tmp_path / "private")
    original = state()
    store.save(original)

    def fail(*args):
        raise OSError("synthetic-disk-full")

    with monkeypatch.context() as scoped:
        scoped.setattr(
            "mediguard_runtime.durable.os.fsync"
            if phase == "flush"
            else "mediguard_runtime.durable.replace_flushed",
            fail,
        )
        with pytest.raises(OSError):
            store.save(original.model_copy(update={"offset": 1}))
    assert store.load() == original
    assert not list(store.directory.glob(".pending-*"))


def test_temporary_collision_never_removes_an_existing_file(tmp_path, monkeypatch):
    store = Store(tmp_path / "private")
    chosen = uuid4()
    collision = store.directory / (".pending-" + chosen.hex)
    write_private_once(collision, b"preserve-owned-test-file")
    monkeypatch.setattr("mediguard_runtime.durable.uuid4", lambda: chosen)
    with pytest.raises(FileExistsError):
        atomic_private(store.path, b"{}")
    assert read_private(collision) == b"preserve-owned-test-file"


def test_quarantine_is_idempotent_bounded_and_contains_only_hash_metadata(tmp_path):
    store = Store(tmp_path / "private")
    checkpoint = state()
    entry = Entry(start=0, end=12, digest="0" * 64)
    store.reject(checkpoint, entry, "invalid_connection")
    store.reject(checkpoint, entry, "invalid_connection")
    assert len(list(store.quarantine.iterdir())) == 1
    raw = read_private(next(store.quarantine.iterdir()))
    assert b"invalid_connection" in raw and b"sensor_token" not in raw


def test_corrupt_or_duplicate_key_checkpoint_halts_without_reset(tmp_path):
    from mediguard_forwarder.errors import ForwarderError

    store = Store(tmp_path / "private")
    write_private_once(store.path, b'{"schema_version":1,"schema_version":1}')
    with pytest.raises(ForwarderError):
        store.load()
    assert read_private(store.path) == b'{"schema_version":1,"schema_version":1}'


def test_persisted_retry_deadline_survives_restart_and_rejects_origin_switch(tmp_path):
    from mediguard_forwarder.errors import ForwarderError, Retryable

    store = Store(tmp_path / "private")
    store.defer("http://127.0.0.1:8000", 600)
    recovered = Store(store.directory)
    with pytest.raises(Retryable, match="backoff_active"):
        recovered.retry_ready("http://127.0.0.1:8000")
    with pytest.raises(ForwarderError, match="checkpoint_binding_conflict"):
        recovered.retry_ready("https://foreign.invalid")
    recovered.clear_backoff("http://127.0.0.1:8000")
    recovered.retry_ready("http://127.0.0.1:8000")


def test_quarantine_quota_halts_without_changing_checkpoint(tmp_path):
    from mediguard_forwarder.errors import ForwarderError

    store = Store(tmp_path / "private")
    original = state()
    store.save(original)
    for index in range(1000):
        (store.quarantine / f"{index:04d}.json").write_bytes(b"x")
    with pytest.raises(ForwarderError, match="quarantine_full"):
        store.reject(original, Entry(start=0, end=12, digest="0" * 64), "invalid_connection")
    assert store.load() == original and len(list(store.quarantine.iterdir())) == 1000
