import hashlib
import hmac
import json
from collections.abc import Iterable
from datetime import datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from mediguard_api.audit.service import AuditActor, AuditMetadata, append_audit
from mediguard_api.errors import ApiError
from mediguard_api.ingestion.models import EvaluationJob, NetworkEvent
from mediguard_api.sensors.service import SensorIdentity
from mediguard_api.sources.models import SourceCompletion, SourceSession
from mediguard_api.sources.schemas import CompletionView, SourceComplete
from mediguard_api.sources.service import owned_source


def facts_digest(source: SourceSession, rows: Iterable[tuple[str, str]]) -> str:
    # ASCII key ordering keeps the original receipt independent of database collation.
    facts = [1, source.manifest_sha256, source.content_sha256, sorted(rows)]
    return hashlib.sha256(json.dumps(facts, separators=(",", ":")).encode("ascii")).hexdigest()


def find_completion(session: Session, source: SourceSession) -> SourceCompletion | None:
    return session.scalar(
        select(SourceCompletion).where(
            SourceCompletion.tenant_id == source.tenant_id,
            SourceCompletion.sensor_id == source.sensor_id,
            SourceCompletion.source_session_id == source.id,
        )
    )


def completion_detail(
    session: Session, identity: SensorIdentity, source_id: UUID
) -> CompletionView:
    source = owned_source(session, identity, source_id)
    completed = find_completion(session, source)
    if completed is None:
        raise ApiError(404, "not_found", "Resource not found")
    return CompletionView.model_validate(completed)


def complete_source(
    session: Session,
    identity: SensorIdentity,
    source_id: UUID,
    payload: SourceComplete,
    now: datetime,
    request_id: UUID,
) -> CompletionView:
    # The sensor authenticator retains owner/credential/tenant locks until commit.
    source = owned_source(session, identity, source_id)
    previous = find_completion(session, source)
    if previous is not None:
        if not hmac.compare_digest(str(previous.completion_key), str(payload.completion_key)):
            raise ApiError(
                409, "completion_identity_conflict", "Completion identity conflicts with prior data"
            )
        return CompletionView.model_validate(previous)
    rows = list(
        session.execute(
            select(
                NetworkEvent.stable_record_key,
                NetworkEvent.record_hash,
                NetworkEvent.observed_at,
                NetworkEvent.received_at,
            )
            .where(
                NetworkEvent.tenant_id == source.tenant_id,
                NetworkEvent.sensor_id == source.sensor_id,
                NetworkEvent.source_session_id == source.id,
            )
            .limit(source.record_count + 1)
        )
    )
    if len(rows) != source.record_count:
        raise ApiError(409, "source_incomplete", "Reviewed source is incomplete")
    if (
        min(row.observed_at for row in rows) != source.synthetic_start_at
        or max(row.observed_at for row in rows) != source.synthetic_end_at
    ):
        raise ApiError(503, "source_evidence_unavailable", "Source evidence is unavailable")
    if now < max(
        source.created_at, identity.credential.created_at, *(row.received_at for row in rows)
    ):
        raise ApiError(503, "clock_not_ready", "Server clock is not ready")
    digest = facts_digest(source, ((row.stable_record_key, row.record_hash) for row in rows))
    completed = SourceCompletion(
        tenant_id=source.tenant_id,
        sensor_id=source.sensor_id,
        source_session_id=source.id,
        completed_credential_id=identity.credential.id,
        completion_key=payload.completion_key,
        schema_version=1,
        digest_version=1,
        accepted_count=len(rows),
        facts_sha256=digest,
        clock_basis="zeek_ts" if source.source_type == "zeek" else "registered_fixture",
        synthetic_start_at=source.synthetic_start_at,
        watermark_at=source.synthetic_end_at,
        completed_at=now,
    )
    session.add(completed)
    session.flush()
    session.add(
        EvaluationJob(
            tenant_id=source.tenant_id,
            source_session_id=source.id,
            completion_id=completed.id,
            event_id=None,
            kind="source_completed",
            state="pending",
            created_at=now,
            available_at=now,
        )
    )
    append_audit(
        session,
        identity.scope,
        actor=AuditActor(actor_type="system"),
        action="source.completed",
        resource_type="source_completion",
        resource_id=completed.id,
        request_id=request_id,
        metadata=AuditMetadata(reason_code="synthetic_test"),
    )
    session.flush()
    return CompletionView.model_validate(completed)
