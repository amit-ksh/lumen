"""Verify retired cases without projecting erased human content into recovery records."""

import json
from collections.abc import Mapping
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from ipaddress import IPv4Address, IPv6Address
from typing import cast
from uuid import UUID

from pydantic import ValidationError
from sqlalchemy import and_, case, func, or_, select
from sqlalchemy.orm import Session

from mediguard_api.audit.models import AuditEvent
from mediguard_api.audit.service import INVESTIGATION_ERASURE_ACTION, INVESTIGATION_ERASURE_RESOURCE
from mediguard_api.detection.gap_models import SensorGapAlert, SensorGapEpisode, SensorGapIncident
from mediguard_api.detection.models import (
    AlertMatch,
    IncidentAlert,
    NetworkAlert,
    NetworkIncident,
    RuleEvaluation,
)
from mediguard_api.detection.temporal_models import FailureWindowAnchor, FailureWindowSnapshot
from mediguard_api.errors import ApiError
from mediguard_api.investigations.erasure import (
    RETIRED_ACTOR,
    RETIRED_INTENT,
    RETIRED_REASON,
    RETIRED_TITLE,
    RetirementReceipt,
    binding_digest,
    matching_audit,
    retained_state,
)
from mediguard_api.investigations.models import (
    InvestigationHandle,
    InvestigationHistory,
    InvestigationHoldRevision,
    InvestigationNote,
    InvestigationReceipt,
    InvestigationRetirement,
    ManualIncident,
    ManualIncidentAlert,
)
from mediguard_api.investigations.registry import state
from mediguard_api.investigations.schemas import EvidenceFact
from mediguard_api.investigations.service import (
    failure_snapshot_items,
    network_match_rows,
    positive_match,
    positive_reason,
    positive_volume,
    rule,
)
from mediguard_api.investigations.workflow import HumanIncident
from mediguard_api.investigations.workflow_schemas import Disposition
from mediguard_api.retention.models import RetentionPolicyRevision
from mediguard_api.retention.recovery_record import AUDIT_ENTRY_LIMIT, RecoveryBlocked
from mediguard_api.sensors.models import SensorHeartbeat
from mediguard_api.signals.models import SignalIncident

CONTENT = "investigation_retirement_content_mismatch"
HISTORY = "investigation_retirement_history_mismatch"
DETECTOR = "investigation_retirement_detector_mismatch"
AUDIT = "investigation_retirement_audit_mismatch"
MISSING = "missing_investigation_retirement_receipt"


def _scalar(value: object) -> str:
    if isinstance(value, (UUID, IPv4Address, IPv6Address)):
        return str(value)
    if isinstance(value, datetime):
        return value.astimezone(UTC).isoformat(timespec="microseconds")
    raise TypeError("Invalid investigation recovery binding")


def _digest(value: object) -> str:
    return sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":"), default=_scalar).encode("ascii")
    ).hexdigest()


def _state(value: object) -> Disposition:
    if not isinstance(value, dict) or type(value.get("version")) is not int:
        raise RecoveryBlocked(HISTORY)
    try:
        state = Disposition.model_validate(value)
    except ValidationError:
        raise RecoveryBlocked(HISTORY) from None
    if state.resolved_at is None:
        return state
    return state.model_copy(update={"resolved_at": state.resolved_at.astimezone(UTC)})


