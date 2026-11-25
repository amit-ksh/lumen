"""Passive identity ingest, ID-001/ID-002 evaluation, reads, settings and bindings (ADR-0048).

Boundaries kept here: off by default (workspace switch AND per-sensor opt-in), synthetic
locally administered MACs only, allowlisted fields only, tenant/sensor/segment from the
authenticated credential, idempotent by stable key and fingerprint, no payload, no active
probing, and alerts that are investigative signals about identity change, not compromise.
"""

import hmac
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from mediguard_contracts.identity import (
    IDENTITY_FINGERPRINT_VERSION,
    PassiveIdentityObservation,
    identity_fingerprint,
    identity_record_digest,
    parse_identity_observation,
)
from mediguard_contracts.network import MetadataDecodeError
from sqlalchemy import and_, or_, select, text
from sqlalchemy.orm import Session, undefer

from mediguard_api import pagination
from mediguard_api.audit.service import AuditActor, AuditMetadata, append_audit
from mediguard_api.auth.dependencies import AuthContext
from mediguard_api.auth.session_service import lock_tenant
from mediguard_api.detection.rules import (
    ID_001_SPEC,
    ID_002_SPEC,
    ID_WINDOW_SECONDS,
    RULE_FAMILY,
    evaluate_id001,
    evaluate_id002,
    spec_digest,
)
from mediguard_api.detection.rules import (
    Decision as RuleDecision,
)
from mediguard_api.errors import ApiError
from mediguard_api.identity.models import (
    DeviceHardwareBinding,
    DeviceHardwareBindingRevision,
    IdentityObservation,
    IdentityRuleEvaluation,
)
from mediguard_api.identity.schemas import (
    BindingCreate,
    BindingPage,
    BindingPublish,
    BindingRevisionPage,
    BindingRevisionView,
    BindingView,
    EvaluationSummary,
    IdentityBatchReceipt,
    IdentityIngestRequest,
    IdentityObservationDetail,
    IdentityObservationPage,
    IdentityObservationQuery,
    IdentityObservationSummary,
    IdentityRowOutcome,
    IdentitySensorPatch,
    IdentitySettings,
    IdentitySettingsPatch,
    ResolutionView,
    SensorIdentitySetting,
)
from mediguard_api.inventory.models import CaptureSegment, DeviceMapping
from mediguard_api.inventory.resolver import (
    bound_revision,
    resolve_identity,
    resolve_static_identity,
)
from mediguard_api.inventory.service import (
    current_version,
    find_device,
    find_segment,
    record_change,
    writable_segment,
)
from mediguard_api.sensors.models import CaptureMode, Sensor
from mediguard_api.sensors.service import SensorIdentity, find_sensor
from mediguard_api.signals.service import (
    Decision,
    IdentityEvaluationRef,
    Subject,
    record_match,
)
from mediguard_api.tenancy.models import Tenant
from mediguard_api.tenancy.repository import TenantScope
from mediguard_api.workspace.models import WorkspaceSettings

ID_001_SHA256 = spec_digest(ID_001_SPEC)
ID_002_SHA256 = spec_digest(ID_002_SPEC)
PAGE_STATEMENT_TIMEOUT = "SET LOCAL statement_timeout = '3s'"
WITNESS_LIMIT = 10
ID_001_TITLE = "Bound hardware address observed at a new address"
ID_001_INCIDENT = "Bound hardware address observed at a new address"
ID_001_DESCRIPTION = (
    "A synthetic DHCP or ARP observation placed an approved hardware address at a different "
    "network address than its previous sighting. This is an identity change signal for human "
    "investigation, not proof of compromise."
)
ID_002_TITLE = "Network address claimed by more than one hardware address"
ID_002_INCIDENT = "Network address claimed by more than one hardware address"
ID_002_DESCRIPTION = (
    "Two or more distinct synthetic hardware addresses claimed the same network address on one "
    "capture segment within 60 seconds. This is an identity conflict signal for human "
    "investigation, not proof of compromise."
)


def workspace_row(session: Session, scope: TenantScope) -> WorkspaceSettings | None:
    return session.scalar(
        select(WorkspaceSettings).where(WorkspaceSettings.tenant_id == scope.tenant_id)
    )


