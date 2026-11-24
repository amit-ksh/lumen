"""Forwarder ``identity`` mode: sends only a packaged, digest-pinned synthetic identity fixture (ADR-0048).

There is no source session and no local checkpoint: batch ids are derived deterministically from
the fixture id and optional run id, and the server is idempotent by stable record key, so a
restart or retry can neither duplicate observations nor alerts. The server still refuses unless
the workspace switch and the sensor opt-in are both on. Nothing is probed or captured.
"""

from dataclasses import dataclass
from uuid import UUID, uuid5

from mediguard_contracts.identity_catalog import reviewed_identity_input
from mediguard_contracts.machine import IdentityBatchReceipt, IdentityIngestRequest, IngestRow

from mediguard_forwarder.transport import Transport, retry

BATCH_SIZE = 100
NAMESPACE = UUID("0b6d1c7e-4a39-5c1e-8d36-7a2f4e9c5b10")


@dataclass(frozen=True)
class IdentityResult:
    fixture_id: str
    batches: int
    accepted: int
    duplicate: int
    rejected: int


def _send(transport: Transport, payload: IdentityIngestRequest) -> IdentityBatchReceipt:
    return retry(lambda: transport.ingest_identity(payload))


def send_identity_fixture(
    transport: Transport, fixture_id: str, *, run_id: UUID | None = None
) -> IdentityResult:
    entry, rows = reviewed_identity_input(fixture_id)
    suffix = f"-{run_id}" if run_id is not None else ""
    accepted = duplicate = rejected = batches = 0
    for start in range(0, len(rows), BATCH_SIZE):
        chunk = rows[start : start + BATCH_SIZE]
        payload = IdentityIngestRequest(
            batch_id=uuid5(NAMESPACE, f"{entry.fixture_id}:{run_id or 'canonical'}:{start}"),
            records=tuple(
                IngestRow(stable_record_key=key + suffix, zeek_json=raw) for key, raw, _ in chunk
            ),
        )
        receipt = _send(transport, payload)
        batches += 1
        accepted += receipt.accepted_count
        duplicate += receipt.duplicate_count
        rejected += receipt.rejected_count
    return IdentityResult(entry.fixture_id, batches, accepted, duplicate, rejected)
