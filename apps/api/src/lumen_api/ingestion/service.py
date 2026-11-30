import hashlib
import hmac
import json
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID, uuid4

from lumen_contracts.fixture_catalog import reviewed_input
from lumen_contracts.network import (
    MetadataDecodeError,
    SourceContext,
    ZeekConnection,
    normalize_connection,
    parse_connection,
    record_digest,
)
from lumen_contracts.pcap_catalog import reviewed_pcap_input
from sqlalchemy import select
from sqlalchemy.orm import Session

from lumen_api.audit.service import AuditActor, AuditMetadata, append_audit
from lumen_api.baselines.service import effective_baseline
from lumen_api.detection.clock import admit
from lumen_api.detection.temporal_models import SourceWindowClock
from lumen_api.errors import ApiError
from lumen_api.ingestion.models import (
    EvaluationJob,
    EventIdentityCandidate,
    IngestBatch,
    IngestResult,
    NetworkEvent,
)
from lumen_api.ingestion.schemas import BatchReceipt, IngestRequest, IngestRow, RowOutcome
from lumen_api.inventory.resolver import resolve_static_identity
from lumen_api.sensors.service import SensorIdentity
from lumen_api.sources.models import SourceCompletion, SourceSession
from lumen_api.sources.service import owned_source, tap_record_key


@dataclass(frozen=True)
class ParsedRow:
    key: str
    digest: str
    record: ZeekConnection | None
    error: str | None


def parse_row(row: IngestRow) -> ParsedRow:
    try:
        raw = row.zeek_json.encode("utf-8")
        record = parse_connection(raw)
        return ParsedRow(row.stable_record_key, record_digest(record), record, None)
    except UnicodeError:
        error = "invalid_connection"
    except MetadataDecodeError as exc:
        error = exc.code
    # Hash only; malformed text never enters persistent receipts, audit or logs.
    digest = hashlib.sha256(row.zeek_json.encode("utf-8", errors="surrogatepass")).hexdigest()
    return ParsedRow(row.stable_record_key, digest, None, error)


def receipt(session: Session, batch: IngestBatch) -> BatchReceipt:
    rows = tuple(
        RowOutcome.model_validate(row)
        for row in session.scalars(
            select(IngestResult)
            .where(
                IngestResult.tenant_id == batch.tenant_id,
                IngestResult.batch_id == batch.id,
            )
            .order_by(IngestResult.index)
            .limit(500)
        )
    )
    if len(rows) != batch.input_count or tuple(row.index for row in rows) != tuple(
        range(batch.input_count)
    ):
        raise ApiError(503, "receipt_unavailable", "Receipt is unavailable")
    return BatchReceipt(
        batch_id=batch.batch_key,
        source_session_id=batch.source_session_id,
        received_at=batch.received_at,
        input_count=batch.input_count,
        accepted_count=sum(row.outcome == "accepted" for row in rows),
        duplicate_count=sum(row.outcome == "duplicate" for row in rows),
        rejected_count=sum(row.outcome == "rejected" for row in rows),
        results=rows,
    )


def reviewed_hashes(source: SourceSession, keys: set[str]) -> dict[str, str]:
    try:
        approved, records = (
            reviewed_pcap_input(source.fixture_id)
            if source.source_type == "zeek"
            else reviewed_input(source.fixture_id)
        )
    except (ValueError, OSError):
        raise ApiError(503, "source_input_unavailable", "Reviewed input is unavailable") from None
    if not (
        hmac.compare_digest(source.manifest_sha256, approved.manifest_sha256)
        and hmac.compare_digest(source.content_sha256, approved.content_sha256)
    ):
        raise ApiError(503, "source_input_unavailable", "Reviewed input is unavailable")
    return {key: record_digest(record) for key, record in records if key in keys}


