import hashlib
import json
import os
from collections.abc import Callable
from pathlib import Path
from uuid import UUID, uuid4, uuid5

from lumen_contracts.fixture_catalog import ApprovedFixture, reviewed_input
from lumen_contracts.machine import (
    HeartbeatRequest,
    IngestRequest,
    IngestRow,
    PcapSourceRegister,
    QnxLabTapSourceRegister,
    ReportedCaptureState,
    SourceComplete,
    SourceRegister,
)
from lumen_contracts.network import (
    MAX_BODY_BYTES,
    MetadataDecodeError,
    ZeekConnection,
    parse_connection,
    record_digest,
)
from lumen_contracts.pcap_catalog import ApprovedPcap, reviewed_pcap_input

from lumen_forwarder.errors import ForwarderError, SplitBatch
from lumen_forwarder.qnx_tap import TapInput
from lumen_forwarder.reader import FileIdentity, Line, identity, read_lines
from lumen_forwarder.state import Entry, Pending, State, Store
from lumen_forwarder.transport import Transport, retry


def prefix_hash(path: Path, count: int) -> str:
    expected = identity(path)
    digest = hashlib.sha256()
    descriptor = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
    try:
        actual = os.fstat(descriptor)
        if FileIdentity(actual.st_dev, actual.st_ino) != expected:
            raise ForwarderError("input_changed")
        with os.fdopen(descriptor, "rb", closefd=False) as handle:
            remaining = count
            while remaining:
                data = handle.read(min(65536, remaining))
                if not data:
                    raise ForwarderError("input_changed")
                digest.update(data)
                remaining -= len(data)
    finally:
        os.close(descriptor)
    return digest.hexdigest()


