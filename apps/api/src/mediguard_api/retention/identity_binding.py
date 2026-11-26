"""Bound the exact typed rows observed by an identity retention review."""

from typing import Annotated, Literal, TypedDict
from uuid import UUID

from mediguard_contracts.fixture_catalog import approved_fixtures
from pydantic import Field
from sqlalchemy import String, Table, Text, case, func, literal, or_, select, union_all
from sqlalchemy.dialects.postgresql import JSONB, aggregate_order_by
from sqlalchemy.sql import Select
from sqlalchemy.sql.elements import ColumnElement
from sqlalchemy.sql.selectable import FromClause

from mediguard_api.audit.models import AuditEvent
from mediguard_api.baselines.models import (
    Baseline,
    BaselineDomain,
    BaselinePeer,
    BaselineRevision,
    BaselineService,
)
from mediguard_api.detection.models import (
    AlertMatch,
    IncidentAlert,
    NetworkAlert,
    NetworkIncident,
    RuleEvaluation,
    RuleTask,
)
from mediguard_api.detection.temporal_models import (
    FailureWindowAnchor,
    FailureWindowSnapshot,
    FailureWindowWitness,
    SourceWindowClock,
    WindowAdmission,
)
from mediguard_api.dns.models import DnsObservation
from mediguard_api.errors import ApiError
from mediguard_api.identity.models import (
    DeviceHardwareBinding,
    IdentityObservation,
    IdentityRuleEvaluation,
)
from mediguard_api.ingestion.models import (
    EvaluationJob,
    EventIdentityCandidate,
    IngestBatch,
    IngestResult,
    NetworkEvent,
)
from mediguard_api.inventory.models import CaptureSegment, Device, DeviceMapping, MappingRevision
from mediguard_api.retention.configuration import configuration_fingerprint
from mediguard_api.retention.models import (
    ConfigurationErasure,
    ConfigurationRetentionApproval,
    PositiveErasureChunk,
    PositiveEvidenceErasure,
    PositiveEvidenceExpiry,
    PositiveEvidenceExpiryCase,
    PositiveEvidenceExpirySource,
    RetentionPolicyRevision,
    RetentionRun,
)
from mediguard_api.retention.schemas import RetentionView
from mediguard_api.signals.models import (
    SignalAlert,
    SignalAlertEvidence,
    SignalIncident,
    SignalIncidentAlert,
)
from mediguard_api.sources.models import SourceCompletion, SourceSession

MAX_IDENTITY_REVIEW_ROWS = 50_000
IdentityKind = Literal["device", "source"]
DEVICE_REVIEW_V1_FIELDS = (
    "id",
    "tenant_id",
    "asset_tag",
    "name",
    "profile",
    "description",
    "version",
    "created_at",
    "updated_at",
    "archived_at",
    "archive_reason",
)


# Review v1 pins these columns (the schema when approvals arrived, 0042/0043) for tables that
# later revisions widened. A later column still at its default adds nothing to the commitment, so
# an approval issued before the upgrade keeps matching. A later column holding a non-default
# value is appended under "later", so the commitment changes and a fresh review is required.
POLICY_REVIEW_V1_FIELDS = (
    "tenant_id",
    "version",
    "completed_source_days",
    "expired_session_days",
    "revoked_credential_days",
    "heartbeat_diagnostics_days",
    "closed_investigation_days",
    "positive_evidence_days",
    "configuration_revision_days",
    "archived_device_days",
    "completed_source_identity_days",
    "rationale",
    "approved_by",
    "approved_at",
)
POLICY_LATER_FIELDS = ("dns_observation_days", "passive_identity_days", "external_import_days")
SEGMENT_REVIEW_V1_FIELDS = ("id", "tenant_id", "slug", "name", "capture_scope", "created_at")
SEGMENT_LATER_FIELDS = ("description", "version", "updated_at", "archived_at", "archive_reason")


class IdentityReviewBinding(RetentionView):
    status: Literal["awaiting_timing", "scope_too_large", "bound", "erased"]
    review_sha256: Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")] | None = None


class RowCommitment(TypedDict):
    rows: int
    sha256: str


def _sha256(value: ColumnElement[str]) -> ColumnElement[str]:
    return func.encode(func.sha256(func.convert_to(value, "UTF8")), "hex", type_=String)