def tap_row_accepted(source: SourceSession, row: ParsedRow) -> bool:
    """Lab-tap rows have no packaged catalog; bind each to the registered key shape and window.

    The key must be this source's own ``qnx-<pcap digest prefix>-<ordinal>`` within the declared
    record count, no application service label may be present, and the source time must fall in
    the registered window (the completion check then requires the exact bounds).
    """
    record = row.record
    assert record is not None and source.pcap_sha256 is not None
    prefix = tap_record_key(source.pcap_sha256, 0).rsplit("-", 1)[0] + "-"
    tail = row.key[len(prefix) :]
    return (
        row.key.startswith(prefix)
        and len(tail) == 5
        and tail.isdigit()
        and int(tail) < source.record_count
        and record.service is None
        and source.synthetic_start_at <= record.observed_at <= source.synthetic_end_at
    )


def create_event(
    session: Session,
    identity: SensorIdentity,
    source: SourceSession,
    parsed: ParsedRow,
    now: datetime,
) -> tuple[NetworkEvent, list[EventIdentityCandidate | EvaluationJob]]:
    assert parsed.record is not None
    record = parsed.record
    normalized = normalize_connection(
        record,
        SourceContext(
            tenant_id=source.tenant_id,
            sensor_id=source.sensor_id,
            source_session_id=source.id,
            capture_segment_id=source.capture_segment_id,
            source_type="fixture",
            fixture_id=source.fixture_id,
        ),
        parsed.key,
        event_id=uuid4(),
        received_at=now,
    )
    resolution = resolve_static_identity(
        session,
        identity.scope,
        source.capture_segment_id,
        record.origin_ip,
        record.observed_at,
    )
    candidate_parents = dict(resolution.candidate_parents)
    baseline_id = revision_id = None
    reason = "identity_unresolved"
    if resolution.device_id is not None:
        baseline = effective_baseline(
            session,
            identity.scope,
            resolution.device_id,
            source.capture_segment_id,
            record.observed_at,
        )
        baseline_id = baseline.baseline_id
        revision_id = baseline.selected.id if baseline.selected else None
        reason = baseline.reason
    values = normalized.model_dump(
        exclude={
            "source_id",
            "device_id",
            "mapping_revision_id",
            "baseline_revision_id",
            "identity_method",
            "identity_confidence",
        }
    )
    item = NetworkEvent(
        **values,
        sensor_id=source.sensor_id,
        accepted_credential_id=identity.credential.id,
        record_hash=parsed.digest,
        clock_basis="registered_fixture",
        snapshot_at=now,
        origin_ip_bytes=record.orig_ip_bytes,
        response_ip_bytes=record.resp_ip_bytes,
        history=record.history,
        local_orig=record.local_orig,
        local_resp=record.local_resp,
        ip_proto=record.ip_proto,
        identity_status=resolution.status,
        device_id=resolution.device_id,
        mapping_revision_id=resolution.mapping_revision_id,
        mapping_id=(
            candidate_parents[resolution.mapping_revision_id]
            if resolution.mapping_revision_id is not None
            else None
        ),
        identity_method=resolution.identity_method,
        identity_confidence=resolution.identity_confidence,
        candidate_count_lower_bound=resolution.candidate_count_lower_bound,
        candidates_truncated=resolution.candidates_truncated,
        baseline_id=baseline_id,
        baseline_revision_id=revision_id,
        baseline_reason=reason,
    )
    dependents: list[EventIdentityCandidate | EvaluationJob] = [
        EventIdentityCandidate(
            tenant_id=source.tenant_id,
            event_id=item.id,
            capture_segment_id=source.capture_segment_id,
            mapping_revision_id=candidate,
            mapping_id=parent,
        )
        for candidate, parent in candidate_parents.items()
    ]
    dependents.append(
        EvaluationJob(
            tenant_id=source.tenant_id,
            event_id=item.id,
            source_session_id=source.id,
            state="pending",
            kind="event_ingested",
            created_at=now,
            available_at=now,
        )
    )
    return item, dependents


