import hashlib
import json
from datetime import UTC, datetime, timedelta
from itertools import islice
from pathlib import Path
from uuid import UUID

from mediguard_contracts.machine import HeartbeatRequest, SourceView
from mediguard_contracts.network import Contract, Fingerprint
from mediguard_runtime.durable import atomic_private
from mediguard_runtime.private_files import (
    ensure_private_directory,
    read_private,
    write_private_once,
)
from pydantic import AwareDatetime, Field

from mediguard_forwarder.errors import ForwarderError, Retryable


class Backoff(Contract):
    origin: str = Field(max_length=2048)
    not_before: AwareDatetime


class Entry(Contract):
    start: int = Field(strict=True, ge=0, le=2_097_152)
    end: int = Field(strict=True, ge=1, le=2_097_152)
    digest: Fingerprint


class Pending(Contract):
    batch_id: UUID
    entries: tuple[Entry, ...] = Field(min_length=1, max_length=500)


class State(Contract):
    schema_version: int = Field(strict=True, ge=1, le=1, default=1)
    origin: str = Field(max_length=2048)
    source: SourceView
    generation: UUID
    file_device: int = Field(strict=True, ge=0, le=2**128 - 1)
    file_inode: int = Field(strict=True, ge=0, le=2**128 - 1)
    offset: int = Field(strict=True, ge=0, le=2_097_152, default=0)
    line_index: int = Field(strict=True, ge=0, le=11000, default=0)
    prefix_sha256: Fingerprint = hashlib.sha256(b"").hexdigest()
    pending: Pending | None = None
    quarantine_count: int = Field(strict=True, ge=0, le=1000, default=0)
    completion_key: UUID
    completion_id: UUID | None = None
    pending_heartbeat: HeartbeatRequest | None = None


def unique_json(raw: bytes) -> object:
    def pairs(items: list[tuple[str, object]]) -> dict[str, object]:
        result: dict[str, object] = {}
        for key, value in items:
            if key in result:
                raise ForwarderError("invalid_json")
            result[key] = value
        return result

    def constant(value: str) -> None:
        raise ForwarderError("invalid_json")

    try:
        return json.loads(raw, object_pairs_hook=pairs, parse_constant=constant)
    except (ValueError, UnicodeError, RecursionError):
        raise ForwarderError("invalid_json") from None


class Store:
    def __init__(self, directory: Path) -> None:
        self.directory = directory
        ensure_private_directory(directory)
        self.path = directory / "checkpoint.json"
        self.quarantine = directory / "quarantine"
        ensure_private_directory(self.quarantine)

    def retry_ready(self, origin: str) -> None:
        path = self.directory / "backoff.json"
        if path.exists():
            raw = read_private(path)
            unique_json(raw)
            backoff = Backoff.model_validate_json(raw, strict=True)
            if backoff.origin != origin:
                raise ForwarderError("checkpoint_binding_conflict")
            delay = (backoff.not_before - datetime.now(UTC)).total_seconds()
            if delay > 0:
                raise Retryable("backoff_active", delay)

    def defer(self, origin: str, delay: float) -> None:
        try:
            until = datetime.now(UTC) + timedelta(seconds=max(0, delay))
        except OverflowError:
            until = datetime.max.replace(tzinfo=UTC)
        atomic_private(
            self.directory / "backoff.json",
            Backoff(origin=origin, not_before=until).model_dump_json().encode(),
        )

    def clear_backoff(self, origin: str) -> None:
        path = self.directory / "backoff.json"
        if path.exists():
            atomic_private(
                path,
                Backoff(origin=origin, not_before=datetime(1970, 1, 1, tzinfo=UTC))
                .model_dump_json()
                .encode(),
            )

    def load(self) -> State | None:
        if self.path.is_symlink():
            raise ForwarderError("unsafe_checkpoint")
        if not self.path.exists():
            return None
        raw = read_private(self.path, max_bytes=262_144)
        unique_json(raw)
        try:
            return State.model_validate_json(raw, strict=True)
        except ValueError:
            raise ForwarderError("invalid_checkpoint") from None

    def save(self, state: State) -> None:
        checked = State.model_validate(state.model_dump(), strict=True)
        atomic_private(self.path, checked.model_dump_json().encode(), max_bytes=262_144)

    def reject(self, state: State, entry: Entry, code: str) -> None:
        allowed = {
            "invalid_connection",
            "line_too_large",
            "duplicate_json_key",
            "nonfinite_number",
            "expected_object",
            "unreviewed_record",
            "record_conflict",
            "source_completed",
        }
        if code not in allowed:
            raise ForwarderError("invalid_outcome")
        content = json.dumps(
            {
                "schema_version": 1,
                "generation": str(state.generation),
                "file_device": state.file_device,
                "file_inode": state.file_inode,
                "offset": entry.start,
                "length": entry.end - entry.start,
                "sha256": entry.digest,
                "reason": code,
            },
            sort_keys=True,
            separators=(",", ":"),
        ).encode()
        name = hashlib.sha256(content).hexdigest() + ".json"
        path = self.quarantine / name
        if path.exists():
            if read_private(path) != content:
                raise ForwarderError("quarantine_conflict")
            return
        entries = list(islice(self.quarantine.iterdir(), 1001))
        if (
            len(entries) >= 1000
            or sum(item.lstat().st_size for item in entries) + len(content) > 1_048_576
        ):
            raise ForwarderError("quarantine_full")
        write_private_once(path, content)