def _rows(
    table: FromClause,
    tenant: UUID,
    condition: ColumnElement[bool],
    *,
    fields: tuple[str, ...] | None = None,
    later: tuple[str, ...] = (),
    later_changed: ColumnElement[bool] | None = None,
) -> Select[str]:
    assert isinstance(table, Table)
    if fields is not None and later:
        assert later_changed is not None
        pinned = func.jsonb_build_object(
            *(part for field in fields for part in (field, table.c[field])), type_=JSONB
        )
        widened = pinned.op("||")(
            func.jsonb_build_object(
                "later",
                func.jsonb_build_object(
                    *(part for field in later for part in (field, table.c[field]))
                ),
                type_=JSONB,
            )
        )
        payload = case((later_changed, widened), else_=pinned).cast(Text)
    elif fields is None:
        # Work lease tokens never form part of a review.
        payload = func.to_jsonb(table.table_valued()).op("-")("lease_token").cast(Text)
    else:
        # The original device digest binds exactly the v1 columns.
        payload = func.jsonb_build_object(
            *(part for field in fields for part in (field, table.c[field])), type_=JSONB
        ).cast(Text)
    token = literal(table.name + ":") + _sha256(payload)
    return (
        select(token.label("token"))
        .select_from(table)
        .where(table.c.tenant_id == tenant, condition)
        .correlate(None)
    )


def _commitment(tenant: UUID, *scopes: Select[str]) -> ColumnElement[dict[str, object]]:
    policy = RetentionPolicyRevision
    latest = (
        select(func.max(policy.version))
        .where(policy.tenant_id == tenant)
        .correlate(None)
        .scalar_subquery()
    )
    policy_row = _rows(
        policy.__table__,
        tenant,
        policy.version == latest,
        fields=POLICY_REVIEW_V1_FIELDS,
        later=POLICY_LATER_FIELDS,
        later_changed=or_(*(policy.__table__.c[name].is_not(None) for name in POLICY_LATER_FIELDS)),
    )
    rows = union_all(*scopes, policy_row).subquery()
    bounded = select(rows.c.token).limit(MAX_IDENTITY_REVIEW_ROWS + 1).subquery()
    encoded = func.string_agg(
        bounded.c.token, aggregate_order_by(literal("\n"), bounded.c.token.collate("C"))
    )
    return (
        select(
            func.jsonb_build_object(
                "rows",
                func.count(),
                "sha256",
                _sha256(func.coalesce(encoded, "", type_=Text)),
                type_=JSONB,
            )
        )
        .select_from(bounded)
        .scalar_subquery()
    )


def device_evidence(tenant: UUID, identity: UUID) -> Select[UUID]:
    mappings = select(DeviceMapping.id).where(
        DeviceMapping.tenant_id == tenant, DeviceMapping.device_id == identity
    )
    recorded = select(EventIdentityCandidate.event_id).where(
        EventIdentityCandidate.tenant_id == tenant,
        EventIdentityCandidate.mapping_id.in_(mappings),
    )
    # A truncated ambiguity can omit this mapping. Keep the original declared
    # interval because a later publication can shorten the current interval.
    truncated = (
        select(MappingRevision.id)
        .join(
            DeviceMapping,
            (DeviceMapping.tenant_id == MappingRevision.tenant_id)
            & (DeviceMapping.id == MappingRevision.mapping_id),
        )
        .where(
            MappingRevision.tenant_id == tenant,
            DeviceMapping.device_id == identity,
            DeviceMapping.capture_segment_id == NetworkEvent.capture_segment_id,
            MappingRevision.state == "active",
            MappingRevision.address == NetworkEvent.origin_ip,
            MappingRevision.effective_from <= NetworkEvent.observed_at,
            or_(
                MappingRevision.effective_until.is_(None),
                MappingRevision.effective_until > NetworkEvent.observed_at,
            ),
        )
        .correlate(NetworkEvent)
        .exists()
    )
    return select(NetworkEvent.id).where(
        NetworkEvent.tenant_id == tenant,
        or_(
            NetworkEvent.device_id == identity,
            NetworkEvent.id.in_(recorded),
            NetworkEvent.candidates_truncated.is_(True) & truncated,
        ),
    )