def _history(
    session: Session,
    marker: InvestigationRetirement,
    approval: AuditEvent,
    current: Disposition,
) -> str:
    tenant, kind, identifier = marker.tenant_id, marker.kind, marker.incident_id
    handle, history, receipt = InvestigationHandle, InvestigationHistory, InvestigationReceipt
    note = InvestigationNote
    if session.scalar(
        select(
            select(note.id)
            .where(note.tenant_id == tenant, note.kind == kind, note.incident_id == identifier)
            .exists()
        )
    ):
        raise RecoveryBlocked(CONTENT)
    anchor_view = retained_state(handle.initial_state)
    anchor_row = session.execute(
        select(
            anchor_view,
            handle.initial_state.is_not_distinct_from(anchor_view),
            handle.registered_at,
        ).where(handle.tenant_id == tenant, handle.kind == kind, handle.id == identifier)
    ).one_or_none()
    if anchor_row is None:
        raise RecoveryBlocked(HISTORY)
    raw_anchor, anchor_minimized, registered = anchor_row
    if not anchor_minimized:
        raise RecoveryBlocked(CONTENT)
    anchor = _state(raw_anchor)
    before = case(
        (history.before_state.is_(None), None), else_=retained_state(history.before_state)
    )
    after = retained_state(history.after_state)
    rows = session.execute(
        select(
            history.id,
            history.version,
            history.action,
            history.operation_id,
            history.actor_id,
            history.audit_id,
            history.created_at,
            before,
            after,
            and_(
                history.actor_name == RETIRED_ACTOR,
                history.rationale == RETIRED_REASON,
                history.before_state.is_not_distinct_from(before),
                history.after_state.is_not_distinct_from(after),
                receipt.intent_digest == RETIRED_INTENT,
            ),
            receipt.recorded_at,
            AuditEvent.sequence,
        )
        .join(
            receipt,
            and_(
                receipt.tenant_id == history.tenant_id,
                receipt.actor_id == history.actor_id,
                receipt.operation_id == history.operation_id,
                receipt.kind == history.kind,
                receipt.incident_id == history.incident_id,
                receipt.action == history.action,
                receipt.resulting_version == history.version,
            ),
        )
        .join(
            AuditEvent,
            and_(
                AuditEvent.tenant_id == history.tenant_id,
                AuditEvent.id == history.audit_id,
                AuditEvent.user_actor_id == history.actor_id,
                AuditEvent.resource_type == history.audit_resource_type,
                AuditEvent.resource_id == history.incident_id,
                AuditEvent.action == history.audit_action,
                AuditEvent.actor_type == "user",
                AuditEvent.details["outcome"].as_string() == "success",
            ),
        )
        .where(history.tenant_id == tenant, history.kind == kind, history.incident_id == identifier)
        .order_by(history.version)
        .limit(AUDIT_ENTRY_LIMIT + 1)
    ).all()
    expected_version = anchor.version if kind == "manual" else anchor.version + 1
    receipt_count = session.scalar(
        select(func.count())
        .select_from(receipt)
        .where(receipt.tenant_id == tenant, receipt.kind == kind, receipt.incident_id == identifier)
    )
    if (
        len(rows) > AUDIT_ENTRY_LIMIT
        or len(rows) != receipt_count
        or len(rows) != marker.investigation_version - expected_version + 1
        or (kind == "manual" and anchor.version != 1)
    ):
        raise RecoveryBlocked(HISTORY)

    previous = None if kind == "manual" else anchor
    previous_clock = registered.astimezone(UTC)
    previous_sequence = 0
    latest_closure = False
    clock_basis = marker.age_basis_at.astimezone(UTC)
    facts: list[object] = [registered, anchor.model_dump()]
    for row in rows:
        (
            row_id,
            version,
            action,
            operation,
            actor,
            event,
            created,
            raw_before,
            raw_after,
            minimized,
            recorded,
            sequence,
        ) = row
        if not minimized:
            raise RecoveryBlocked(CONTENT)
        before_state = _state(raw_before) if raw_before is not None else None
        after_state = _state(raw_after)
        event_clock = created.astimezone(UTC)
        if (
            version != expected_version
            or after_state.version != version
            or before_state != previous
            or (previous is None and (action != "created" or after_state != anchor))
            or (previous is not None and action == "created")
            or event_clock != recorded.astimezone(UTC)
            or not previous_clock <= event_clock <= clock_basis
            or not previous_sequence < sequence < approval.sequence
        ):
            raise RecoveryBlocked(HISTORY)
        if action in {"status_changed", "reopened"}:
            latest_closure = (
                action == "status_changed"
                and before_state is not None
                and before_state.status in {"open", "under_review"}
                and after_state.status == "resolved"
                and after_state.resolved_at is not None
                and after_state.resolved_at <= event_clock
            )
        facts.append(
            (
                row_id,
                version,
                action,
                operation,
                actor,
                event,
                created,
                after_state.model_dump(),
                sequence,
            )
        )
        previous, previous_clock, previous_sequence = after_state, event_clock, sequence
        expected_version += 1
    if not latest_closure or previous != current:
        raise RecoveryBlocked(HISTORY)
    return _digest(facts)


def _window_fact(event: EvidenceFact) -> tuple[object, ...]:
    return (
        event.id,
        event.source_session_id,
        event.sensor_id,
        event.capture_segment_id,
        event.source_type,
        event.clock_basis,
        event.fixture_id,
        event.time_quality,
        event.observed_at,
        event.received_at,
        event.snapshot_at,
        event.origin_ip,
        event.responder_ip,
        event.responder_port,
        event.transport,
        event.connection_state,
        event.identity_status,
        event.identity_method,
        event.identity_confidence,
        event.device_id,
        event.mapping_id,
        event.mapping_revision_id,
        event.baseline_id,
        event.baseline_revision_id,
        event.baseline_reason,
    )