def identity_enabled(session: Session, scope: TenantScope) -> bool:
    row = workspace_row(session, scope)
    return bool(row is not None and row.passive_identity_enabled)


def bucket(at: datetime) -> datetime:
    at = at.astimezone(UTC)
    return at.replace(minute=at.minute - at.minute % 5, second=0, microsecond=0)


# ---------------------------------------------------------------- ingest


def _parse(raw: str) -> tuple[PassiveIdentityObservation | None, str | None]:
    try:
        return parse_identity_observation(raw.encode("utf-8")), None
    except UnicodeError:
        return None, "invalid_identity_observation"
    except MetadataDecodeError as exc:
        return None, exc.code


def accept_batch(
    session: Session,
    identity: SensorIdentity,
    payload: IdentityIngestRequest,
    now: datetime,
    request_id: UUID,
) -> IdentityBatchReceipt:
    scope, sensor = identity.scope, identity.sensor
    # Refuse before parsing or storing anything. The sensor transaction rolls back untouched.
    if not identity_enabled(session, scope):
        raise ApiError(409, "identity_enrichment_disabled", "Passive identity is not enabled")
    if sensor.capture_mode == CaptureMode.LIVE:
        raise ApiError(409, "source_mode_unavailable", "Source mode is not enabled")
    if not sensor.passive_identity_opt_in:
        raise ApiError(
            409, "identity_sensor_not_enabled", "Passive identity is not enabled for sensor"
        )
    if now < sensor.created_at or now < identity.credential.created_at:
        raise ApiError(503, "clock_not_ready", "Server clock is not ready")
    segment_slug = session.scalar(
        select(CaptureSegment.slug).where(
            CaptureSegment.tenant_id == scope.tenant_id,
            CaptureSegment.id == sensor.capture_segment_id,
        )
    )
    parsed = [(row.stable_record_key, *_parse(row.zeek_json)) for row in payload.records]
    keys = sorted({key for key, record, _ in parsed if record is not None})
    stored: dict[str, tuple[UUID, str]] = (
        {
            key: (identifier, digest)
            for key, identifier, digest in session.execute(
                select(
                    IdentityObservation.stable_record_key,
                    IdentityObservation.id,
                    IdentityObservation.record_hash,
                ).where(
                    IdentityObservation.tenant_id == scope.tenant_id,
                    IdentityObservation.sensor_id == sensor.id,
                    IdentityObservation.stable_record_key.in_(keys),
                )
            )
        }
        if keys
        else {}
    )
    outcomes: list[IdentityRowOutcome] = []
    created = 0
    for index, (key, record, error) in enumerate(parsed):
        outcome, code, observation_id = "rejected", error or "invalid_identity_observation", None
        if record is not None:
            digest = identity_record_digest(record)
            existing = stored.get(key)
            if record.segment is not None and record.segment != segment_slug:
                # The body's segment is never authoritative; a label that disagrees is refused.
                code = "segment_mismatch"
            elif existing is not None:
                if hmac.compare_digest(existing[1], digest):
                    outcome, code, observation_id = "duplicate", "ok", existing[0]
                else:
                    code = "record_conflict"
            else:
                item = create_observation(session, identity, record, key, digest, now)
                session.flush()
                evaluate(session, scope, item, now)
                stored[key] = (item.id, digest)
                created += 1
                outcome, code, observation_id = "accepted", "ok", item.id
        outcomes.append(
            IdentityRowOutcome.model_validate(
                {"index": index, "outcome": outcome, "code": code, "observation_id": observation_id}
            )
        )
    if created:
        append_audit(
            session,
            scope,
            actor=AuditActor(actor_type="system"),
            action="identity.ingest_recorded",
            resource_type="identity_ingest",
            resource_id=payload.batch_id,
            request_id=request_id,
            metadata=AuditMetadata(reason_code="synthetic_test"),
        )
    session.flush()
    return IdentityBatchReceipt(
        batch_id=payload.batch_id,
        received_at=now,
        input_count=len(outcomes),
        accepted_count=sum(item.outcome == "accepted" for item in outcomes),
        duplicate_count=sum(item.outcome == "duplicate" for item in outcomes),
        rejected_count=sum(item.outcome == "rejected" for item in outcomes),
        results=tuple(outcomes),
    )