def device_rows(tenant: UUID, identity: UUID) -> ColumnElement[dict[str, object]]:
    mappings = select(DeviceMapping.id).where(
        DeviceMapping.tenant_id == tenant,
        DeviceMapping.device_id == identity,
    )
    mapping_versions = select(MappingRevision.id).where(
        MappingRevision.tenant_id == tenant,
        MappingRevision.mapping_id.in_(mappings),
    )
    peer_versions = select(BaselinePeer.revision_id).where(
        BaselinePeer.tenant_id == tenant,
        BaselinePeer.peer_device_id == identity,
    )
    peer_baselines = select(BaselineRevision.baseline_id).where(
        BaselineRevision.tenant_id == tenant,
        BaselineRevision.id.in_(peer_versions),
    )
    baselines = select(Baseline.id).where(
        Baseline.tenant_id == tenant,
        or_(Baseline.device_id == identity, Baseline.id.in_(peer_baselines)),
    )
    baseline_versions = select(BaselineRevision.id).where(
        BaselineRevision.tenant_id == tenant,
        BaselineRevision.baseline_id.in_(baselines),
    )
    segments = (
        select(DeviceMapping.capture_segment_id)
        .where(
            DeviceMapping.tenant_id == tenant,
            DeviceMapping.id.in_(mappings),
        )
        .union(
            select(Baseline.capture_segment_id).where(
                Baseline.tenant_id == tenant, Baseline.id.in_(baselines)
            ),
        )
    )
    sources = select(SourceSession.id).where(
        SourceSession.tenant_id == tenant,
        SourceSession.capture_segment_id.in_(segments),
    )
    events = device_evidence(tenant, identity)
    approval = ConfigurationRetentionApproval
    erasure = ConfigurationErasure
    return _commitment(
        tenant,
        _rows(Device.__table__, tenant, Device.id == identity, fields=DEVICE_REVIEW_V1_FIELDS),
        _rows(DeviceMapping.__table__, tenant, DeviceMapping.id.in_(mappings)),
        _rows(MappingRevision.__table__, tenant, MappingRevision.id.in_(mapping_versions)),
        _rows(Baseline.__table__, tenant, Baseline.id.in_(baselines)),
        _rows(BaselineRevision.__table__, tenant, BaselineRevision.id.in_(baseline_versions)),
        _rows(BaselinePeer.__table__, tenant, BaselinePeer.revision_id.in_(baseline_versions)),
        _rows(
            BaselineService.__table__, tenant, BaselineService.revision_id.in_(baseline_versions)
        ),
        _rows(BaselineDomain.__table__, tenant, BaselineDomain.revision_id.in_(baseline_versions)),
        _rows(DnsObservation.__table__, tenant, DnsObservation.device_id == identity),
        _rows(SignalAlert.__table__, tenant, SignalAlert.device_id == identity),
        _rows(SignalAlertEvidence.__table__, tenant, SignalAlertEvidence.device_id == identity),
        _rows(SignalIncident.__table__, tenant, SignalIncident.device_id == identity),
        _rows(SignalIncidentAlert.__table__, tenant, SignalIncidentAlert.device_id == identity),
        _rows(IdentityObservation.__table__, tenant, IdentityObservation.device_id == identity),
        _rows(DeviceHardwareBinding.__table__, tenant, DeviceHardwareBinding.device_id == identity),
        _rows(
            IdentityRuleEvaluation.__table__, tenant, IdentityRuleEvaluation.device_id == identity
        ),
        _rows(
            approval.__table__,
            tenant,
            or_(
                approval.mapping_revision_id.in_(mapping_versions),
                approval.baseline_revision_id.in_(baseline_versions),
            ),
        ),
        _rows(
            erasure.__table__,
            tenant,
            or_(
                erasure.mapping_revision_id.in_(mapping_versions),
                erasure.baseline_revision_id.in_(baseline_versions),
            ),
        ),
        _rows(
            CaptureSegment.__table__,
            tenant,
            CaptureSegment.id.in_(segments),
            fields=SEGMENT_REVIEW_V1_FIELDS,
            later=SEGMENT_LATER_FIELDS,
            later_changed=or_(
                CaptureSegment.description != "",
                CaptureSegment.version != 1,
                CaptureSegment.updated_at != CaptureSegment.created_at,
                CaptureSegment.archived_at.is_not(None),
                CaptureSegment.archive_reason.is_not(None),
            ),
        ),
        _rows(SourceSession.__table__, tenant, SourceSession.id.in_(sources)),
        _rows(RetentionRun.__table__, tenant, RetentionRun.source_session_id.in_(sources)),
        _rows(
            PositiveEvidenceExpirySource.__table__,
            tenant,
            PositiveEvidenceExpirySource.source_session_id.in_(sources),
        ),
        _rows(NetworkEvent.__table__, tenant, NetworkEvent.id.in_(events)),
        _rows(
            EventIdentityCandidate.__table__, tenant, EventIdentityCandidate.event_id.in_(events)
        ),
        _rows(RuleEvaluation.__table__, tenant, RuleEvaluation.event_id.in_(events)),
        _rows(FailureWindowAnchor.__table__, tenant, FailureWindowAnchor.device_id == identity),
        _rows(FailureWindowSnapshot.__table__, tenant, FailureWindowSnapshot.device_id == identity),
        _rows(FailureWindowWitness.__table__, tenant, FailureWindowWitness.device_id == identity),
        _rows(NetworkAlert.__table__, tenant, NetworkAlert.device_id == identity),
        _rows(AlertMatch.__table__, tenant, AlertMatch.device_id == identity),
        _rows(NetworkIncident.__table__, tenant, NetworkIncident.device_id == identity),
        _rows(IncidentAlert.__table__, tenant, IncidentAlert.device_id == identity),
        _rows(
            AuditEvent.__table__,
            tenant,
            (AuditEvent.resource_type == "device") & (AuditEvent.resource_id == identity),
        ),
    )


