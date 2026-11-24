"""Forwarder ``dns`` mode: sends only a packaged, digest-pinned synthetic DNS fixture (ADR-0047).

There is no source session and no local checkpoint: batch ids are derived deterministically from
the fixture id and optional run id, and the server is idempotent by stable record key, so a
restart or retry can neither duplicate observations nor alerts. The server still refuses unless
the workspace switch and the sensor opt-in are both on.
"""

from dataclasses import dataclass
from uuid import UUID, uuid5

from mediguard_contracts.dns_catalog import reviewed_dns_input
from mediguard_contracts.machine import DnsBatchReceipt, DnsIngestRequest, IngestRow

from mediguard_forwarder.transport import Transport, retry

BATCH_SIZE = 100
NAMESPACE = UUID("6f3c2a58-6a4e-5f0a-9a52-0d6f8f6a2d41")


@dataclass(frozen=True)
class DnsResult:
    fixture_id: str
    batches: int
    accepted: int
    duplicate: int
    rejected: int


def _send(transport: Transport, payload: DnsIngestRequest) -> DnsBatchReceipt:
    return retry(lambda: transport.ingest_dns(payload))


def send_dns_fixture(
    transport: Transport, fixture_id: str, *, run_id: UUID | None = None
) -> DnsResult:
    entry, rows = reviewed_dns_input(fixture_id)
    suffix = f"-{run_id}" if run_id is not None else ""
    accepted = duplicate = rejected = batches = 0
    for start in range(0, len(rows), BATCH_SIZE):
        chunk = rows[start : start + BATCH_SIZE]
        payload = DnsIngestRequest(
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
    return DnsResult(entry.fixture_id, batches, accepted, duplicate, rejected)