def create_observation(
    session: Session,
    identity: SensorIdentity,
    record: PassiveIdentityObservation,
    key: str,
    digest: str,
    now: datetime,
) -> IdentityObservation:
    scope, sensor = identity.scope, identity.sensor
    observed_at = record.observed_at
    bound = bound_revision(session, scope, sensor.capture_segment_id, record.mac, observed_at)
    received = now.astimezone(UTC)
    skewed = abs(received - observed_at) > timedelta(seconds=120)
    dhcp = record.kind == "dhcp_lease"
    item = IdentityObservation(
        id=uuid4(),
        tenant_id=scope.tenant_id,
        sensor_id=sensor.id,
        capture_segment_id=sensor.capture_segment_id,
        accepted_credential_id=identity.credential.id,
        identity_fingerprint_version=IDENTITY_FINGERPRINT_VERSION,
        source_event_id=record.uid,
        stable_record_key=key,
        fingerprint=identity_fingerprint(
            record, tenant_id=scope.tenant_id, sensor_id=sensor.id, stable_record_key=key
        ),
        record_hash=digest,
        observed_at=observed_at,
        received_at=received,
        time_quality="skew_suspected" if skewed else "normal",
        observation_kind=record.kind,
        mac=record.mac,
        ip=record.ip,
        lease_seconds=record.lease_seconds,
        device_id=bound[1] if bound else None,
        binding_id=bound[0].binding_id if bound else None,
        binding_revision_id=bound[0].id if bound else None,
        identity_method=record.kind if bound else "unresolved",
        identity_confidence=("medium" if dhcp else "low") if bound else "unknown",
    )
    session.add(item)
    return item


def evaluate(
    session: Session, scope: TenantScope, item: IdentityObservation, now: datetime
) -> None:
    """Record ID-001 and ID-002 decisions for this observation; matched ones become evidence."""
    tenant = scope.tenant_id
    # ID-001: compare with this MAC's latest earlier sighting on the same segment.
    prior = None
    static_mapping = False
    if item.device_id is not None:
        prior = session.scalar(
            select(IdentityObservation)
            .where(
                IdentityObservation.tenant_id == tenant,
                IdentityObservation.capture_segment_id == item.capture_segment_id,
                IdentityObservation.mac == item.mac,
                IdentityObservation.id != item.id,
                IdentityObservation.observed_at < item.observed_at,
            )
            .order_by(IdentityObservation.observed_at.desc(), IdentityObservation.id.desc())
            .limit(1)
        )
        static_mapping = (
            resolve_static_identity(
                session, scope, item.capture_segment_id, item.ip, item.observed_at
            ).status
            != "unknown"
        )
    first = evaluate_id001(
        bound=item.device_id is not None,
        static_mapping=static_mapping,
        prior_address=str(prior.ip) if prior is not None else None,
        address=str(item.ip),
    )
    witness: dict[str, object] | None = (
        {
            "prior_observation_id": str(prior.id),
            "prior_address": str(prior.ip),
            "prior_observed_at": prior.observed_at.astimezone(UTC).isoformat(),
        }
        if first.outcome == "matched" and prior is not None
        else None
    )
    eval_one = _store(session, scope, item, "ID-001", ID_001_SHA256, first, witness, now)
    # ID-002: other MACs claiming this address within the window, inclusive both ways.
    window = timedelta(seconds=ID_WINDOW_SECONDS)
    others = list(
        session.scalars(
            select(IdentityObservation)
            .where(
                IdentityObservation.tenant_id == tenant,
                IdentityObservation.capture_segment_id == item.capture_segment_id,
                IdentityObservation.ip == item.ip,
                IdentityObservation.mac != item.mac,
                IdentityObservation.observed_at >= item.observed_at - window,
                IdentityObservation.observed_at <= item.observed_at + window,
            )
            .order_by(IdentityObservation.observed_at, IdentityObservation.id)
            .limit(100)
        )
    )
    claims: dict[str, IdentityObservation] = {}
    for other in others:
        claims.setdefault(other.mac, other)
    second = evaluate_id002(other_mac_claims=len(claims))
    snapshot = (
        {
            "window_seconds": ID_WINDOW_SECONDS,
            "claims": [
                {
                    "observation_id": str(claim.id),
                    "observation_kind": claim.observation_kind,
                    "mac": claim.mac,
                    "observed_at": claim.observed_at.astimezone(UTC).isoformat(),
                }
                for claim in (item, *claims.values())
            ][:WITNESS_LIMIT],
        }
        if second.outcome == "matched"
        else None
    )
    eval_two = _store(session, scope, item, "ID-002", ID_002_SHA256, second, snapshot, now)
    session.flush()
    if eval_one.eval_outcome == "matched":
        assert item.device_id is not None
        record_match(
            session,
            scope,
            Decision(
                family=RULE_FAMILY["ID-001"],
                rule_id="ID-001",
                rule_version=1,
                spec_sha256=ID_001_SHA256,
                subject=Subject(kind="device", device_id=item.device_id),
                bucket_at=bucket(item.observed_at),
                severity="low",
                evidence_confidence="high",
                identity_confidence="medium" if item.observation_kind == "dhcp_lease" else "low",
                title=ID_001_TITLE,
                description=ID_001_DESCRIPTION,
                incident_title=ID_001_INCIDENT,
                incident_summary=ID_001_DESCRIPTION,
            ),
            IdentityEvaluationRef(evaluation_id=eval_one.id, device_id=item.device_id),
            item.observed_at,
            now,
        )
    if eval_two.eval_outcome == "matched":
        record_match(
            session,
            scope,
            Decision(
                family=RULE_FAMILY["ID-002"],
                rule_id="ID-002",
                rule_version=1,
                spec_sha256=ID_002_SHA256,
                subject=Subject(
                    kind="segment_address",
                    capture_segment_id=item.capture_segment_id,
                    subject_ip=item.ip,
                ),
                bucket_at=bucket(item.observed_at),
                severity="medium",
                evidence_confidence="medium",
                identity_confidence="unknown",
                title=ID_002_TITLE,
                description=ID_002_DESCRIPTION,
                incident_title=ID_002_INCIDENT,
                incident_summary=ID_002_DESCRIPTION,
            ),
            IdentityEvaluationRef(
                evaluation_id=eval_two.id,
                capture_segment_id=item.capture_segment_id,
                subject_ip=item.ip,
            ),
            item.observed_at,
            now,
        )