def source_rows(tenant: UUID, identity: UUID) -> ColumnElement[dict[str, object]]:
    events = select(NetworkEvent.id).where(
        NetworkEvent.tenant_id == tenant,
        NetworkEvent.source_session_id == identity,
    )
    member = PositiveEvidenceExpirySource
    expiry = PositiveEvidenceExpiry
    erasure = PositiveEvidenceErasure
    memberships = select(member.expiry_id).where(
        member.tenant_id == tenant,
        member.source_session_id == identity,
    )
    expiries = select(expiry.id).where(
        expiry.tenant_id == tenant,
        or_(expiry.id.in_(memberships), expiry.review_source_id == identity),
    )
    erasures = select(erasure.id).where(
        erasure.tenant_id == tenant, erasure.expiry_id.in_(expiries)
    )
    return _commitment(
        tenant,
        _rows(SourceSession.__table__, tenant, SourceSession.id == identity),
        _rows(SourceCompletion.__table__, tenant, SourceCompletion.source_session_id == identity),
        _rows(SourceWindowClock.__table__, tenant, SourceWindowClock.source_session_id == identity),
        _rows(IngestBatch.__table__, tenant, IngestBatch.source_session_id == identity),
        _rows(IngestResult.__table__, tenant, IngestResult.source_session_id == identity),
        _rows(NetworkEvent.__table__, tenant, NetworkEvent.id.in_(events)),
        _rows(
            EventIdentityCandidate.__table__, tenant, EventIdentityCandidate.event_id.in_(events)
        ),
        _rows(WindowAdmission.__table__, tenant, WindowAdmission.source_session_id == identity),
        _rows(EvaluationJob.__table__, tenant, EvaluationJob.source_session_id == identity),
        _rows(RuleTask.__table__, tenant, RuleTask.source_session_id == identity),
        _rows(RuleEvaluation.__table__, tenant, RuleEvaluation.event_id.in_(events)),
        _rows(
            FailureWindowAnchor.__table__, tenant, FailureWindowAnchor.source_session_id == identity
        ),
        _rows(
            FailureWindowSnapshot.__table__,
            tenant,
            FailureWindowSnapshot.source_session_id == identity,
        ),
        _rows(
            FailureWindowWitness.__table__,
            tenant,
            FailureWindowWitness.source_session_id == identity,
        ),
        _rows(RetentionRun.__table__, tenant, RetentionRun.source_session_id == identity),
        _rows(expiry.__table__, tenant, expiry.id.in_(expiries)),
        _rows(member.__table__, tenant, member.expiry_id.in_(expiries)),
        _rows(
            PositiveEvidenceExpiryCase.__table__,
            tenant,
            PositiveEvidenceExpiryCase.expiry_id.in_(expiries),
        ),
        _rows(erasure.__table__, tenant, erasure.id.in_(erasures)),
        _rows(
            PositiveErasureChunk.__table__, tenant, PositiveErasureChunk.erasure_id.in_(erasures)
        ),
        _rows(
            AuditEvent.__table__,
            tenant,
            (AuditEvent.resource_type == "source_session") & (AuditEvent.resource_id == identity),
        ),
    )


def review_binding(
    snapshot: RowCommitment | None,
    tenant: UUID,
    kind: IdentityKind,
    identity: UUID,
    state: str,
    timing_facts: dict[str, object],
) -> IdentityReviewBinding:
    if snapshot is None:
        return IdentityReviewBinding(status="awaiting_timing")
    if snapshot["rows"] > MAX_IDENTITY_REVIEW_ROWS:
        return IdentityReviewBinding(status="scope_too_large")
    try:
        catalogue = sorted(approved_fixtures(), key=lambda entry: entry.fixture_id)
    except (OSError, ValueError):
        raise ApiError(
            503, "identity_review_unavailable", "Identity review is unavailable"
        ) from None
    return IdentityReviewBinding(
        status="bound",
        review_sha256=configuration_fingerprint(
            {
                "encoding": "identity-retention-review-v1",
                "scope": (tenant, kind, identity),
                "state": state,
                "timing": timing_facts,
                "snapshot": snapshot,
                "replay_catalogue": [fixture.model_dump(mode="python") for fixture in catalogue],
            }
        ),
    )