def _failure_history(session: Session, alert: NetworkAlert, evaluation: RuleEvaluation) -> str:
    tenant = alert.tenant_id
    anchor = session.scalar(
        select(FailureWindowAnchor).where(
            FailureWindowAnchor.tenant_id == tenant,
            FailureWindowAnchor.event_id == evaluation.event_id,
            FailureWindowAnchor.evaluation_id == evaluation.id,
            FailureWindowAnchor.device_id == alert.device_id,
        )
    )
    if anchor is None or anchor.qualifying_count < 5:
        raise RecoveryBlocked(DETECTOR)
    digest = sha256()
    previous = 4
    rows = session.scalars(
        select(FailureWindowSnapshot)
        .where(
            FailureWindowSnapshot.tenant_id == tenant,
            FailureWindowSnapshot.evaluation_id == evaluation.id,
        )
        .order_by(FailureWindowSnapshot.qualifying_count)
        .limit(AUDIT_ENTRY_LIMIT + 1)
        .execution_options(yield_per=100)
    )
    try:
        for page in rows.partitions(100):
            for snapshot in failure_snapshot_items(session, tenant, alert, page):
                if not previous < snapshot.qualifying_count <= anchor.qualifying_count:
                    raise RecoveryBlocked(DETECTOR)
                binding = (
                    snapshot.id,
                    snapshot.evaluation_id,
                    snapshot.source_session_id,
                    snapshot.device_id,
                    snapshot.qualifying_count,
                    snapshot.recorded_at,
                    _window_fact(snapshot.anchor),
                    tuple(_window_fact(witness) for witness in snapshot.witnesses),
                )
                digest.update(_digest(binding).encode("ascii"))
                previous = snapshot.qualifying_count
    finally:
        rows.close()
    if previous != anchor.qualifying_count:
        raise RecoveryBlocked(DETECTOR)
    return _digest(
        (
            anchor.event_id,
            anchor.evaluation_id,
            anchor.source_session_id,
            anchor.device_id,
            anchor.qualifying_count,
            anchor.evaluated_at,
            anchor.finalized_at,
            digest.hexdigest(),
        )
    )


def _network(session: Session, item: NetworkIncident, *, bind_failure_history: bool) -> str:
    alert = NetworkAlert
    match_count = (
        select(func.count())
        .select_from(AlertMatch)
        .where(AlertMatch.tenant_id == alert.tenant_id, AlertMatch.alert_id == alert.id)
        .correlate(alert)
        .scalar_subquery()
    )
    links = session.scalars(
        select(IncidentAlert.alert_id)
        .where(
            IncidentAlert.tenant_id == item.tenant_id,
            IncidentAlert.incident_id == item.id,
            IncidentAlert.device_id == item.device_id,
        )
        .order_by(IncidentAlert.alert_id)
        .limit(AUDIT_ENTRY_LIMIT + 1)
    ).all()
    if not 0 < len(links) <= AUDIT_ENTRY_LIMIT or len(links) != item.alert_count:
        raise RecoveryBlocked(DETECTOR)
    # Match the closed membership by exact identity; a later group may share the bucket.
    generation = (
        alert.evidence_expiry_id.is_(None)
        if item.evidence_expiry_id is None
        else and_(
            alert.id.in_(links),
            alert.expired_incident_id == item.id,
            alert.evidence_expiry_id == item.evidence_expiry_id,
        )
    )
    alerts = session.execute(
        select(
            alert.id,
            alert.rule_id,
            alert.rule_version,
            alert.spec_sha256,
            alert.match_count,
            match_count,
        )
        .where(
            alert.tenant_id == item.tenant_id,
            alert.device_id == item.device_id,
            alert.responder_ip == item.responder_ip,
            alert.responder_port == item.responder_port,
            alert.transport == item.transport,
            alert.bucket_at == item.bucket_at,
            generation,
        )
        .order_by(alert.id)
        .limit(AUDIT_ENTRY_LIMIT + 1)
    ).all()
    if [alert[0] for alert in alerts] != list(links) or any(
        alert[4] != alert[5] or alert[4] < 1 for alert in alerts
    ):
        raise RecoveryBlocked(DETECTOR)
    # A match row alone cannot prove that the original evidence is still readable.
    remaining = {row[0]: row[4] for row in alerts}
    volume_digest = sha256()
    failure_digest = sha256()
    volume_count = failure_count = 0
    matches = (
        network_match_rows(item.tenant_id, retained_positive_expiry=item.evidence_expiry_id)
        .add_columns(NetworkAlert)
        .where(NetworkAlert.id.in_(remaining.keys()))
        .order_by(RuleEvaluation.id)
    )
    try:
        for evaluation, event, matched_alert in session.execute(
            matches.execution_options(yield_per=100)
        ):
            rule(
                session,
                matched_alert.rule_id,
                matched_alert.rule_version,
                matched_alert.spec_sha256,
            )
            positive_reason(evaluation)
            positive_match(session, item.tenant_id, event, matched_alert)
            if matched_alert.rule_id == "NET-003":
                failure_digest.update(
                    _failure_history(session, matched_alert, evaluation).encode("ascii")
                )
                failure_count += 1
            if matched_alert.rule_id == "NET-004":
                volume_digest.update(
                    _digest(
                        (
                            evaluation.id,
                            event.id,
                            event.baseline_id,
                            event.baseline_revision_id,
                            positive_volume(session, item.tenant_id, event).model_dump(),
                        )
                    ).encode("ascii")
                )
                volume_count += 1
            remaining[matched_alert.id] -= 1
    except (ApiError, ValidationError) as error:
        raise RecoveryBlocked(DETECTOR) from error
    if any(remaining.values()):
        raise RecoveryBlocked(DETECTOR)
    return _digest(
        [
            item.device_id,
            str(item.responder_ip),
            item.responder_port,
            item.transport,
            item.bucket_at,
            [tuple(alert) for alert in alerts],
            *([(volume_count, volume_digest.hexdigest())] if volume_count else []),
            *(
                [("net003-v1", failure_count, failure_digest.hexdigest())]
                if bind_failure_history and failure_count
                else []
            ),
        ]
    )


