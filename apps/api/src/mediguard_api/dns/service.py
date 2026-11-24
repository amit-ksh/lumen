"""DNS enrichment ingest, DNS-001 evaluation, reads and settings (ADR-0047).

Boundaries kept here: off by default (workspace switch AND per-sensor opt-in), synthetic reserved
names only, allowlisted fields only, tenant/sensor from the authenticated credential, idempotent
by stable key and fingerprint, no payload, and alerts that are investigative signals only.
"""

import hmac
from datetime import UTC, datetime, timedelta
from typing import cast
from uuid import UUID, uuid4

from mediguard_contracts.dns import (
    DNS_FINGERPRINT_VERSION,
    ZeekDnsQuery,
    dns_fingerprint,
    dns_record_digest,
    parse_dns_query,
)
from mediguard_contracts.network import MetadataDecodeError
from sqlalchemy import and_, func, or_, select, text
from sqlalchemy.orm import Session, undefer

from mediguard_api import pagination
from mediguard_api.audit.service import AuditActor, AuditMetadata, append_audit
from mediguard_api.auth.dependencies import AuthContext
from mediguard_api.auth.session_service import lock_tenant
from mediguard_api.baselines.models import BaselineDomain, BaselineRevision
from mediguard_api.baselines.service import effective_baseline
from mediguard_api.detection.rules import DNS_SPEC, evaluate_dns, spec_digest
from mediguard_api.dns.models import DnsAlert, DnsAlertMatch, DnsObservation
from mediguard_api.dns.schemas import (
    ApprovedSnapshot,
    DnsAlertDetail,
    DnsAlertPage,
    DnsAlertSummary,
    DnsBatchReceipt,
    DnsEvidence,
    DnsIngestRequest,
    DnsObservationDetail,
    DnsObservationPage,
    DnsObservationQuery,
    DnsObservationSummary,
    DnsRowOutcome,
    DnsRuleFacts,
    DnsSensorPatch,
    DnsSettings,
    DnsSettingsPatch,
    SensorDnsSetting,
)
from mediguard_api.errors import ApiError
from mediguard_api.events.schemas import ObservedName
from mediguard_api.inventory.resolver import resolve_static_identity
from mediguard_api.inventory.service import current_version
from mediguard_api.sensors.models import CaptureMode, Sensor
from mediguard_api.sensors.service import SensorIdentity, find_sensor
from mediguard_api.tenancy.models import Tenant
from mediguard_api.tenancy.repository import TenantScope
from mediguard_api.workspace.models import WorkspaceSettings

DNS_SPEC_SHA256 = spec_digest(DNS_SPEC)
PAGE_STATEMENT_TIMEOUT = "SET LOCAL statement_timeout = '3s'"
NAME_WINDOW = timedelta(seconds=300)
OBSERVED_NAME_LIMIT = 10
EVIDENCE_LIMIT = 25
TITLE = "Query name outside approved domains"
DESCRIPTION = (
    "A synthetic DNS observation did not match any approved domain suffix for this device. "
    "Human investigation is required; this is not proof of compromise."
)


def workspace_row(session: Session, scope: TenantScope) -> WorkspaceSettings | None:
    return session.scalar(
        select(WorkspaceSettings).where(WorkspaceSettings.tenant_id == scope.tenant_id)
    )


def enrichment_enabled(session: Session, scope: TenantScope) -> bool:
    row = workspace_row(session, scope)
    return bool(row is not None and row.dns_enrichment_enabled)


def bucket(at: datetime) -> datetime:
    at = at.astimezone(UTC)
    return at.replace(minute=at.minute - at.minute % 5, second=0, microsecond=0)


# ---------------------------------------------------------------- ingest


def _parse(raw: str) -> tuple[ZeekDnsQuery | None, str | None]:
    try:
        return parse_dns_query(raw.encode("utf-8")), None
    except UnicodeError:
        return None, "invalid_dns_query"
    except MetadataDecodeError as exc:
        return None, exc.code