class Forwarder:
    def __init__(
        self,
        transport: Transport,
        store: Store,
        path: Path,
        fixture_id: str,
        *,
        simulation_run_id: UUID | None = None,
        reviewed_pcap: bool = False,
        tap: TapInput | None = None,
    ) -> None:
        self.transport, self.store, self.path = transport, store, path
        self.reviewed_pcap = reviewed_pcap
        self.tap = tap
        self.approved: ApprovedFixture | ApprovedPcap | TapInput
        self.expected: tuple[tuple[str, ZeekConnection], ...]
        if tap is not None:
            self.approved, self.expected = tap, tap.expected
        else:
            self.approved, self.expected = (
                reviewed_pcap_input(fixture_id) if reviewed_pcap else reviewed_input(fixture_id)
            )
        self.simulation_run_id = simulation_run_id

    def _retry[T](self, operation: Callable[[], T]) -> T:
        self.store.retry_ready(self.transport.origin)
        result = retry(
            operation, on_failure=lambda delay: self.store.defer(self.transport.origin, delay)
        )
        self.store.clear_backoff(self.transport.origin)
        return result

    def pulse(self, state: State) -> State:
        if state.pending_heartbeat is None:
            state = state.model_copy(
                update={
                    "pending_heartbeat": HeartbeatRequest(
                        heartbeat_id=uuid4(),
                        forwarder_version="0.0.0",
                        reported_capture_state=ReportedCaptureState.NOT_APPLICABLE,
                    )
                }
            )
            self.store.save(state)
        assert state.pending_heartbeat is not None
        payload = state.pending_heartbeat
        ack = self._retry(lambda: self.transport.heartbeat(payload))
        if ack.sensor_id != state.source.sensor_id:
            raise ForwarderError("invalid_receipt")
        state = state.model_copy(update={"pending_heartbeat": None})
        self.store.save(state)
        return state

    def _registration(self) -> SourceRegister | PcapSourceRegister | QnxLabTapSourceRegister:
        if self.tap is not None:
            return self.tap.registration
        if self.reviewed_pcap:
            # The server resolves every digest from its own catalog; none is sent.
            return PcapSourceRegister(
                input_kind="reviewed_pcap",
                catalog_id=self.approved.fixture_id,
                simulation_run_id=self.simulation_run_id,
            )
        return SourceRegister(
            mode="fixture",
            fixture_id=self.approved.fixture_id,
            manifest_sha256=self.approved.manifest_sha256,
            content_sha256=self.approved.content_sha256,
            simulation_run_id=self.simulation_run_id,
        )

    def start(self) -> State:
        previous = self.store.load()
        if previous is not None and previous.origin != self.transport.origin:
            raise ForwarderError("checkpoint_binding_conflict")
        source = self._retry(
            lambda: (
                self.transport.source(previous.source.id)
                if previous is not None
                else self.transport.register(self._registration())
            )
        )
        if (
            source.fixture_id != self.approved.fixture_id
            or source.manifest_sha256 != self.approved.manifest_sha256
            or source.content_sha256 != self.approved.content_sha256
            or source.simulation_run_id != self.simulation_run_id
            or (source.source_type == "zeek") != isinstance(self.approved, ApprovedPcap | TapInput)
            or (self.tap is not None) != (source.provenance == "qnx_lab_tap")
            or (
                self.tap is not None
                and (
                    source.tap_packet_count != self.tap.registration.packet_count
                    or source.tap_payload_bytes != 0
                )
            )
            or (
                isinstance(self.approved, ApprovedPcap | TapInput)
                and (
                    source.pcap_sha256 != self.approved.pcap_sha256
                    or source.zeek_runtime_digest != self.approved.zeek_runtime_digest
                )
            )
            or source.record_count != self.approved.record_count
            or source.synthetic_start_at != self.approved.synthetic_start_at
            or source.synthetic_end_at != self.approved.synthetic_end_at
        ):
            raise ForwarderError("source_binding_conflict")
        known = self._retry(lambda: self.transport.existing_completion(source.id))
        key = known.completion_key if known is not None else uuid4()
        if known is not None:
            facts = [
                1,
                self.approved.manifest_sha256,
                self.approved.content_sha256,
                [[key, record_digest(record)] for key, record in sorted(self.expected)],
            ]
            if (
                known.accepted_count != self.approved.record_count
                or known.synthetic_start_at != self.approved.synthetic_start_at
                or known.watermark_at != self.approved.synthetic_end_at
                or known.facts_sha256
                != hashlib.sha256(json.dumps(facts, separators=(",", ":")).encode()).hexdigest()
            ):
                raise ForwarderError("invalid_completion")
        if previous is not None:
            if previous.origin != self.transport.origin or previous.source != source:
                raise ForwarderError("checkpoint_binding_conflict")
            if previous.completion_id is not None and (
                known is None or previous.completion_id != known.id
            ):
                raise ForwarderError("completion_binding_conflict")
            if known is not None and previous.completion_key != key:
                previous = previous.model_copy(update={"completion_key": key})
                self.store.save(previous)
            return previous
        current = identity(self.path)
        state = State(
            origin=self.transport.origin,
            source=source,
            generation=uuid4(),
            file_device=current.device,
            file_inode=current.inode,
            completion_key=key,
        )
        self.store.save(state)
        return state

    def _input(self, state: State) -> tuple[Path, State]:
        expected = FileIdentity(state.file_device, state.file_inode)
        # Pending bytes may remain under an explicit bounded rotation suffix.
        candidates = [self.path] + [
            self.path.with_name(self.path.name + f".{index}") for index in range(1, 9)
        ]
        if state.pending is not None:
            for candidate in candidates:
                if candidate.exists() and identity(candidate) == expected:
                    if prefix_hash(candidate, state.offset) != state.prefix_sha256:
                        raise ForwarderError("pending_input_changed")
                    return candidate, state
            raise ForwarderError("pending_input_unavailable")
        current = identity(self.path)
        unchanged = current == expected and self.path.stat().st_size >= state.offset
        if unchanged:
            unchanged = prefix_hash(self.path, state.offset) == state.prefix_sha256
        if not unchanged:
            state = state.model_copy(
                update={
                    "generation": uuid4(),
                    "file_device": current.device,
                    "file_inode": current.inode,
                    "offset": 0,
                    "line_index": 0,
                    "prefix_sha256": hashlib.sha256(b"").hexdigest(),
                    "quarantine_count": 0,
                    "completion_id": None,
                }
            )
            self.store.save(state)
        return self.path, state

    def _rows(
        self, state: State, lines: tuple[Line, ...]
    ) -> tuple[list[tuple[int, IngestRow]], dict[int, str]]:
        valid: list[tuple[int, IngestRow]] = []
        rejected: dict[int, str] = {}
        for index, line in enumerate(lines):
            ordinal = state.line_index + index
            if line.raw is None:
                rejected[index] = "line_too_large"
                continue
            try:
                record = parse_connection(line.raw)
                if ordinal >= len(self.expected) or record_digest(record) != record_digest(
                    self.expected[ordinal][1]
                ):
                    rejected[index] = "unreviewed_record"
                    continue
                valid.append(
                    (
                        index,
                        IngestRow(
                            stable_record_key=self.expected[ordinal][0],
                            zeek_json=line.raw.decode("utf-8"),
                        ),
                    )
                )
            except MetadataDecodeError as exc:
                rejected[index] = exc.code
        return valid, rejected

    def _send(
        self, state: State, batch_id: UUID, rows: list[tuple[int, IngestRow]]
    ) -> dict[int, str]:
        payload = IngestRequest(
            source_session_id=state.source.id,
            batch_id=batch_id,
            records=tuple(row for _, row in rows),
        )
        try:
            if len(payload.model_dump_json().encode()) > MAX_BODY_BYTES:
                raise SplitBatch("body_too_large")
            ack = self._retry(lambda: self.transport.ingest(payload))
        except SplitBatch:
            if len(rows) == 1:
                raise ForwarderError("single_record_too_large") from None
            middle = len(rows) // 2
            return {
                **self._send(state, uuid5(batch_id, "left"), rows[:middle]),
                **self._send(state, uuid5(batch_id, "right"), rows[middle:]),
            }
        return {
            rows[result.index][0]: result.code
            for result in ack.results
            if result.outcome == "rejected"
        }

    def step(self, state: State) -> State:
        path, state = self._input(state)
        current, lines = read_lines(
            path, state.offset, limit=len(state.pending.entries) if state.pending else 500
        )
        if current != FileIdentity(state.file_device, state.file_inode):
            raise ForwarderError("input_changed")
        entries = tuple(Entry(start=line.start, end=line.end, digest=line.digest) for line in lines)
        if state.pending is not None:
            if entries != state.pending.entries:
                raise ForwarderError("pending_input_changed")
        elif entries:
            state = state.model_copy(update={"pending": Pending(batch_id=uuid4(), entries=entries)})
            self.store.save(state)  # Before the first attempt, including any split children.
        if entries:
            assert state.pending is not None
            valid, rejected = self._rows(state, lines)
            if valid:
                rejected.update(self._send(state, state.pending.batch_id, valid))
            after_identity, after_lines = read_lines(path, state.offset, limit=len(entries))
            if (
                after_identity != current
                or tuple(
                    Entry(start=line.start, end=line.end, digest=line.digest)
                    for line in after_lines
                )
                != entries
            ):
                raise ForwarderError("pending_input_changed")
            for index, code in sorted(rejected.items()):
                self.store.reject(state, entries[index], code)
            # Quarantine must be durable before this contiguous prefix advances.
            state = state.model_copy(
                update={
                    "offset": entries[-1].end,
                    "line_index": state.line_index + len(entries),
                    "pending": None,
                    "prefix_sha256": prefix_hash(path, entries[-1].end),
                    "quarantine_count": state.quarantine_count + len(rejected),
                }
            )
            self.store.save(state)
            return state
        if (
            state.offset == path.stat().st_size
            and state.line_index == len(self.expected)
            and state.quarantine_count == 0
            and state.completion_id is None
        ):
            ack = self._retry(
                lambda: self.transport.complete(
                    str(state.source.id), SourceComplete(completion_key=state.completion_key)
                )
            )
            if (
                ack.accepted_count != self.approved.record_count
                or ack.synthetic_start_at != self.approved.synthetic_start_at
                or ack.watermark_at != self.approved.synthetic_end_at
            ):
                raise ForwarderError("invalid_completion")
            facts = [
                1,
                self.approved.manifest_sha256,
                self.approved.content_sha256,
                [[key, record_digest(record)] for key, record in sorted(self.expected)],
            ]
            if (
                ack.facts_sha256
                != hashlib.sha256(json.dumps(facts, separators=(",", ":")).encode()).hexdigest()
            ):
                raise ForwarderError("invalid_completion")
            state = state.model_copy(update={"completion_id": ack.id})
            self.store.save(state)
        return state