def _sensor(session: Session, item: SensorGapIncident) -> str:
    episode = session.scalar(
        select(SensorGapEpisode)
        .join(
            SensorGapAlert,
            and_(
                SensorGapAlert.tenant_id == SensorGapEpisode.tenant_id,
                SensorGapAlert.episode_id == SensorGapEpisode.id,
            ),
        )
        .where(
            SensorGapEpisode.tenant_id == item.tenant_id,
            SensorGapEpisode.id == item.episode_id,
            SensorGapAlert.id == item.alert_id,
        )
    )
    if episode is None:
        raise RecoveryBlocked(DETECTOR)
    for identifier, sequence, at in (
        (episode.basis_heartbeat_id, episode.basis_sequence, episode.basis_at),
        (episode.recovery_heartbeat_id, episode.recovery_sequence, episode.recovery_at),
    ):
        if (
            identifier is not None
            and session.scalar(
                select(SensorHeartbeat.id).where(
                    SensorHeartbeat.tenant_id == item.tenant_id,
                    SensorHeartbeat.id == identifier,
                    SensorHeartbeat.sensor_id == episode.sensor_id,
                    SensorHeartbeat.sequence == sequence,
                    SensorHeartbeat.received_at == at,
                )
            )
            is None
        ):
            raise RecoveryBlocked(DETECTOR)
    return _digest(
        (
            item.alert_id,
            episode.id,
            episode.sensor_id,
            episode.capture_segment_id,
            episode.rule_id,
            episode.rule_version,
            episode.spec_sha256,
            episode.basis_heartbeat_id,
            episode.basis_sequence,
            episode.basis_at,
            episode.started_at,
            episode.detected_at,
            episode.recovery_heartbeat_id,
            episode.recovery_sequence,
            episode.recovery_at,
        )
    )