def accept_batch(
    session: Session,
    identity: SensorIdentity,
    payload: DnsIngestRequest,
    now: datetime,
    request_id: UUID,
) -> DnsBatchReceipt:
    scope, sensor = identity.scope, identity.sensor
    # Refuse before parsing or storing anything. The sensor transaction rolls back untouched.
    if not enrichment_enabled(session, scope):
        raise ApiError(409, "dns_enrichment_disabled", "DNS enrichment is not enabled")
    if sensor.capture_mode == CaptureMode.LIVE:
        raise ApiError(409, "source_mode_unavailable", "Source mode is not enabled")
    if not sensor.dns_enrichment_opt_in:
        raise ApiError(409, "dns_sensor_not_enabled", "DNS enrichment is not enabled for sensor")
    if now < sensor.created_at or now < identity.credential.created_at:
        raise ApiError(503, "clock_not_ready", "Server clock is not ready")

    parsed = [(row.stable_record_key, *_parse(row.zeek_json)) for row in payload.records]
    keys = sorted({key for key, record, _ in parsed if record is not None})
    stored: dict[str, tuple[UUID, str]] = (
        {
            key: (identifier, digest)
            for key, identifier, digest in session.execute(
                select(
                    DnsObservation.stable_record_key,
                    DnsObservation.id,
                    DnsObservation.record_hash,
                ).where(
                    DnsObservation.tenant_id == scope.tenant_id,
                    DnsObservation.sensor_id == sensor.id,
                    DnsObservation.stable_record_key.in_(keys),
                )
            )
        }
        if keys
        else {}
    )
    outcomes: list[DnsRowOutcome] = []
    created: list[DnsObservation] = []
    for index, (key, record, error) in enumerate(parsed):
        outcome, code, observation_id = "rejected", error or "invalid_dns_query", None
        if record is not None:
            digest = dns_record_digest(record)
            existing = stored.get(key)
            if existing is not None:
                if hmac.compare_digest(existing[1], digest):
                    outcome, code, observation_id = "duplicate", "ok", existing[0]
                else:
                    code = "record_conflict"
            else:
                item = create_observation(session, identity, record, key, digest, now)
                created.append(item)
                stored[key] = (item.id, digest)
                outcome, code, observation_id = "accepted", "ok", item.id
        outcomes.append(
            DnsRowOutcome.model_validate(
                {"index": index, "outcome": outcome, "code": code, "observation_id": observation_id}
            )
        )
    if created:
        # Observations must exist before their alert evidence links are flushed.
        session.flush()
        for item in created:
            if item.eval_outcome == "matched":
                consequence(session, scope, item, now)
        append_audit(
            session,
            scope,
            actor=AuditActor(actor_type="system"),
            action="dns.ingest_recorded",
            resource_type="dns_ingest",
            resource_id=payload.batch_id,
            request_id=request_id,
            metadata=AuditMetadata(reason_code="synthetic_test"),
        )
    session.flush()
    return DnsBatchReceipt(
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
    record: ZeekDnsQuery,
    key: str,
    digest: str,
    now: datetime,
) -> DnsObservation:
    scope, sensor = identity.scope, identity.sensor
    query = record.normalized_query
    observed_at = record.observed_at
    resolution = resolve_static_identity(
        session, scope, sensor.capture_segment_id, record.origin_ip, observed_at
    )
    baseline_revision_id = None
    reason = "identity_unresolved"
    approved: tuple[str, ...] = ()
    if resolution.device_id is not None:
        baseline = effective_baseline(
            session, scope, resolution.device_id, sensor.capture_segment_id, observed_at
        )
        reason = baseline.reason
        if baseline.selected is not None and baseline.reason == "active":
            baseline_revision_id = baseline.selected.id
            approved = tuple(item.suffix for item in baseline.selected.approved_domains)
        elif baseline.selected is not None:
            baseline_revision_id = baseline.selected.id
    decision = evaluate_dns(
        identity_status=resolution.status,
        identity_method=resolution.identity_method,
        identity_confidence=resolution.identity_confidence,
        baseline_reason=reason,
        query=query,
        approved_domains=approved,
    )
    received = now.astimezone(UTC)
    skewed = abs(received - observed_at) > timedelta(seconds=120)
    candidate_parents = dict(resolution.candidate_parents)
    item = DnsObservation(
        id=uuid4(),
        tenant_id=scope.tenant_id,
        sensor_id=sensor.id,
        capture_segment_id=sensor.capture_segment_id,
        accepted_credential_id=identity.credential.id,
        dns_fingerprint_version=DNS_FINGERPRINT_VERSION,
        source_event_id=record.uid,
        stable_record_key=key,
        fingerprint=dns_fingerprint(
            record, tenant_id=scope.tenant_id, sensor_id=sensor.id, stable_record_key=key
        ),
        record_hash=digest,
        observed_at=observed_at,
        received_at=received,
        time_quality="skew_suspected" if skewed else "normal",
        origin_ip=record.origin_ip,
        responder_ip=record.responder_ip,
        responder_port=record.responder_port,
        transport=record.proto,
        query=query,
        qtype=record.qtype_name,
        rcode=record.rcode_name,
        answers=list(record.answers),
        identity_status=resolution.status,
        device_id=resolution.device_id,
        mapping_id=(
            candidate_parents[resolution.mapping_revision_id]
            if resolution.mapping_revision_id is not None
            else None
        ),
        mapping_revision_id=resolution.mapping_revision_id,
        identity_method=resolution.identity_method,
        identity_confidence=resolution.identity_confidence,
        baseline_revision_id=baseline_revision_id,
        baseline_reason=reason,
        rule_id="DNS-001",
        rule_version=1,
        rule_spec_sha256=DNS_SPEC_SHA256,
        eval_outcome=decision.outcome,
        eval_reason=decision.reason,
        evaluated_at=now,
    )
    session.add(item)
    return item