def _store(
    session: Session,
    scope: TenantScope,
    item: IdentityObservation,
    rule_id: str,
    digest: str,
    decision: RuleDecision,
    witness: dict[str, object] | None,
    now: datetime,
) -> IdentityRuleEvaluation:
    first_rule = rule_id == "ID-001"
    row = IdentityRuleEvaluation(
        id=uuid4(),
        tenant_id=scope.tenant_id,
        observation_id=item.id,
        capture_segment_id=item.capture_segment_id,
        rule_id=rule_id,
        rule_version=1,
        rule_spec_sha256=digest,
        subject_kind="device" if first_rule else "segment_address",
        device_id=item.device_id if first_rule else None,
        subject_ip=item.ip,
        binding_revision_id=item.binding_revision_id if first_rule else None,
        eval_outcome=decision.outcome,
        eval_reason=decision.reason,
        witness=witness,
        evaluated_at=now,
    )
    session.add(row)
    return row


# ---------------------------------------------------------------- reads


def _timeout(context: AuthContext) -> None:
    context.session.execute(text(PAGE_STATEMENT_TIMEOUT))


def observation_page(
    context: AuthContext, query: IdentityObservationQuery
) -> IdentityObservationPage:
    _timeout(context)
    scope = context.identity.scope
    proofs = context.runtime.proofs
    assert proofs is not None
    binding = pagination.binding(
        proofs,
        scope.tenant_id,
        context.identity.user.id,
        "identity-observations-v1",
        query.canonical_filters(),
    )
    statement = select(IdentityObservation).where(IdentityObservation.tenant_id == scope.tenant_id)
    for name in ("device_id", "sensor_id", "capture_segment_id", "ip", "observation_kind"):
        value = getattr(query, name)
        if value is not None:
            statement = statement.where(getattr(IdentityObservation, name) == value)
    if query.observed_from is not None:
        statement = statement.where(IdentityObservation.observed_at >= query.observed_from)
    if query.observed_until is not None:
        statement = statement.where(IdentityObservation.observed_at < query.observed_until)
    if query.after is not None:
        position = pagination.decode(proofs, binding, query.after)
        statement = statement.where(
            or_(
                IdentityObservation.observed_at < position.at,
                and_(
                    IdentityObservation.observed_at == position.at,
                    IdentityObservation.id < position.id,
                ),
            )
        )
    rows = list(
        context.session.scalars(
            statement.order_by(
                IdentityObservation.observed_at.desc(), IdentityObservation.id.desc()
            ).limit(query.limit + 1)
        )
    )
    cursor = None
    if len(rows) > query.limit:
        last = rows[query.limit - 1]
        cursor = pagination.encode(proofs, binding, last.observed_at, last.id)
    return IdentityObservationPage(
        items=tuple(IdentityObservationSummary.model_validate(row) for row in rows[: query.limit]),
        next_cursor=cursor,
    )