def _case(
    session: Session,
    marker: InvestigationRetirement,
    approval: AuditEvent,
    *,
    bind_failure_history: bool,
    verified_detector: str | None,
) -> tuple[str, str | None]:
    models: dict[str, type[HumanIncident]] = {
        "manual": ManualIncident,
        "network": NetworkIncident,
        "sensor": SensorGapIncident,
        "signal": SignalIncident,
    }
    model = models[marker.kind]
    tenant, identifier = marker.tenant_id, marker.incident_id
    item = cast(
        HumanIncident | None,
        session.scalar(select(model).where(model.tenant_id == tenant, model.id == identifier)),
    )
    if item is None or item.status != "resolved" or item.version != marker.investigation_version:
        raise RecoveryBlocked(HISTORY)
    if item.resolution_reason != RETIRED_REASON or item.assigned_user_id is not None:
        raise RecoveryBlocked(CONTENT)
    held = session.scalar(
        select(InvestigationHoldRevision)
        .where(
            InvestigationHoldRevision.tenant_id == tenant,
            InvestigationHoldRevision.kind == marker.kind,
            InvestigationHoldRevision.incident_id == identifier,
        )
        .order_by(InvestigationHoldRevision.version.desc())
        .limit(1)
    )
    policy = session.get(RetentionPolicyRevision, (tenant, marker.policy_version))
    if (
        policy is None
        or policy.closed_investigation_days != marker.retention_days
        or policy.approved_at.astimezone(UTC) > marker.retired_at.astimezone(UTC)
        or marker.age_basis_at.astimezone(UTC)
        > marker.retired_at.astimezone(UTC) - timedelta(days=marker.retention_days)
        or marker.hold_version != (held.version if held is not None else 0)
        or (
            held is not None
            and (held.held or held.changed_at.astimezone(UTC) > marker.age_basis_at.astimezone(UTC))
        )
    ):
        raise RecoveryBlocked("investigation_retirement_eligibility_mismatch")
    history = _history(session, marker, approval, _state(state(item)))
    if isinstance(item, NetworkIncident):
        if verified_detector is not None:
            if item.evidence_expiry_id is None:
                raise RecoveryBlocked(DETECTOR)
            return history, verified_detector
        return history, _network(session, item, bind_failure_history=bind_failure_history)
    if verified_detector is not None:
        raise RecoveryBlocked(DETECTOR)
    if isinstance(item, SensorGapIncident):
        return history, _sensor(session, item)
    if isinstance(item, SignalIncident):
        return history, None
    if (
        item.title != RETIRED_TITLE
        or item.summary != RETIRED_REASON
        or item.alert_count != 0
        or item.severity_max is not None
        or session.scalar(
            select(
                select(ManualIncidentAlert.alert_id)
                .where(
                    ManualIncidentAlert.tenant_id == tenant,
                    ManualIncidentAlert.case_id == identifier,
                )
                .exists()
            )
        )
    ):
        raise RecoveryBlocked(CONTENT)
    return history, None


def retirement_evidence(
    session: Session,
    tenant: UUID,
    *,
    bind_failure_history: bool = True,
    verified_detectors: Mapping[UUID, str] | None = None,
) -> dict[UUID, tuple[object, ...]]:
    approvals = session.scalars(
        select(AuditEvent)
        .where(
            AuditEvent.tenant_id == tenant,
            or_(
                AuditEvent.action == INVESTIGATION_ERASURE_ACTION,
                AuditEvent.resource_type == INVESTIGATION_ERASURE_RESOURCE,
            ),
        )
        .limit(AUDIT_ENTRY_LIMIT + 1)
    ).all()
    markers = session.scalars(
        select(InvestigationRetirement)
        .where(InvestigationRetirement.tenant_id == tenant)
        .limit(AUDIT_ENTRY_LIMIT + 1)
    ).all()
    events = {approval.resource_id: approval for approval in approvals}
    if (
        len(events) != len(approvals)
        or len(approvals) > AUDIT_ENTRY_LIMIT
        or len(markers) > AUDIT_ENTRY_LIMIT
    ):
        raise RecoveryBlocked(AUDIT)
    sealed = dict(verified_detectors or {})
    result: dict[UUID, tuple[object, ...]] = {}
    for marker in markers:
        audit = events.pop(marker.operation_id, None)
        result[marker.operation_id] = retirement_binding(
            session,
            marker,
            audit,
            bind_failure_history=bind_failure_history,
            verified_detector=sealed.pop(marker.incident_id, None)
            if marker.kind == "network"
            else None,
        )
    if sealed:
        raise RecoveryBlocked(DETECTOR)
    if events:
        raise RecoveryBlocked(MISSING)
    return result


def retirement_binding(
    session: Session,
    marker: InvestigationRetirement,
    audit: AuditEvent | None,
    *,
    bind_failure_history: bool = True,
    verified_detector: str | None = None,
) -> tuple[object, ...]:
    try:
        RetirementReceipt.model_validate(marker)
        if audit is None or not matching_audit(marker, audit):
            raise RecoveryBlocked(AUDIT)
    except ValidationError:
        raise RecoveryBlocked(AUDIT) from None
    history, detector = _case(
        session,
        marker,
        audit,
        bind_failure_history=bind_failure_history,
        verified_detector=verified_detector,
    )
    return (
        marker.operation_id,
        binding_digest(marker),
        audit.id,
        audit.sequence,
        history,
        detector,
    )