def consequence(session: Session, scope: TenantScope, item: DnsObservation, now: datetime) -> None:
    assert item.device_id is not None
    start = bucket(item.observed_at)
    alert = session.scalar(
        select(DnsAlert).where(
            DnsAlert.tenant_id == scope.tenant_id,
            DnsAlert.device_id == item.device_id,
            DnsAlert.bucket_at == start,
        )
    )
    if alert is None:
        alert = DnsAlert(
            tenant_id=scope.tenant_id,
            device_id=item.device_id,
            rule_id="DNS-001",
            rule_version=1,
            spec_sha256=DNS_SPEC_SHA256,
            bucket_at=start,
            severity="low",
            evidence_confidence="high",
            identity_confidence="high",
            title=TITLE,
            description=DESCRIPTION,
            match_count=1,
            first_seen_at=item.observed_at,
            last_seen_at=item.observed_at,
            created_at=now,
            updated_at=now,
        )
        session.add(alert)
        session.flush()
        append_audit(
            session,
            scope,
            actor=AuditActor(actor_type="system"),
            action="dns.alert_created",
            resource_type="dns_alert",
            resource_id=alert.id,
            request_id=uuid4(),
            metadata=AuditMetadata(reason_code="deterministic_rule"),
        )
    session.add(DnsAlertMatch(tenant_id=scope.tenant_id, alert_id=alert.id, observation_id=item.id))
    session.flush()
    alert.match_count = (
        session.scalar(
            select(func.count())
            .select_from(DnsAlertMatch)
            .where(DnsAlertMatch.tenant_id == scope.tenant_id, DnsAlertMatch.alert_id == alert.id)
        )
        or 0
    )
    alert.first_seen_at = min(alert.first_seen_at, item.observed_at)
    alert.last_seen_at = max(alert.last_seen_at, item.observed_at)
    alert.updated_at = now
    append_audit(
        session,
        scope,
        actor=AuditActor(actor_type="system"),
        action="dns.alert_evidence_added",
        resource_type="dns_alert",
        resource_id=alert.id,
        request_id=uuid4(),
        metadata=AuditMetadata(reason_code="deterministic_rule"),
    )


# ---------------------------------------------------------------- reads


def _timeout(context: AuthContext) -> None:
    context.session.execute(text(PAGE_STATEMENT_TIMEOUT))


def observation_page(context: AuthContext, query: DnsObservationQuery) -> DnsObservationPage:
    _timeout(context)
    scope = context.identity.scope
    proofs = context.runtime.proofs
    assert proofs is not None
    binding = pagination.binding(
        proofs,
        scope.tenant_id,
        context.identity.user.id,
        "dns-observations-v1",
        query.canonical_filters(),
    )
    statement = select(DnsObservation).where(DnsObservation.tenant_id == scope.tenant_id)
    for name in ("device_id", "sensor_id", "origin_ip", "qtype", "eval_outcome"):
        value = getattr(query, name)
        if value is not None:
            column = (
                DnsObservation.eval_outcome
                if name == "eval_outcome"
                else getattr(DnsObservation, name)
            )
            statement = statement.where(column == value)
    if query.observed_from is not None:
        statement = statement.where(DnsObservation.observed_at >= query.observed_from)
    if query.observed_until is not None:
        statement = statement.where(DnsObservation.observed_at < query.observed_until)
    if query.after is not None:
        position = pagination.decode(proofs, binding, query.after)
        statement = statement.where(
            or_(
                DnsObservation.observed_at < position.at,
                and_(DnsObservation.observed_at == position.at, DnsObservation.id < position.id),
            )
        )
    rows = list(
        context.session.scalars(
            statement.order_by(DnsObservation.observed_at.desc(), DnsObservation.id.desc()).limit(
                query.limit + 1
            )
        )
    )
    cursor = None
    if len(rows) > query.limit:
        last = rows[query.limit - 1]
        cursor = pagination.encode(proofs, binding, last.observed_at, last.id)
    return DnsObservationPage(
        items=tuple(DnsObservationSummary.model_validate(row) for row in rows[: query.limit]),
        next_cursor=cursor,
    )