def observation_detail(context: AuthContext, identifier: UUID) -> IdentityObservationDetail:
    _timeout(context)
    tenant = context.identity.scope.tenant_id
    row = context.session.scalar(
        select(IdentityObservation).where(
            IdentityObservation.tenant_id == tenant, IdentityObservation.id == identifier
        )
    )
    if row is None:
        raise ApiError(404, "identity_observation_not_found", "Identity observation not found")
    evaluations = context.session.scalars(
        select(IdentityRuleEvaluation)
        .where(
            IdentityRuleEvaluation.tenant_id == tenant,
            IdentityRuleEvaluation.observation_id == row.id,
        )
        .order_by(IdentityRuleEvaluation.rule_id)
    )
    return IdentityObservationDetail.model_validate(
        {
            **{
                name: getattr(row, name)
                for name in IdentityObservationDetail.model_fields
                if name != "evaluations"
            },
            "evaluations": tuple(EvaluationSummary.model_validate(item) for item in evaluations),
        }
    )


def resolution(
    context: AuthContext,
    capture_segment_id: UUID,
    address: object,
    at: datetime,
) -> ResolutionView:
    _timeout(context)
    scope = context.identity.scope
    find_segment(context.session, scope, capture_segment_id)
    result = resolve_identity(context.session, scope, capture_segment_id, address, at)  # type: ignore[arg-type]
    return ResolutionView(
        status=result.status,
        identity_method=result.identity_method,
        identity_confidence=result.identity_confidence,
        device_id=result.device_id,
        conflicting_mac_count=len(result.conflicting_macs)
        or (result.candidate_count_lower_bound if result.status == "ambiguous" else 0),
    )


# ---------------------------------------------------------------- settings


def read_settings(context: AuthContext) -> IdentitySettings:
    context.session.execute(text("SET LOCAL statement_timeout = '3s'"))
    scope = context.identity.scope
    row = workspace_row(context.session, scope)
    sensors = context.session.scalars(
        select(Sensor)
        .options(undefer(Sensor.passive_identity_opt_in))
        .where(Sensor.tenant_id == scope.tenant_id)
        .order_by(Sensor.id)
        .limit(100)
    )
    return IdentitySettings(
        enabled=bool(row is not None and row.passive_identity_enabled),
        workspace_version=row.version if row is not None else 0,
        sensors=tuple(
            SensorIdentitySetting(
                sensor_id=sensor.id,
                slug=sensor.slug,
                name=sensor.name,
                capture_mode=sensor.capture_mode.value,
                opted_in=sensor.passive_identity_opt_in,
                version=sensor.version,
            )
            for sensor in sensors
        ),
    )


