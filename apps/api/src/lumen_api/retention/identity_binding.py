"""Bound the exact typed rows observed by an identity retention review."""

from typing import Annotated, Literal, NamedTuple, TypedDict
from uuid import UUID

from lumen_contracts.fixture_catalog import approved_fixtures
from pydantic import Field
from sqlalchemy import String, Table, Text, case, func, literal, or_, select, union_all
from sqlalchemy.dialects.postgresql import JSONB, aggregate_order_by
from sqlalchemy.sql import Select
from sqlalchemy.sql.elements import ColumnElement
from sqlalchemy.sql.selectable import FromClause

from lumen_api.audit.models import AuditEvent
from lumen_api.baselines.models import (
    Baseline,
    BaselineDomain,
    BaselinePeer,
    BaselineRevision,
    BaselineService,
)
from lumen_api.detection.models import (
    AlertMatch,
    IncidentAlert,
    NetworkAlert,
    NetworkIncident,
    RuleEvaluation,
    RuleTask,
)
from lumen_api.detection.temporal_models import (
    FailureWindowAnchor,
    FailureWindowSnapshot,
    FailureWindowWitness,
    SourceWindowClock,
    WindowAdmission,
)
from lumen_api.dns.models import DnsObservation
from lumen_api.errors import ApiError
from lumen_api.identity.models import (
    DeviceHardwareBinding,
    IdentityObservation,
    IdentityRuleEvaluation,
)
from lumen_api.ingestion.models import (
    EvaluationJob,
    EventIdentityCandidate,
    IngestBatch,
    IngestResult,
    NetworkEvent,
)
from lumen_api.inventory.models import CaptureSegment, Device, DeviceMapping, MappingRevision
from lumen_api.retention.configuration import configuration_fingerprint
from lumen_api.retention.models import (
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
from lumen_api.retention.schemas import RetentionView
from lumen_api.signals.models import (
    SignalAlert,
    SignalAlertEvidence,
    SignalIncident,
    SignalIncidentAlert,
)
from lumen_api.sources.models import SourceCompletion, SourceSession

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


class Pin(NamedTuple):
    """Columns a review commitment binds, so a later migration cannot silently change a digest.

    fields: the columns present when the table was first hashed (0044, or at creation for tables
    added later). later: columns added by later revisions, mapped to their default. A later
    column at its default adds nothing, so a digest issued before the migration still matches.
    A later column holding a non-default value is appended under "later", the digest changes and
    a fresh review is required. A string default starting with "@" names another column.
    """

    fields: tuple[str, ...]
    later: dict[str, object] = {}


PINS: dict[str, Pin] = {
    "alert_matches": Pin(
        (
            "tenant_id",
            "alert_id",
            "evaluation_id",
            "device_id",
            "rule_id",
            "rule_version",
            "evaluation_outcome",
        ),
    ),
    "audit_events": Pin(
        (
            "id",
            "tenant_id",
            "sequence",
            "encoding_version",
            "actor_type",
            "user_actor_id",
            "action",
            "resource_type",
            "resource_id",
            "occurred_at",
            "request_id",
            "metadata",
            "previous_hash",
            "entry_hash",
        ),
    ),
    "baseline_domains": Pin(
        (
            "id",
            "tenant_id",
            "revision_id",
            "suffix",
        ),
    ),
    "baseline_peers": Pin(
        (
            "id",
            "tenant_id",
            "revision_id",
            "address",
            "label",
            "peer_device_id",
        ),
    ),
    "baseline_revisions": Pin(
        (
            "id",
            "tenant_id",
            "baseline_id",
            "version",
            "state",
            "owner_user_id",
            "approved_by_user_id",
            "rationale",
            "recorded_at",
            "effective_from",
            "effective_until",
            "peer_count",
            "service_count",
            "connection_byte_limit",
            "erasure_id",
        ),
        {"domain_count": 0},
    ),
    "baseline_services": Pin(
        (
            "id",
            "tenant_id",
            "revision_id",
            "peer_address",
            "transport",
            "port",
            "service",
        ),
    ),
    "baselines": Pin(
        (
            "id",
            "tenant_id",
            "device_id",
            "capture_segment_id",
            "version",
            "created_at",
        ),
    ),
    "capture_segments": Pin(
        (
            "id",
            "tenant_id",
            "slug",
            "name",
            "capture_scope",
            "created_at",
        ),
        {
            "description": "",
            "version": 1,
            "updated_at": "@created_at",
            "archived_at": None,
            "archive_reason": None,
        },
    ),
    "device_hardware_bindings": Pin(
        (
            "id",
            "tenant_id",
            "device_id",
            "capture_segment_id",
            "mac",
            "version",
            "created_at",
        ),
    ),
    "device_mappings": Pin(
        (
            "id",
            "tenant_id",
            "device_id",
            "capture_segment_id",
            "version",
            "created_at",
        ),
    ),
    "dns_observations": Pin(
        (
            "id",
            "tenant_id",
            "sensor_id",
            "capture_segment_id",
            "accepted_credential_id",
            "dns_fingerprint_version",
            "source_event_id",
            "stable_record_key",
            "fingerprint",
            "record_hash",
            "observed_at",
            "received_at",
            "time_quality",
            "origin_ip",
            "responder_ip",
            "responder_port",
            "transport",
            "query",
            "qtype",
            "rcode",
            "answers",
            "identity_status",
            "device_id",
            "mapping_id",
            "mapping_revision_id",
            "identity_method",
            "identity_confidence",
            "baseline_revision_id",
            "baseline_reason",
            "rule_id",
            "rule_version",
            "rule_spec_sha256",
            "eval_outcome",
            "eval_reason",
            "evaluated_at",
        ),
    ),
    "evaluation_jobs": Pin(
        (
            "id",
            "tenant_id",
            "event_id",
            "source_session_id",
            "state",
            "created_at",
            "completion_id",
            "kind",
            "attempts",
            "available_at",
            "lease_until",
            "finished_at",
            "error_code",
        ),
    ),
    "event_identity_candidates": Pin(
        (
            "tenant_id",
            "event_id",
            "mapping_revision_id",
            "mapping_id",
            "capture_segment_id",
        ),
    ),
    "failure_window_anchors": Pin(
        (
            "tenant_id",
            "event_id",
            "evaluation_id",
            "source_session_id",
            "device_id",
            "rule_id",
            "rule_version",
            "qualifying_count",
            "evaluated_at",
            "finalized_at",
        ),
    ),
    "failure_window_snapshots": Pin(
        (
            "id",
            "tenant_id",
            "anchor_event_id",
            "evaluation_id",
            "source_session_id",
            "device_id",
            "rule_id",
            "rule_version",
            "evaluation_outcome",
            "qualifying_count",
            "recorded_at",
        ),
    ),
    "failure_window_witnesses": Pin(
        (
            "tenant_id",
            "snapshot_id",
            "position",
            "event_id",
            "source_session_id",
            "device_id",
        ),
    ),
    "identity_rule_evaluations": Pin(
        (
            "id",
            "tenant_id",
            "observation_id",
            "capture_segment_id",
            "rule_id",
            "rule_version",
            "rule_spec_sha256",
            "subject_kind",
            "device_id",
            "subject_ip",
            "binding_revision_id",
            "eval_outcome",
            "eval_reason",
            "witness",
            "evaluated_at",
        ),
    ),
    "incident_alerts": Pin(
        (
            "tenant_id",
            "incident_id",
            "alert_id",
            "device_id",
        ),
    ),
    "ingest_batches": Pin(
        (
            "id",
            "tenant_id",
            "sensor_id",
            "source_session_id",
            "batch_key",
            "request_hash",
            "input_count",
            "received_at",
        ),
    ),
    "ingest_results": Pin(
        (
            "tenant_id",
            "batch_id",
            "index",
            "source_session_id",
            "outcome",
            "code",
            "event_id",
        ),
    ),
    "mapping_revisions": Pin(
        (
            "id",
            "tenant_id",
            "mapping_id",
            "version",
            "address",
            "identity_confidence",
            "state",
            "effective_from",
            "effective_until",
            "rationale",
            "actor_user_id",
            "recorded_at",
            "erasure_id",
        ),
    ),
    "network_alerts": Pin(
        (
            "id",
            "tenant_id",
            "device_id",
            "responder_ip",
            "responder_port",
            "transport",
            "rule_id",
            "rule_version",
            "spec_sha256",
            "bucket_at",
            "severity",
            "evidence_confidence",
            "identity_confidence",
            "title",
            "description",
            "match_count",
            "first_seen_at",
            "last_seen_at",
            "created_at",
            "updated_at",
            "evidence_expiry_id",
            "expired_incident_id",
        ),
    ),
    "network_events": Pin(
        (
            "id",
            "tenant_id",
            "sensor_id",
            "source_session_id",
            "capture_segment_id",
            "accepted_credential_id",
            "schema_version",
            "fingerprint_version",
            "source_type",
            "fixture_id",
            "source_event_id",
            "stable_record_key",
            "event_fingerprint",
            "record_hash",
            "observed_at",
            "received_at",
            "snapshot_at",
            "time_quality",
            "origin_ip",
            "responder_ip",
            "origin_port",
            "responder_port",
            "transport",
            "service",
            "connection_state",
            "duration_ms",
            "origin_bytes",
            "response_bytes",
            "origin_packets",
            "response_packets",
            "origin_ip_bytes",
            "response_ip_bytes",
            "missed_bytes",
            "history",
            "local_orig",
            "local_resp",
            "ip_proto",
            "identity_status",
            "device_id",
            "mapping_id",
            "mapping_revision_id",
            "identity_method",
            "identity_confidence",
            "candidate_count_lower_bound",
            "candidates_truncated",
            "baseline_id",
            "baseline_revision_id",
            "baseline_reason",
            "clock_basis",
        ),
    ),
    "network_incidents": Pin(
        (
            "id",
            "tenant_id",
            "device_id",
            "responder_ip",
            "responder_port",
            "transport",
            "bucket_at",
            "status",
            "severity_max",
            "title",
            "summary",
            "alert_count",
            "version",
            "assigned_user_id",
            "resolved_at",
            "resolution_reason",
            "first_seen_at",
            "last_seen_at",
            "created_at",
            "updated_at",
            "evidence_expiry_id",
        ),
    ),
    "passive_identity_observations": Pin(
        (
            "id",
            "tenant_id",
            "sensor_id",
            "capture_segment_id",
            "accepted_credential_id",
            "identity_fingerprint_version",
            "source_event_id",
            "stable_record_key",
            "fingerprint",
            "record_hash",
            "observed_at",
            "received_at",
            "time_quality",
            "observation_kind",
            "mac",
            "ip",
            "lease_seconds",
            "device_id",
            "binding_id",
            "binding_revision_id",
            "identity_method",
            "identity_confidence",
        ),
    ),
    "positive_erasure_chunks": Pin(
        (
            "tenant_id",
            "erasure_id",
            "step",
            "phase",
            "removed_rows",
            "prefix_rows",
            "prefix_sha256",
            "finished_phase",
            "initial_seal",
            "audit_id",
        ),
    ),
    "positive_evidence_erasure_runs": Pin(
        (
            "tenant_id",
            "id",
            "expiry_id",
            "authorized_by",
            "authorized_at",
            "audit_id",
            "audit_action",
            "audit_resource_type",
            "plan_sha256",
            "retained_sha256",
            "phase_manifest",
        ),
    ),
    "positive_evidence_expiries": Pin(
        (
            "tenant_id",
            "id",
            "review_source_id",
            "policy_version",
            "retention_days",
            "approved_by",
            "audit_id",
            "audit_action",
            "audit_resource_type",
            "component_sha256",
            "age_basis_at",
            "eligible_at",
            "approved_at",
            "source_count",
            "case_count",
            "alert_count",
        ),
        {
            "review_kind": "network",
            "review_family": None,
            "review_incident_id": None,
            "observation_count": 0,
            "positive_days": None,
            "dns_days": None,
            "identity_days": None,
        },
    ),
    "positive_evidence_expiry_cases": Pin(
        (
            "tenant_id",
            "incident_id",
            "expiry_id",
            "kind",
        ),
    ),
    "positive_evidence_expiry_sources": Pin(
        (
            "tenant_id",
            "source_session_id",
            "expiry_id",
            "completion_id",
        ),
    ),
    "retention_configuration_approvals": Pin(
        (
            "tenant_id",
            "id",
            "kind",
            "parent_id",
            "baseline_revision_id",
            "mapping_revision_id",
            "published_version",
            "policy_version",
            "retention_days",
            "approved_by",
            "audit_id",
            "audit_action",
            "audit_resource_type",
            "review_sha256",
            "age_basis_at",
            "review_after",
            "approved_at",
        ),
    ),
    "retention_configuration_erasures": Pin(
        (
            "tenant_id",
            "id",
            "approval_id",
            "baseline_revision_id",
            "mapping_revision_id",
            "actor_id",
            "audit_id",
            "audit_action",
            "audit_resource_type",
            "erased_at",
            "selection_start",
            "selection_until",
            "plan_sha256",
            "publication_sha256",
            "removed_peer_rows",
            "removed_service_rows",
        ),
    ),
    "retention_policy_revisions": Pin(
        (
            "tenant_id",
            "version",
            "completed_source_days",
            "rationale",
            "approved_by",
            "approved_at",
            "expired_session_days",
            "revoked_credential_days",
            "heartbeat_diagnostics_days",
            "closed_investigation_days",
            "positive_evidence_days",
            "configuration_revision_days",
            "archived_device_days",
            "completed_source_identity_days",
        ),
        {"dns_observation_days": None, "passive_identity_days": None, "external_import_days": None},
    ),
    "retention_runs": Pin(
        (
            "tenant_id",
            "id",
            "version",
            "source_session_id",
            "completion_id",
            "policy_version",
            "retention_days",
            "approved_by",
            "source_ready_at",
            "eligible_after",
            "fenced_at",
            "state",
            "phase",
            "attempts",
            "available_at",
            "lease_until",
            "finished_at",
            "error_code",
            "anchors_removed",
            "evaluations_removed",
            "tasks_removed",
            "results_removed",
            "admissions_removed",
            "candidates_removed",
            "jobs_removed",
            "batches_removed",
            "events_removed",
        ),
    ),
    "rule_evaluations": Pin(
        (
            "id",
            "tenant_id",
            "task_id",
            "event_id",
            "device_id",
            "rule_id",
            "rule_version",
            "spec_sha256",
            "outcome",
            "reason",
            "evaluated_at",
        ),
    ),
    "rule_tasks": Pin(
        (
            "id",
            "tenant_id",
            "parent_job_id",
            "source_session_id",
            "event_id",
            "completion_id",
            "rule_id",
            "rule_version",
            "spec_sha256",
            "kind",
            "state",
            "created_at",
            "attempts",
            "available_at",
            "lease_until",
            "finished_at",
            "error_code",
        ),
    ),
    "signal_alert_evidence": Pin(
        (
            "id",
            "tenant_id",
            "alert_id",
            "evidence_kind",
            "dns_observation_id",
            "device_id",
            "rule_id",
            "rule_version",
            "evaluation_outcome",
            "identity_evaluation_id",
            "capture_segment_id",
            "subject_ip",
        ),
    ),
    "signal_alerts": Pin(
        (
            "id",
            "tenant_id",
            "family",
            "rule_id",
            "rule_version",
            "spec_sha256",
            "subject_kind",
            "device_id",
            "capture_segment_id",
            "subject_ip",
            "bucket_at",
            "severity",
            "evidence_confidence",
            "identity_confidence",
            "title",
            "description",
            "match_count",
            "first_seen_at",
            "last_seen_at",
            "created_at",
            "updated_at",
            "evidence_expiry_id",
            "expired_incident_id",
        ),
    ),
    "signal_incident_alerts": Pin(
        (
            "tenant_id",
            "incident_id",
            "alert_id",
            "family",
            "device_id",
        ),
    ),
    "signal_incidents": Pin(
        (
            "id",
            "tenant_id",
            "family",
            "subject_kind",
            "device_id",
            "capture_segment_id",
            "subject_ip",
            "bucket_at",
            "status",
            "severity_max",
            "title",
            "summary",
            "alert_count",
            "version",
            "assigned_user_id",
            "resolved_at",
            "resolution_reason",
            "first_seen_at",
            "last_seen_at",
            "created_at",
            "updated_at",
            "evidence_expiry_id",
        ),
    ),
    "source_completions": Pin(
        (
            "id",
            "tenant_id",
            "sensor_id",
            "source_session_id",
            "completed_credential_id",
            "completion_key",
            "schema_version",
            "digest_version",
            "accepted_count",
            "facts_sha256",
            "clock_basis",
            "synthetic_start_at",
            "watermark_at",
            "completed_at",
        ),
    ),
    "source_sessions": Pin(
        (
            "id",
            "tenant_id",
            "sensor_id",
            "capture_segment_id",
            "created_credential_id",
            "fixture_id",
            "simulation_run_id",
            "source_type",
            "provenance",
            "manifest_sha256",
            "content_sha256",
            "record_count",
            "synthetic_start_at",
            "synthetic_end_at",
            "created_at",
        ),
        {
            "pcap_sha256": None,
            "zeek_runtime_digest": None,
            # 0057_qnx_lab_tap: NULL for every non-tap session.
            "tap_packet_count": None,
            "tap_payload_bytes": None,
        },
    ),
    "source_window_clocks": Pin(
        (
            "tenant_id",
            "source_session_id",
            "max_observed_at",
            "watermark_at",
            "completion_id",
            "finalized_at",
        ),
    ),
    "window_admissions": Pin(
        (
            "tenant_id",
            "event_id",
            "source_session_id",
            "status",
            "basis",
            "watermark_before",
            "admitted_at",
        ),
    ),
}


class IdentityReviewBinding(RetentionView):
    status: Literal["awaiting_timing", "scope_too_large", "bound", "erased"]
    review_sha256: Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")] | None = None


class RowCommitment(TypedDict):
    rows: int
    sha256: str


def _sha256(value: ColumnElement[str]) -> ColumnElement[str]:
    return func.encode(func.sha256(func.convert_to(value, "UTF8")), "hex", type_=String)


def _changed(table: Table, name: str, default: object) -> ColumnElement[bool]:
    column = table.c[name]
    if isinstance(default, str) and default.startswith("@"):
        return column.is_distinct_from(table.c[default[1:]])
    return column.is_distinct_from(default)


def _rows(
    table: FromClause,
    tenant: UUID,
    condition: ColumnElement[bool],
    *,
    fields: tuple[str, ...] | None = None,
    later: dict[str, object] | None = None,
) -> Select[str]:
    assert isinstance(table, Table)
    if fields is None:
        # Work lease tokens never form part of a review.
        payload = func.to_jsonb(table.table_valued()).op("-")("lease_token").cast(Text)
    else:
        # The original digest binds exactly the pinned columns.
        pinned: ColumnElement[object] = func.jsonb_build_object(
            *(part for field in fields for part in (field, table.c[field])), type_=JSONB
        )
        if later:
            changed = or_(*(_changed(table, name, default) for name, default in later.items()))
            widened = pinned.op("||")(
                func.jsonb_build_object(
                    "later",
                    func.jsonb_build_object(
                        *(part for name in later for part in (name, table.c[name]))
                    ),
                    type_=JSONB,
                )
            )
            pinned = case((changed, widened), else_=pinned)
        payload = pinned.cast(Text)
    token = literal(table.name + ":") + _sha256(payload)
    return (
        select(token.label("token"))
        .select_from(table)
        .where(table.c.tenant_id == tenant, condition)
        .correlate(None)
    )


def _pinned(table: FromClause, tenant: UUID, condition: ColumnElement[bool]) -> Select[str]:
    assert isinstance(table, Table)
    pin = PINS[table.name]
    return _rows(table, tenant, condition, fields=pin.fields, later=pin.later)


def _commitment(tenant: UUID, *scopes: Select[str]) -> ColumnElement[dict[str, object]]:
    policy = RetentionPolicyRevision
    latest = (
        select(func.max(policy.version))
        .where(policy.tenant_id == tenant)
        .correlate(None)
        .scalar_subquery()
    )
    policy_row = _pinned(policy.__table__, tenant, policy.version == latest)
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
        _pinned(DeviceMapping.__table__, tenant, DeviceMapping.id.in_(mappings)),
        _pinned(MappingRevision.__table__, tenant, MappingRevision.id.in_(mapping_versions)),
        _pinned(Baseline.__table__, tenant, Baseline.id.in_(baselines)),
        _pinned(BaselineRevision.__table__, tenant, BaselineRevision.id.in_(baseline_versions)),
        _pinned(BaselinePeer.__table__, tenant, BaselinePeer.revision_id.in_(baseline_versions)),
        _pinned(
            BaselineService.__table__, tenant, BaselineService.revision_id.in_(baseline_versions)
        ),
        _pinned(
            BaselineDomain.__table__, tenant, BaselineDomain.revision_id.in_(baseline_versions)
        ),
        _pinned(DnsObservation.__table__, tenant, DnsObservation.device_id == identity),
        _pinned(SignalAlert.__table__, tenant, SignalAlert.device_id == identity),
        _pinned(SignalAlertEvidence.__table__, tenant, SignalAlertEvidence.device_id == identity),
        _pinned(SignalIncident.__table__, tenant, SignalIncident.device_id == identity),
        _pinned(SignalIncidentAlert.__table__, tenant, SignalIncidentAlert.device_id == identity),
        _pinned(IdentityObservation.__table__, tenant, IdentityObservation.device_id == identity),
        _pinned(
            DeviceHardwareBinding.__table__, tenant, DeviceHardwareBinding.device_id == identity
        ),
        _pinned(
            IdentityRuleEvaluation.__table__, tenant, IdentityRuleEvaluation.device_id == identity
        ),
        _pinned(
            approval.__table__,
            tenant,
            or_(
                approval.mapping_revision_id.in_(mapping_versions),
                approval.baseline_revision_id.in_(baseline_versions),
            ),
        ),
        _pinned(
            erasure.__table__,
            tenant,
            or_(
                erasure.mapping_revision_id.in_(mapping_versions),
                erasure.baseline_revision_id.in_(baseline_versions),
            ),
        ),
        _pinned(CaptureSegment.__table__, tenant, CaptureSegment.id.in_(segments)),
        _pinned(SourceSession.__table__, tenant, SourceSession.id.in_(sources)),
        _pinned(RetentionRun.__table__, tenant, RetentionRun.source_session_id.in_(sources)),
        _pinned(
            PositiveEvidenceExpirySource.__table__,
            tenant,
            PositiveEvidenceExpirySource.source_session_id.in_(sources),
        ),
        _pinned(NetworkEvent.__table__, tenant, NetworkEvent.id.in_(events)),
        _pinned(
            EventIdentityCandidate.__table__, tenant, EventIdentityCandidate.event_id.in_(events)
        ),
        _pinned(RuleEvaluation.__table__, tenant, RuleEvaluation.event_id.in_(events)),
        _pinned(FailureWindowAnchor.__table__, tenant, FailureWindowAnchor.device_id == identity),
        _pinned(
            FailureWindowSnapshot.__table__, tenant, FailureWindowSnapshot.device_id == identity
        ),
        _pinned(FailureWindowWitness.__table__, tenant, FailureWindowWitness.device_id == identity),
        _pinned(NetworkAlert.__table__, tenant, NetworkAlert.device_id == identity),
        _pinned(AlertMatch.__table__, tenant, AlertMatch.device_id == identity),
        _pinned(NetworkIncident.__table__, tenant, NetworkIncident.device_id == identity),
        _pinned(IncidentAlert.__table__, tenant, IncidentAlert.device_id == identity),
        _pinned(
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
        _pinned(SourceSession.__table__, tenant, SourceSession.id == identity),
        _pinned(SourceCompletion.__table__, tenant, SourceCompletion.source_session_id == identity),
        _pinned(
            SourceWindowClock.__table__, tenant, SourceWindowClock.source_session_id == identity
        ),
        _pinned(IngestBatch.__table__, tenant, IngestBatch.source_session_id == identity),
        _pinned(IngestResult.__table__, tenant, IngestResult.source_session_id == identity),
        _pinned(NetworkEvent.__table__, tenant, NetworkEvent.id.in_(events)),
        _pinned(
            EventIdentityCandidate.__table__, tenant, EventIdentityCandidate.event_id.in_(events)
        ),
        _pinned(WindowAdmission.__table__, tenant, WindowAdmission.source_session_id == identity),
        _pinned(EvaluationJob.__table__, tenant, EvaluationJob.source_session_id == identity),
        _pinned(RuleTask.__table__, tenant, RuleTask.source_session_id == identity),
        _pinned(RuleEvaluation.__table__, tenant, RuleEvaluation.event_id.in_(events)),
        _pinned(
            FailureWindowAnchor.__table__, tenant, FailureWindowAnchor.source_session_id == identity
        ),
        _pinned(
            FailureWindowSnapshot.__table__,
            tenant,
            FailureWindowSnapshot.source_session_id == identity,
        ),
        _pinned(
            FailureWindowWitness.__table__,
            tenant,
            FailureWindowWitness.source_session_id == identity,
        ),
        _pinned(RetentionRun.__table__, tenant, RetentionRun.source_session_id == identity),
        _pinned(expiry.__table__, tenant, expiry.id.in_(expiries)),
        _pinned(member.__table__, tenant, member.expiry_id.in_(expiries)),
        _pinned(
            PositiveEvidenceExpiryCase.__table__,
            tenant,
            PositiveEvidenceExpiryCase.expiry_id.in_(expiries),
        ),
        _pinned(erasure.__table__, tenant, erasure.id.in_(erasures)),
        _pinned(
            PositiveErasureChunk.__table__, tenant, PositiveErasureChunk.erasure_id.in_(erasures)
        ),
        _pinned(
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