def observation_detail(context: AuthContext, identifier: UUID) -> DnsObservationDetail:
    _timeout(context)
    row = context.session.scalar(
        select(DnsObservation).where(
            DnsObservation.tenant_id == context.identity.scope.tenant_id,
            DnsObservation.id == identifier,
        )
    )
    if row is None:
        raise ApiError(404, "dns_observation_not_found", "DNS observation not found")
    return DnsObservationDetail.model_validate(row)


def observed_names(
    session: Session,
    scope: TenantScope,
    *,
    capture_segment_id: UUID,
    origin_ip: object,
    responder_ip: object,
    observed_at: datetime,
) -> tuple[ObservedName, ...]:
    """Names this client resolved to the connection's responder shortly before it connected.

    Joined by tenant, segment, origin, answer IP and a bounded window; never a claim about
    process, application or intent. Empty when enrichment is disabled.
    """
    if not enrichment_enabled(session, scope):
        return ()
    rows = session.scalars(
        select(DnsObservation)
        .where(
            DnsObservation.tenant_id == scope.tenant_id,
            DnsObservation.capture_segment_id == capture_segment_id,
            DnsObservation.origin_ip == origin_ip,
            DnsObservation.answers.contains([responder_ip]),
            DnsObservation.observed_at >= observed_at - NAME_WINDOW,
            DnsObservation.observed_at <= observed_at,
        )
        .order_by(DnsObservation.observed_at.desc(), DnsObservation.id.desc())
        .limit(OBSERVED_NAME_LIMIT)
    )
    return tuple(
        ObservedName.model_validate(
            {
                "observation_id": row.id,
                "query": row.query,
                "qtype": row.qtype,
                "observed_at": row.observed_at,
            }
        )
        for row in rows
    )


def alert_page(context: AuthContext, limit: int, after: str | None) -> DnsAlertPage:
    _timeout(context)
    scope = context.identity.scope
    proofs = context.runtime.proofs
    assert proofs is not None
    binding = pagination.binding(
        proofs, scope.tenant_id, context.identity.user.id, "dns-alerts-v1", "{}"
    )
    statement = select(DnsAlert).where(DnsAlert.tenant_id == scope.tenant_id)
    if after is not None:
        position = pagination.decode(proofs, binding, after)
        statement = statement.where(
            or_(
                DnsAlert.created_at < position.at,
                and_(DnsAlert.created_at == position.at, DnsAlert.id < position.id),
            )
        )
    rows = list(
        context.session.scalars(
            statement.order_by(DnsAlert.created_at.desc(), DnsAlert.id.desc()).limit(limit + 1)
        )
    )
    cursor = None
    if len(rows) > limit:
        last = rows[limit - 1]
        cursor = pagination.encode(proofs, binding, last.created_at, last.id)
    return DnsAlertPage(
        items=tuple(DnsAlertSummary.model_validate(row) for row in rows[:limit]),
        next_cursor=cursor,
    )