def update_settings(
    context: AuthContext, payload: IdentitySettingsPatch, request_id: UUID
) -> IdentitySettings:
    session, scope = context.session, context.identity.scope
    session.execute(text("SET LOCAL statement_timeout = '3s'"))
    lock_tenant(session, scope, write=True)
    row = workspace_row(session, scope)
    version = row.version if row is not None else 0
    if payload.workspace_version != version:
        raise ApiError(
            409, "version_conflict", "The workspace settings changed; refresh and review"
        )
    if payload.enabled == bool(row is not None and row.passive_identity_enabled):
        return read_settings(context)
    if version == 2**31 - 1:
        raise ApiError(409, "version_limit", "Workspace settings require version maintenance")
    if row is None:
        tenant = session.scalar(select(Tenant).where(Tenant.id == scope.tenant_id))
        if tenant is None:
            raise ApiError(503, "workspace_unavailable", "Workspace context is unavailable")
        row = WorkspaceSettings(tenant_id=scope.tenant_id, display_label=tenant.display_name)
        session.add(row)
    row.version = version + 1
    row.passive_identity_enabled = payload.enabled
    row.updated_by = context.identity.user.id
    row.updated_at = context.runtime.clock()
    session.flush()
    append_audit(
        session,
        scope,
        actor=AuditActor(actor_type="user", user_id=context.identity.user.id),
        action="settings.updated",
        resource_type="workspace_settings",
        resource_id=scope.tenant_id,
        request_id=request_id,
        metadata=AuditMetadata(fields_changed=("passive_identity_enabled",)),
    )
    return read_settings(context)


def update_sensor(
    context: AuthContext, sensor_id: UUID, payload: IdentitySensorPatch, request_id: UUID
) -> IdentitySettings:
    session, scope = context.session, context.identity.scope
    session.execute(text("SET LOCAL statement_timeout = '3s'"))
    lock_tenant(session, scope, write=True)
    sensor = find_sensor(session, scope, sensor_id)
    current_version(sensor.version, payload.version)
    if payload.opted_in and sensor.capture_mode == CaptureMode.LIVE:
        raise ApiError(409, "source_mode_unavailable", "Source mode is not enabled")
    if sensor.passive_identity_opt_in != payload.opted_in:
        sensor.passive_identity_opt_in = payload.opted_in
        sensor.version += 1
        session.flush()
        append_audit(
            session,
            scope,
            actor=AuditActor(actor_type="user", user_id=context.identity.user.id),
            action="sensor.updated",
            resource_type="sensor",
            resource_id=sensor.id,
            request_id=request_id,
            metadata=AuditMetadata(fields_changed=("passive_identity_opt_in",)),
        )
    return read_settings(context)


# ---------------------------------------------------------------- bindings


def find_binding(session: Session, scope: TenantScope, binding_id: UUID) -> DeviceHardwareBinding:
    row = session.scalar(
        select(DeviceHardwareBinding).where(
            DeviceHardwareBinding.tenant_id == scope.tenant_id,
            DeviceHardwareBinding.id == binding_id,
        )
    )
    if row is None:
        raise ApiError(404, "binding_not_found", "Hardware binding not found")
    return row


def _append_revision(
    session: Session,
    scope: TenantScope,
    actor_id: UUID,
    binding: DeviceHardwareBinding,
    fields: BindingCreate | BindingPublish,
    state: str,
    now: datetime,
) -> DeviceHardwareBindingRevision:
    start = fields.effective_from or now
    if start < now:
        raise ApiError(422, "backdated_binding", "Binding start cannot precede server time")
    if fields.effective_until is not None and fields.effective_until <= start:
        raise ApiError(422, "invalid_binding_interval", "Binding end must follow its start")
    row = DeviceHardwareBindingRevision(
        id=uuid4(),
        tenant_id=scope.tenant_id,
        binding_id=binding.id,
        version=binding.version,
        state=state,
        effective_from=start,
        effective_until=fields.effective_until,
        rationale=fields.rationale,
        actor_user_id=actor_id,
        recorded_at=now,
    )
    session.add(row)
    session.flush()
    return row