def accept_batch(
    session: Session,
    identity: SensorIdentity,
    payload: IngestRequest,
    now: datetime,
    request_id: UUID,
) -> BatchReceipt:
    # Sensor auth retains tenant/credential/sensor locks through the final commit.
    source = owned_source(session, identity, payload.source_session_id)
    rows = tuple(parse_row(row) for row in payload.records)
    digest = hashlib.sha256(
        json.dumps(
            [1, [[row.key, row.digest, row.error] for row in rows]],
            separators=(",", ":"),
        ).encode()
    ).hexdigest()
    previous = session.scalar(
        select(IngestBatch).where(
            IngestBatch.tenant_id == identity.scope.tenant_id,
            IngestBatch.sensor_id == identity.sensor.id,
            IngestBatch.source_session_id == source.id,
            IngestBatch.batch_key == payload.batch_id,
        )
    )
    if previous is not None:
        if not hmac.compare_digest(previous.request_hash, digest):
            raise ApiError(
                409, "batch_identity_conflict", "Batch identity conflicts with prior data"
            )
        return receipt(session, previous)
    if now < source.created_at or now < identity.credential.created_at:
        raise ApiError(503, "clock_not_ready", "Server clock is not ready")
    expected: dict[str, str] | None = None
    batch = IngestBatch(
        tenant_id=source.tenant_id,
        sensor_id=source.sensor_id,
        source_session_id=source.id,
        batch_key=payload.batch_id,
        request_hash=digest,
        input_count=len(rows),
        received_at=now,
    )
    session.add(batch)
    session.flush()
    completed = (
        session.scalar(
            select(SourceCompletion.id).where(
                SourceCompletion.tenant_id == source.tenant_id,
                SourceCompletion.source_session_id == source.id,
            )
        )
        is not None
    )
    keys = {candidate.key for candidate in rows if candidate.record is not None}
    stored = (
        {
            key: (event_id, record_hash)
            for key, event_id, record_hash in session.execute(
                select(
                    NetworkEvent.stable_record_key, NetworkEvent.id, NetworkEvent.record_hash
                ).where(
                    NetworkEvent.tenant_id == source.tenant_id,
                    NetworkEvent.sensor_id == source.sensor_id,
                    NetworkEvent.source_session_id == source.id,
                    NetworkEvent.stable_record_key.in_(sorted(keys)),
                )
            )
        }
        if keys
        else {}
    )
    events: list[NetworkEvent] = []
    dependent_rows: list[EventIdentityCandidate | EvaluationJob | IngestResult] = []
    for index, row in enumerate(rows):
        outcome, code, event_id = "rejected", row.error, None
        if row.record is not None:
            existing = stored.get(row.key)
            if existing is not None:
                identifier, record_hash = existing
                if hmac.compare_digest(record_hash, row.digest):
                    outcome, code, event_id = "duplicate", "ok", identifier
                else:
                    code = "record_conflict"
            elif completed:
                code = "source_completed"
            else:
                if source.provenance == "qnx_lab_tap":
                    reviewed = tap_row_accepted(source, row)
                else:
                    if expected is None:
                        expected = reviewed_hashes(source, keys)
                    reviewed = expected.get(row.key) == row.digest
                if not reviewed:
                    code = "unreviewed_record"
                else:
                    item, event_dependents = create_event(session, identity, source, row, now)
                    events.append(item)
                    dependent_rows.extend(event_dependents)
                    stored[row.key] = (item.id, item.record_hash)
                    outcome, code, event_id = "accepted", "ok", item.id
        dependent_rows.append(
            IngestResult(
                tenant_id=source.tenant_id,
                batch_id=batch.id,
                source_session_id=source.id,
                index=index,
                outcome=outcome,
                code=code,
                event_id=event_id,
            )
        )
    if events:
        # The events must exist before their foreign-key dependents are flushed.
        session.add_all(events)
        session.flush()
        clock: SourceWindowClock | None = None
        for item in events:
            clock = admit(session, item, clock)
    session.add_all(dependent_rows)
    append_audit(
        session,
        identity.scope,
        actor=AuditActor(actor_type="system"),
        action="ingest.recorded",
        resource_type="ingest_batch",
        resource_id=batch.id,
        request_id=request_id,
        metadata=AuditMetadata(reason_code="synthetic_test"),
    )
    session.flush()
    return receipt(session, batch)