def alert_detail(context: AuthContext, identifier: UUID) -> DnsAlertDetail:
    _timeout(context)
    session, scope = context.session, context.identity.scope
    alert = session.scalar(
        select(DnsAlert).where(DnsAlert.tenant_id == scope.tenant_id, DnsAlert.id == identifier)
    )
    if alert is None:
        raise ApiError(404, "dns_alert_not_found", "DNS alert not found")
    if alert.spec_sha256 != DNS_SPEC_SHA256:
        raise ApiError(503, "evidence_unavailable", "Investigation evidence is incomplete")
    rows = list(
        session.scalars(
            select(DnsObservation)
            .join(
                DnsAlertMatch,
                and_(
                    DnsAlertMatch.tenant_id == DnsObservation.tenant_id,
                    DnsAlertMatch.observation_id == DnsObservation.id,
                ),
            )
            .where(
                DnsAlertMatch.tenant_id == scope.tenant_id,
                DnsAlertMatch.alert_id == alert.id,
                DnsObservation.eval_outcome == "matched",
                DnsObservation.rule_spec_sha256 == alert.spec_sha256,
                DnsObservation.device_id == alert.device_id,
            )
            .order_by(DnsObservation.observed_at.desc(), DnsObservation.id.desc())
            .limit(EVIDENCE_LIMIT)
        )
    )
    total = (
        session.scalar(
            select(func.count())
            .select_from(DnsAlertMatch)
            .where(DnsAlertMatch.tenant_id == scope.tenant_id, DnsAlertMatch.alert_id == alert.id)
        )
        or 0
    )
    if total != alert.match_count:
        raise ApiError(503, "evidence_unavailable", "Investigation evidence is incomplete")
    revisions = sorted({row.baseline_revision_id for row in rows if row.baseline_revision_id})
    snapshots: list[ApprovedSnapshot] = []
    for revision_id in revisions:
        revision = session.scalar(
            select(BaselineRevision).where(
                BaselineRevision.tenant_id == scope.tenant_id, BaselineRevision.id == revision_id
            )
        )
        if revision is None:
            raise ApiError(503, "evidence_unavailable", "Investigation evidence is incomplete")
        domains = tuple(
            session.scalars(
                select(BaselineDomain.suffix)
                .where(
                    BaselineDomain.tenant_id == scope.tenant_id,
                    BaselineDomain.revision_id == revision.id,
                )
                .order_by(BaselineDomain.suffix)
                .limit(100)
            )
        )
        snapshots.append(
            ApprovedSnapshot(
                baseline_revision_id=revision.id,
                baseline_version=revision.version,
                state=revision.state.value,
                erased=revision.erasure_id is not None,
                approved_domains=domains,
            )
        )
    return DnsAlertDetail(
        alert=DnsAlertSummary.model_validate(alert),
        rule=DnsRuleFacts(
            rule_id="DNS-001",
            version=1,
            spec_sha256=DNS_SPEC_SHA256,
            predicate=str(DNS_SPEC["predicate"]),
            match=str(DNS_SPEC["match"]),
            normalization=str(DNS_SPEC["normalization"]),
            identity_requirement=str(DNS_SPEC["identity"]),
        ),
        evidence=tuple(
            DnsEvidence(
                observation=DnsObservationSummary.model_validate(row),
                baseline_revision_id=cast(UUID, row.baseline_revision_id),
                reason="domain_not_approved",
            )
            for row in rows
        ),
        evidence_total=total,
        snapshots=tuple(snapshots),
    )


# ---------------------------------------------------------------- settings


def read_settings(context: AuthContext) -> DnsSettings:
    context.session.execute(text("SET LOCAL statement_timeout = '3s'"))
    scope = context.identity.scope
    row = workspace_row(context.session, scope)
    sensors = context.session.scalars(
        select(Sensor)
        .options(undefer(Sensor.dns_enrichment_opt_in))
        .where(Sensor.tenant_id == scope.tenant_id)
        .order_by(Sensor.id)
        .limit(100)
    )
    return DnsSettings(
        enabled=bool(row is not None and row.dns_enrichment_enabled),
        workspace_version=row.version if row is not None else 0,
        sensors=tuple(
            SensorDnsSetting(
                sensor_id=sensor.id,
                slug=sensor.slug,
                name=sensor.name,
                capture_mode=sensor.capture_mode.value,
                opted_in=sensor.dns_enrichment_opt_in,
                version=sensor.version,
            )
            for sensor in sensors
        ),
    )


def update_settings(
    context: AuthContext, payload: DnsSettingsPatch, request_id: UUID
) -> DnsSettings:
    session, scope = context.session, context.identity.scope
    session.execute(text("SET LOCAL statement_timeout = '3s'"))
    lock_tenant(session, scope, write=True)
    row = workspace_row(session, scope)
    version = row.version if row is not None else 0
    if payload.workspace_version != version:
        raise ApiError(
            409, "version_conflict", "The workspace settings changed; refresh and review"
        )
    if payload.enabled == bool(row is not None and row.dns_enrichment_enabled):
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
    row.dns_enrichment_enabled = payload.enabled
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
        metadata=AuditMetadata(fields_changed=("dns_enrichment_enabled",)),
    )
    return read_settings(context)


def update_sensor(
    context: AuthContext, sensor_id: UUID, payload: DnsSensorPatch, request_id: UUID
) -> DnsSettings:
    session, scope = context.session, context.identity.scope
    session.execute(text("SET LOCAL statement_timeout = '3s'"))
    lock_tenant(session, scope, write=True)
    sensor = find_sensor(session, scope, sensor_id)
    current_version(sensor.version, payload.version)
    if payload.opted_in and sensor.capture_mode == CaptureMode.LIVE:
        raise ApiError(409, "source_mode_unavailable", "Source mode is not enabled")
    if sensor.dns_enrichment_opt_in != payload.opted_in:
        sensor.dns_enrichment_opt_in = payload.opted_in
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
            metadata=AuditMetadata(fields_changed=("dns_enrichment_opt_in",)),
        )
    return read_settings(context)