def create_binding(
    session: Session,
    scope: TenantScope,
    actor_id: UUID,
    payload: BindingCreate,
    now: datetime,
    request_id: UUID,
) -> DeviceHardwareBinding:
    lock_tenant(session, scope, write=True)
    device = find_device(session, scope, payload.device_id)
    if device.archived_at is not None:
        raise ApiError(409, "device_archived", "Archived devices cannot be changed")
    writable_segment(session, scope, payload.capture_segment_id)
    if now < device.created_at:
        raise ApiError(503, "clock_not_ready", "Server clock is not ready")
    # The device must already be placed on this segment by a static mapping (same tenant).
    placed = session.scalar(
        select(DeviceMapping.id)
        .where(
            DeviceMapping.tenant_id == scope.tenant_id,
            DeviceMapping.device_id == device.id,
            DeviceMapping.capture_segment_id == payload.capture_segment_id,
        )
        .limit(1)
    )
    if placed is None:
        raise ApiError(
            422,
            "binding_segment_mismatch",
            "The device has no static mapping on this capture segment",
        )
    taken = session.scalar(
        select(DeviceHardwareBinding.id).where(
            DeviceHardwareBinding.tenant_id == scope.tenant_id,
            DeviceHardwareBinding.capture_segment_id == payload.capture_segment_id,
            DeviceHardwareBinding.mac == payload.mac,
        )
    )
    if taken is not None:
        raise ApiError(409, "binding_exists", "This hardware address is already bound here")
    row = DeviceHardwareBinding(
        id=uuid4(),
        tenant_id=scope.tenant_id,
        device_id=device.id,
        capture_segment_id=payload.capture_segment_id,
        mac=payload.mac,
        version=1,
        created_at=now,
    )
    session.add(row)
    session.flush()
    _append_revision(session, scope, actor_id, row, payload, "active", now)
    record_change(session, scope, actor_id, request_id, "binding.created", "device_binding", row.id)
    return row


def publish_binding(
    session: Session,
    scope: TenantScope,
    actor_id: UUID,
    binding_id: UUID,
    payload: BindingPublish,
    now: datetime,
    request_id: UUID,
) -> DeviceHardwareBindingRevision:
    lock_tenant(session, scope, write=True)
    binding = find_binding(session, scope, binding_id)
    current_version(binding.version, payload.version)
    previous = session.scalar(
        select(DeviceHardwareBindingRevision).where(
            DeviceHardwareBindingRevision.tenant_id == scope.tenant_id,
            DeviceHardwareBindingRevision.binding_id == binding.id,
            DeviceHardwareBindingRevision.version == binding.version,
        )
    )
    if previous is None:
        raise ApiError(503, "unavailable", "Binding history is unavailable")
    if now < max(binding.created_at, previous.recorded_at):
        raise ApiError(503, "clock_not_ready", "Server clock is not ready")
    binding.version += 1
    revision = _append_revision(session, scope, actor_id, binding, payload, payload.state, now)
    record_change(
        session, scope, actor_id, request_id, "binding.published", "device_binding", binding.id
    )
    return revision


def binding_page(
    context: AuthContext, limit: int, after: UUID | None, device_id: UUID | None
) -> BindingPage:
    scope = context.identity.scope
    query = select(DeviceHardwareBinding).where(DeviceHardwareBinding.tenant_id == scope.tenant_id)
    if device_id is not None:
        find_device(context.session, scope, device_id)
        query = query.where(DeviceHardwareBinding.device_id == device_id)
    if after is not None:
        query = query.where(DeviceHardwareBinding.id > after)
    rows = list(context.session.scalars(query.order_by(DeviceHardwareBinding.id).limit(limit + 1)))
    return BindingPage(
        items=tuple(BindingView.model_validate(row) for row in rows[:limit]),
        next_cursor=rows[limit - 1].id if len(rows) > limit else None,
    )


def revision_page(
    context: AuthContext, binding_id: UUID, limit: int, after_version: int
) -> BindingRevisionPage:
    scope = context.identity.scope
    find_binding(context.session, scope, binding_id)
    rows = list(
        context.session.scalars(
            select(DeviceHardwareBindingRevision)
            .where(
                DeviceHardwareBindingRevision.tenant_id == scope.tenant_id,
                DeviceHardwareBindingRevision.binding_id == binding_id,
                DeviceHardwareBindingRevision.version > after_version,
            )
            .order_by(DeviceHardwareBindingRevision.version)
            .limit(limit + 1)
        )
    )
    return BindingRevisionPage(
        items=tuple(BindingRevisionView.model_validate(row) for row in rows[:limit]),
        next_version=rows[limit - 1].version if len(rows) > limit else None,
    )
