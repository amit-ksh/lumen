"""Immutable policy approvals and durable, tenant-bound source expiry records."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Computed,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from mediguard_api.audit.service import (
    CONFIGURATION_APPROVAL_ACTION,
    CONFIGURATION_APPROVAL_RESOURCE,
    CONFIGURATION_ERASURE_ACTION,
    CONFIGURATION_ERASURE_RESOURCE,
    DEVICE_ERASURE_ACTION,
    DEVICE_ERASURE_RESOURCE,
    IDENTITY_APPROVAL_ACTION,
    IDENTITY_APPROVAL_RESOURCE,
    POSITIVE_ERASURE_ACTION,
    POSITIVE_ERASURE_RESOURCE,
    POSITIVE_EXPIRY_ACTION,
    POSITIVE_EXPIRY_RESOURCE,
)
from mediguard_api.db import Base
from mediguard_api.detection.leases import LeaseFields, lease_checks


class RetentionPolicyRevision(Base):
    __tablename__ = "retention_policy_revisions"
    __table_args__ = (
        UniqueConstraint(
            "tenant_id",
            "version",
            "archived_device_days",
            name="uq_retention_policy_device_identity_days",
        ),
        UniqueConstraint(
            "tenant_id",
            "version",
            "completed_source_identity_days",
            name="uq_retention_policy_source_identity_days",
        ),
        UniqueConstraint(
            "tenant_id", "version", "completed_source_days", name="uq_retention_policy_duration"
        ),
        UniqueConstraint(
            "tenant_id", "version", "expired_session_days", name="uq_retention_policy_session_days"
        ),
        CheckConstraint(
            "expired_session_days IS NULL OR expired_session_days BETWEEN 1 AND 3650",
            name="session_duration",
        ),
        UniqueConstraint(
            "tenant_id",
            "version",
            "revoked_credential_days",
            name="uq_retention_policy_credential_days",
        ),
        CheckConstraint(
            "revoked_credential_days IS NULL OR revoked_credential_days BETWEEN 1 AND 3650",
            name="credential_duration",
        ),
        UniqueConstraint(
            "tenant_id",
            "version",
            "heartbeat_diagnostics_days",
            name="uq_retention_policy_heartbeat_days",
        ),
        CheckConstraint(
            "heartbeat_diagnostics_days IS NULL OR heartbeat_diagnostics_days BETWEEN 1 AND 3650",
            name="heartbeat_duration",
        ),
        UniqueConstraint(
            "tenant_id",
            "version",
            "closed_investigation_days",
            name="uq_retention_policy_investigation_days",
        ),
        CheckConstraint(
            "closed_investigation_days IS NULL OR closed_investigation_days BETWEEN 1 AND 3650",
            name="investigation_duration",
        ),
        UniqueConstraint(
            "tenant_id",
            "version",
            "positive_evidence_days",
            name="uq_retention_policy_positive_days",
        ),
        CheckConstraint(
            "positive_evidence_days IS NULL OR positive_evidence_days BETWEEN 1 AND 3650",
            name="positive_evidence_duration",
        ),
        UniqueConstraint(
            "tenant_id",
            "version",
            "configuration_revision_days",
            name="uq_retention_policy_configuration_days",
        ),
        CheckConstraint(
            "configuration_revision_days IS NULL OR configuration_revision_days BETWEEN 1 AND 3650",
            name="configuration_revision_duration",
        ),
        UniqueConstraint(
            "tenant_id", "version", "dns_observation_days", name="uq_retention_policy_dns_days"
        ),
        UniqueConstraint(
            "tenant_id",
            "version",
            "passive_identity_days",
            name="uq_retention_policy_identity_days",
        ),
        *(
            CheckConstraint(
                f"{column} IS NULL OR {column} BETWEEN 1 AND 3650", name=f"{column}_duration"
            )
            for column in (
                "archived_device_days",
                "completed_source_identity_days",
                "dns_observation_days",
                "passive_identity_days",
                "external_import_days",
            )
        ),
        ForeignKeyConstraint(
            ["tenant_id", "approved_by"],
            ["users.tenant_id", "users.id"],
            name="fk_retention_policy_actor",
            ondelete="RESTRICT",
        ),
        CheckConstraint("version BETWEEN 1 AND 2147483647", name="version_range"),
        CheckConstraint(
            "completed_source_days IS NULL OR completed_source_days BETWEEN 1 AND 3650",
            name="duration",
        ),
        CheckConstraint(
            "length(rationale) BETWEEN 10 AND 500 AND rationale = btrim(rationale) "
            "AND rationale !~ '[[:cntrl:]]'",
            name="rationale",
        ),
    )
    tenant_id: Mapped[UUID] = mapped_column(
        ForeignKey("tenants.id", ondelete="RESTRICT"), primary_key=True
    )
    version: Mapped[int] = mapped_column(Integer, primary_key=True)
    completed_source_days: Mapped[int | None] = mapped_column(Integer)
    expired_session_days: Mapped[int | None] = mapped_column(Integer)
    revoked_credential_days: Mapped[int | None] = mapped_column(Integer)
    heartbeat_diagnostics_days: Mapped[int | None] = mapped_column(Integer)
    closed_investigation_days: Mapped[int | None] = mapped_column(Integer)
    positive_evidence_days: Mapped[int | None] = mapped_column(Integer)
    configuration_revision_days: Mapped[int | None] = mapped_column(Integer)
    archived_device_days: Mapped[int | None] = mapped_column(Integer)
    completed_source_identity_days: Mapped[int | None] = mapped_column(Integer)
    dns_observation_days: Mapped[int | None] = mapped_column(Integer)
    passive_identity_days: Mapped[int | None] = mapped_column(Integer)
    external_import_days: Mapped[int | None] = mapped_column(Integer)
    rationale: Mapped[str] = mapped_column(String(500))
    approved_by: Mapped[UUID]
    approved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class IdentityRetentionApproval(Base):
    """Exact consent for an owned identity while its stable root is retained."""

    __tablename__ = "retention_identity_approvals"
    __table_args__ = (
        UniqueConstraint("tenant_id", "id", "device_id", name="uq_identity_approval_device_target"),
        ForeignKeyConstraint(
            ["tenant_id", "device_id"],
            ["devices.tenant_id", "devices.id"],
            name="fk_identity_approval_device",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "source_session_id"],
            ["source_sessions.tenant_id", "source_sessions.id"],
            name="fk_identity_approval_source",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "policy_version", "archived_device_days"],
            [
                "retention_policy_revisions.tenant_id",
                "retention_policy_revisions.version",
                "retention_policy_revisions.archived_device_days",
            ],
            name="fk_identity_approval_device_policy",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "policy_version", "completed_source_identity_days"],
            [
                "retention_policy_revisions.tenant_id",
                "retention_policy_revisions.version",
                "retention_policy_revisions.completed_source_identity_days",
            ],
            name="fk_identity_approval_source_policy",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "approved_by"],
            ["users.tenant_id", "users.id"],
            name="fk_identity_approval_actor",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "audit_id", "approved_by", "audit_resource_type", "id", "audit_action"],
            [
                "audit_events.tenant_id",
                "audit_events.id",
                "audit_events.user_actor_id",
                "audit_events.resource_type",
                "audit_events.resource_id",
                "audit_events.action",
            ],
            name="fk_identity_approval_audit",
            ondelete="RESTRICT",
        ),
        CheckConstraint(
            "(kind = 'device' AND device_id IS NOT NULL AND archived_device_days IS NOT NULL "
            "AND source_session_id IS NULL AND completed_source_identity_days IS NULL) OR "
            "(kind = 'source' AND source_session_id IS NOT NULL "
            "AND completed_source_identity_days IS NOT NULL "
            "AND device_id IS NULL AND archived_device_days IS NULL)",
            name="identity_kind",
        ),
        CheckConstraint(
            f"audit_action = '{IDENTITY_APPROVAL_ACTION}' "
            f"AND audit_resource_type = '{IDENTITY_APPROVAL_RESOURCE}'",
            name="audit_binding",
        ),
        CheckConstraint("review_sha256 ~ '^[0-9a-f]{64}$'", name="review"),
        CheckConstraint(
            "review_after = age_basis_at + "
            "COALESCE(archived_device_days, completed_source_identity_days) * INTERVAL '24 hours' "
            "AND approved_at >= review_after "
            "AND isfinite(age_basis_at) AND isfinite(review_after) AND isfinite(approved_at)",
            name="review_clock",
        ),
        Index(
            "uq_identity_approval_device_review",
            "tenant_id",
            "device_id",
            "review_sha256",
            unique=True,
            postgresql_where=text("device_id IS NOT NULL"),
        ),
        Index(
            "uq_identity_approval_source_review",
            "tenant_id",
            "source_session_id",
            "review_sha256",
            unique=True,
            postgresql_where=text("source_session_id IS NOT NULL"),
        ),
    )

    tenant_id: Mapped[UUID] = mapped_column(primary_key=True)
    id: Mapped[UUID] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(String(8))
    device_id: Mapped[UUID | None]
    source_session_id: Mapped[UUID | None]
    policy_version: Mapped[int] = mapped_column(Integer)
    archived_device_days: Mapped[int | None] = mapped_column(Integer)
    completed_source_identity_days: Mapped[int | None] = mapped_column(Integer)
    approved_by: Mapped[UUID]
    audit_id: Mapped[UUID]
    audit_action: Mapped[str] = mapped_column(String(64), server_default=IDENTITY_APPROVAL_ACTION)
    audit_resource_type: Mapped[str] = mapped_column(
        String(48), server_default=IDENTITY_APPROVAL_RESOURCE
    )
    review_sha256: Mapped[str] = mapped_column(String(64))
    age_basis_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    review_after: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    approved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))

    @property
    def identity_id(self) -> UUID:
        identifier = self.device_id or self.source_session_id
        assert identifier is not None
        return identifier

    @property
    def retention_days(self) -> int:
        days = self.archived_device_days or self.completed_source_identity_days
        assert days is not None
        return days


class DeviceErasure(Base):
    """Retained receipt for an archived device whose display content was cleared."""

    __tablename__ = "retention_device_erasures"
    __table_args__ = (
        UniqueConstraint("tenant_id", "device_id", name="uq_device_erasure_once"),
        UniqueConstraint("tenant_id", "id", "device_id", name="uq_device_erasure_target"),
        ForeignKeyConstraint(
            ["tenant_id", "approval_id", "device_id"],
            [
                "retention_identity_approvals.tenant_id",
                "retention_identity_approvals.id",
                "retention_identity_approvals.device_id",
            ],
            name="fk_device_erasure_approval",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "device_id", "id"],
            ["devices.tenant_id", "devices.id", "devices.erasure_id"],
            name="fk_device_erasure_header",
            ondelete="RESTRICT",
            deferrable=True,
            initially="DEFERRED",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "audit_id", "actor_id", "audit_resource_type", "id", "audit_action"],
            [
                "audit_events.tenant_id",
                "audit_events.id",
                "audit_events.user_actor_id",
                "audit_events.resource_type",
                "audit_events.resource_id",
                "audit_events.action",
            ],
            name="fk_device_erasure_audit",
            ondelete="RESTRICT",
        ),
        CheckConstraint(
            "plan_sha256 ~ '^[0-9a-f]{64}$' AND device_sha256 ~ '^[0-9a-f]{64}$'",
            name="digests",
        ),
        CheckConstraint("isfinite(erased_at)", name="clock"),
        CheckConstraint(
            f"audit_action = '{DEVICE_ERASURE_ACTION}' "
            f"AND audit_resource_type = '{DEVICE_ERASURE_RESOURCE}'",
            name="audit_binding",
        ),
    )
    tenant_id: Mapped[UUID] = mapped_column(primary_key=True)
    id: Mapped[UUID] = mapped_column(primary_key=True)
    approval_id: Mapped[UUID]
    device_id: Mapped[UUID]
    actor_id: Mapped[UUID]
    audit_id: Mapped[UUID]
    audit_action: Mapped[str] = mapped_column(String(64), server_default=DEVICE_ERASURE_ACTION)
    audit_resource_type: Mapped[str] = mapped_column(
        String(48), server_default=DEVICE_ERASURE_RESOURCE
    )
    erased_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    plan_sha256: Mapped[str] = mapped_column(String(64))
    device_sha256: Mapped[str] = mapped_column(String(64))


class ConfigurationRetentionApproval(Base):
    __tablename__ = "retention_configuration_approvals"
    __table_args__ = (
        UniqueConstraint(
            "tenant_id", "id", "baseline_revision_id", name="uq_config_approval_baseline_target"
        ),
        UniqueConstraint(
            "tenant_id", "id", "mapping_revision_id", name="uq_config_approval_mapping_target"
        ),
        ForeignKeyConstraint(
            ["tenant_id", "baseline_revision_id", "parent_id"],
            [
                "baseline_revisions.tenant_id",
                "baseline_revisions.id",
                "baseline_revisions.baseline_id",
            ],
            name="fk_config_approval_baseline_revision",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "mapping_revision_id", "parent_id"],
            ["mapping_revisions.tenant_id", "mapping_revisions.id", "mapping_revisions.mapping_id"],
            name="fk_config_approval_mapping_revision",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "policy_version", "retention_days"],
            [
                "retention_policy_revisions.tenant_id",
                "retention_policy_revisions.version",
                "retention_policy_revisions.configuration_revision_days",
            ],
            name="fk_config_approval_policy",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "approved_by"],
            ["users.tenant_id", "users.id"],
            name="fk_config_approval_actor",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "audit_id", "approved_by", "audit_resource_type", "id", "audit_action"],
            [
                "audit_events.tenant_id",
                "audit_events.id",
                "audit_events.user_actor_id",
                "audit_events.resource_type",
                "audit_events.resource_id",
                "audit_events.action",
            ],
            name="fk_config_approval_audit",
            ondelete="RESTRICT",
        ),
        CheckConstraint(
            "(kind = 'baseline' AND baseline_revision_id IS NOT NULL "
            "AND mapping_revision_id IS NULL) OR "
            "(kind = 'mapping' AND mapping_revision_id IS NOT NULL "
            "AND baseline_revision_id IS NULL)",
            name="revision_kind",
        ),
        CheckConstraint(
            f"audit_action = '{CONFIGURATION_APPROVAL_ACTION}' "
            f"AND audit_resource_type = '{CONFIGURATION_APPROVAL_RESOURCE}'",
            name="audit_binding",
        ),
        CheckConstraint(
            "review_sha256 ~ '^[0-9a-f]{64}$' AND published_version >= 2", name="review"
        ),
        CheckConstraint(
            "retention_days BETWEEN 1 AND 3650 "
            "AND review_after = age_basis_at + retention_days * INTERVAL '24 hours' "
            "AND approved_at >= review_after "
            "AND isfinite(age_basis_at) AND isfinite(review_after) AND isfinite(approved_at)",
            name="review_clock",
        ),
        Index(
            "uq_config_approval_baseline_review",
            "tenant_id",
            "baseline_revision_id",
            "review_sha256",
            unique=True,
            postgresql_where=text("baseline_revision_id IS NOT NULL"),
        ),
        Index(
            "uq_config_approval_mapping_review",
            "tenant_id",
            "mapping_revision_id",
            "review_sha256",
            unique=True,
            postgresql_where=text("mapping_revision_id IS NOT NULL"),
        ),
    )

    tenant_id: Mapped[UUID] = mapped_column(primary_key=True)
    id: Mapped[UUID] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(String(8))
    parent_id: Mapped[UUID]
    baseline_revision_id: Mapped[UUID | None]
    mapping_revision_id: Mapped[UUID | None]
    published_version: Mapped[int] = mapped_column(Integer)
    policy_version: Mapped[int] = mapped_column(Integer)
    retention_days: Mapped[int] = mapped_column(Integer)
    approved_by: Mapped[UUID]
    audit_id: Mapped[UUID]
    audit_action: Mapped[str] = mapped_column(
        String(64), server_default=CONFIGURATION_APPROVAL_ACTION
    )
    audit_resource_type: Mapped[str] = mapped_column(
        String(48), server_default=CONFIGURATION_APPROVAL_RESOURCE
    )
    review_sha256: Mapped[str] = mapped_column(String(64))
    age_basis_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    review_after: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    approved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))

    @property
    def revision_id(self) -> UUID:
        identifier = self.baseline_revision_id or self.mapping_revision_id
        assert identifier is not None
        return identifier


class ConfigurationErasure(Base):
    __tablename__ = "retention_configuration_erasures"
    __table_args__ = (
        UniqueConstraint(
            "tenant_id", "id", "baseline_revision_id", name="uq_config_erasure_baseline_target"
        ),
        ForeignKeyConstraint(
            ["tenant_id", "approval_id", "baseline_revision_id"],
            [
                "retention_configuration_approvals.tenant_id",
                "retention_configuration_approvals.id",
                "retention_configuration_approvals.baseline_revision_id",
            ],
            name="fk_config_erasure_baseline_approval",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "baseline_revision_id", "id"],
            [
                "baseline_revisions.tenant_id",
                "baseline_revisions.id",
                "baseline_revisions.erasure_id",
            ],
            name="fk_config_erasure_baseline_header",
            ondelete="RESTRICT",
            deferrable=True,
            initially="DEFERRED",
        ),
        UniqueConstraint(
            "tenant_id", "id", "mapping_revision_id", name="uq_config_erasure_mapping_target"
        ),
        ForeignKeyConstraint(
            ["tenant_id", "approval_id", "mapping_revision_id"],
            [
                "retention_configuration_approvals.tenant_id",
                "retention_configuration_approvals.id",
                "retention_configuration_approvals.mapping_revision_id",
            ],
            name="fk_config_erasure_mapping_approval",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "mapping_revision_id", "id"],
            ["mapping_revisions.tenant_id", "mapping_revisions.id", "mapping_revisions.erasure_id"],
            name="fk_config_erasure_mapping_header",
            ondelete="RESTRICT",
            deferrable=True,
            initially="DEFERRED",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "audit_id", "actor_id", "audit_resource_type", "id", "audit_action"],
            [
                "audit_events.tenant_id",
                "audit_events.id",
                "audit_events.user_actor_id",
                "audit_events.resource_type",
                "audit_events.resource_id",
                "audit_events.action",
            ],
            name="fk_config_erasure_audit",
            ondelete="RESTRICT",
        ),
        CheckConstraint(
            "(baseline_revision_id IS NULL) <> (mapping_revision_id IS NULL)", name="typed_revision"
        ),
        CheckConstraint(
            "plan_sha256 ~ '^[0-9a-f]{64}$' AND publication_sha256 ~ '^[0-9a-f]{64}$'",
            name="digests",
        ),
        CheckConstraint(
            "isfinite(erased_at) AND ((selection_start IS NULL AND selection_until IS NULL) OR "
            "(selection_start IS NOT NULL AND selection_until IS NOT NULL AND "
            "isfinite(selection_start) AND isfinite(selection_until) AND "
            "selection_start < selection_until AND selection_until <= erased_at))",
            name="window",
        ),
        CheckConstraint(
            "removed_peer_rows BETWEEN 0 AND 100 AND removed_service_rows BETWEEN 0 AND 100 "
            "AND (mapping_revision_id IS NULL OR "
            "(removed_peer_rows = 0 AND removed_service_rows = 0))",
            name="counts",
        ),
        CheckConstraint(
            f"audit_action = '{CONFIGURATION_ERASURE_ACTION}' "
            f"AND audit_resource_type = '{CONFIGURATION_ERASURE_RESOURCE}'",
            name="audit_binding",
        ),
        Index(
            "ix_config_erasure_selection_window",
            "tenant_id",
            "selection_until",
            postgresql_where=text("selection_start IS NOT NULL"),
        ),
    )

    tenant_id: Mapped[UUID] = mapped_column(primary_key=True)
    id: Mapped[UUID] = mapped_column(primary_key=True)
    approval_id: Mapped[UUID]
    baseline_revision_id: Mapped[UUID | None]
    mapping_revision_id: Mapped[UUID | None]
    actor_id: Mapped[UUID]
    audit_id: Mapped[UUID]
    audit_action: Mapped[str] = mapped_column(
        String(64), server_default=CONFIGURATION_ERASURE_ACTION
    )
    audit_resource_type: Mapped[str] = mapped_column(
        String(48), server_default=CONFIGURATION_ERASURE_RESOURCE
    )
    erased_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    selection_start: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    selection_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    plan_sha256: Mapped[str] = mapped_column(String(64))
    publication_sha256: Mapped[str] = mapped_column(String(64))
    removed_peer_rows: Mapped[int]
    removed_service_rows: Mapped[int]


class PositiveEvidenceExpiry(Base):
    __tablename__ = "positive_evidence_expiries"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "approved_by"],
            ["users.tenant_id", "users.id"],
            name="fk_positive_expiry_actor",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "audit_id", "approved_by", "audit_resource_type", "id", "audit_action"],
            [
                "audit_events.tenant_id",
                "audit_events.id",
                "audit_events.user_actor_id",
                "audit_events.resource_type",
                "audit_events.resource_id",
                "audit_events.action",
            ],
            name="fk_positive_expiry_audit",
            ondelete="RESTRICT",
        ),
        *(
            ForeignKeyConstraint(
                ["tenant_id", "policy_version", column],
                [
                    "retention_policy_revisions.tenant_id",
                    "retention_policy_revisions.version",
                    f"retention_policy_revisions.{policy}",
                ],
                name=name,
                ondelete="RESTRICT",
            )
            for column, policy, name in (
                ("positive_days", "positive_evidence_days", "fk_positive_expiry_policy"),
                ("dns_days", "dns_observation_days", "fk_positive_expiry_dns_policy"),
                ("identity_days", "passive_identity_days", "fk_positive_expiry_identity_policy"),
            )
        ),
        ForeignKeyConstraint(
            ["tenant_id", "review_incident_id"],
            ["signal_incidents.tenant_id", "signal_incidents.id"],
            name="fk_positive_expiry_review_incident",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "id", "review_source_id"],
            [
                "positive_evidence_expiry_sources.tenant_id",
                "positive_evidence_expiry_sources.expiry_id",
                "positive_evidence_expiry_sources.source_session_id",
            ],
            name="fk_positive_expiry_review_source",
            deferrable=True,
            initially="DEFERRED",
            use_alter=True,
            ondelete="RESTRICT",
        ),
        CheckConstraint(
            f"audit_action = '{POSITIVE_EXPIRY_ACTION}' "
            f"AND audit_resource_type = '{POSITIVE_EXPIRY_RESOURCE}'",
            name="approval_audit_type",
        ),
        CheckConstraint(
            "component_sha256 ~ '^[0-9a-f]{64}$'",
            name="component_digest",
        ),
        CheckConstraint(
            "retention_days BETWEEN 1 AND 3650 "
            "AND eligible_at = age_basis_at + retention_days * INTERVAL '24 hours' "
            "AND approved_at >= eligible_at "
            "AND isfinite(age_basis_at) AND isfinite(eligible_at) AND isfinite(approved_at)",
            name="approval_clock",
        ),
        CheckConstraint(
            "(review_kind = 'network' AND source_count BETWEEN 1 AND 10000 "
            "AND case_count BETWEEN 1 AND alert_count AND alert_count BETWEEN 1 AND 10000 "
            "AND source_count + case_count + alert_count <= 10000) OR "
            "(review_kind = 'signal' AND source_count = 0 AND case_count = 1 "
            "AND alert_count BETWEEN 1 AND 10000 "
            "AND case_count + alert_count + observation_count <= 10000)",
            name="review_counts",
        ),
        CheckConstraint(
            "(review_kind = 'network' AND review_family IS NULL AND review_source_id IS NOT NULL "
            "AND review_incident_id IS NULL AND observation_count = 0) OR "
            "(review_kind = 'signal' AND review_family IN ('dns','identity') "
            "AND review_source_id IS NULL AND review_incident_id IS NOT NULL "
            "AND observation_count BETWEEN 1 AND 10000)",
            name="review_shape",
        ),
    )
    tenant_id: Mapped[UUID] = mapped_column(primary_key=True)
    id: Mapped[UUID] = mapped_column(primary_key=True)
    review_source_id: Mapped[UUID | None]
    review_kind: Mapped[str] = mapped_column(String(8), server_default="network")
    review_family: Mapped[str | None] = mapped_column(String(16))
    review_incident_id: Mapped[UUID | None]
    observation_count: Mapped[int] = mapped_column(Integer, server_default="0")
    policy_version: Mapped[int] = mapped_column(Integer)
    retention_days: Mapped[int] = mapped_column(Integer)
    positive_days: Mapped[int | None] = mapped_column(
        Integer,
        Computed("CASE WHEN review_kind = 'network' THEN retention_days END", persisted=True),
    )
    dns_days: Mapped[int | None] = mapped_column(
        Integer, Computed("CASE WHEN review_family = 'dns' THEN retention_days END", persisted=True)
    )
    identity_days: Mapped[int | None] = mapped_column(
        Integer,
        Computed("CASE WHEN review_family = 'identity' THEN retention_days END", persisted=True),
    )
    approved_by: Mapped[UUID]
    audit_id: Mapped[UUID]
    audit_action: Mapped[str] = mapped_column(String(64), server_default=POSITIVE_EXPIRY_ACTION)
    audit_resource_type: Mapped[str] = mapped_column(
        String(48), server_default=POSITIVE_EXPIRY_RESOURCE
    )
    component_sha256: Mapped[str] = mapped_column(String(64))
    age_basis_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    eligible_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    approved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    source_count: Mapped[int] = mapped_column(Integer)
    case_count: Mapped[int] = mapped_column(Integer)
    alert_count: Mapped[int] = mapped_column(Integer)


class PositiveEvidenceExpirySource(Base):
    __tablename__ = "positive_evidence_expiry_sources"
    __table_args__ = (
        UniqueConstraint(
            "tenant_id", "expiry_id", "source_session_id", name="uq_positive_expiry_source"
        ),
        ForeignKeyConstraint(
            ["tenant_id", "expiry_id"],
            ["positive_evidence_expiries.tenant_id", "positive_evidence_expiries.id"],
            name="fk_positive_expiry_source_operation",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "completion_id", "source_session_id"],
            [
                "source_completions.tenant_id",
                "source_completions.id",
                "source_completions.source_session_id",
            ],
            name="fk_positive_expiry_source_completion",
            ondelete="RESTRICT",
        ),
    )
    tenant_id: Mapped[UUID] = mapped_column(primary_key=True)
    source_session_id: Mapped[UUID] = mapped_column(primary_key=True)
    expiry_id: Mapped[UUID]
    completion_id: Mapped[UUID]


class PositiveEvidenceExpiryCase(Base):
    __tablename__ = "positive_evidence_expiry_cases"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "expiry_id"],
            ["positive_evidence_expiries.tenant_id", "positive_evidence_expiries.id"],
            name="fk_positive_expiry_case_operation",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "kind", "incident_id"],
            [
                "investigation_retirements.tenant_id",
                "investigation_retirements.kind",
                "investigation_retirements.incident_id",
            ],
            name="fk_positive_expiry_case_retirement",
            ondelete="RESTRICT",
        ),
        UniqueConstraint(
            "tenant_id", "incident_id", "expiry_id", name="uq_positive_expiry_case_group"
        ),
        CheckConstraint("kind IN ('network','signal')", name="known_kind"),
        Index("ix_positive_expiry_cases_operation", "tenant_id", "expiry_id", "incident_id"),
    )
    tenant_id: Mapped[UUID] = mapped_column(primary_key=True)
    incident_id: Mapped[UUID] = mapped_column(primary_key=True)
    expiry_id: Mapped[UUID]
    kind: Mapped[str] = mapped_column(String(8), server_default="network")


class PositiveEvidenceExpiryObservation(Base):
    """Typed fence for one erasable observation or evaluation; a tombstone after erasure."""

    __tablename__ = "positive_evidence_expiry_observations"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "expiry_id"],
            ["positive_evidence_expiries.tenant_id", "positive_evidence_expiries.id"],
            name="fk_positive_expiry_fence_operation",
            ondelete="RESTRICT",
        ),
        CheckConstraint(
            "(evidence_kind = 'dns_observation' AND identity_observation_id IS NULL) OR "
            "(evidence_kind = 'identity_evaluation' AND identity_observation_id IS NOT NULL)",
            name="typed_ref",
        ),
        Index("ix_positive_expiry_fences_operation", "tenant_id", "expiry_id"),
    )
    tenant_id: Mapped[UUID] = mapped_column(primary_key=True)
    evidence_kind: Mapped[str] = mapped_column(String(24), primary_key=True)
    evidence_ref_id: Mapped[UUID] = mapped_column(primary_key=True)
    expiry_id: Mapped[UUID]
    identity_observation_id: Mapped[UUID | None]


class PositiveEvidenceErasure(Base):
    __tablename__ = "positive_evidence_erasure_runs"
    __table_args__ = (
        UniqueConstraint("tenant_id", "expiry_id", name="uq_positive_erasure_expiry"),
        ForeignKeyConstraint(
            ["tenant_id", "expiry_id"],
            ["positive_evidence_expiries.tenant_id", "positive_evidence_expiries.id"],
            name="fk_positive_erasure_expiry",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "authorized_by"],
            ["users.tenant_id", "users.id"],
            name="fk_positive_erasure_actor",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "audit_id", "authorized_by", "audit_resource_type", "id", "audit_action"],
            [
                "audit_events.tenant_id",
                "audit_events.id",
                "audit_events.user_actor_id",
                "audit_events.resource_type",
                "audit_events.resource_id",
                "audit_events.action",
            ],
            name="fk_positive_erasure_audit",
            ondelete="RESTRICT",
        ),
        CheckConstraint(
            f"audit_action = '{POSITIVE_ERASURE_ACTION}' "
            f"AND audit_resource_type = '{POSITIVE_ERASURE_RESOURCE}'",
            name="audit_type",
        ),
        CheckConstraint(
            "plan_sha256 ~ '^[0-9a-f]{64}$' AND retained_sha256 ~ '^[0-9a-f]{64}$'",
            name="plan_digests",
        ),
        CheckConstraint("isfinite(authorized_at)", name="clock"),
        CheckConstraint(
            "CASE WHEN jsonb_typeof(phase_manifest) = 'array' "
            "THEN jsonb_array_length(phase_manifest) BETWEEN 1 AND 12 ELSE false END "
            "AND octet_length(phase_manifest::text) <= 4096",
            name="phase_shape",
        ),
    )
    tenant_id: Mapped[UUID] = mapped_column(primary_key=True)
    id: Mapped[UUID] = mapped_column(primary_key=True)
    expiry_id: Mapped[UUID]
    authorized_by: Mapped[UUID]
    authorized_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    audit_id: Mapped[UUID]
    audit_action: Mapped[str] = mapped_column(String(64), server_default=POSITIVE_ERASURE_ACTION)
    audit_resource_type: Mapped[str] = mapped_column(
        String(48), server_default=POSITIVE_ERASURE_RESOURCE
    )
    plan_sha256: Mapped[str] = mapped_column(String(64))
    retained_sha256: Mapped[str] = mapped_column(String(64))
    phase_manifest: Mapped[list[dict[str, object]]] = mapped_column(JSONB)


class PositiveErasureChunk(Base):
    __tablename__ = "positive_erasure_chunks"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "erasure_id"],
            ["positive_evidence_erasure_runs.tenant_id", "positive_evidence_erasure_runs.id"],
            name="fk_positive_chunk_authorization",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "audit_id"],
            ["audit_events.tenant_id", "audit_events.id"],
            name="fk_positive_chunk_audit",
            ondelete="RESTRICT",
        ),
        UniqueConstraint("tenant_id", "audit_id", name="uq_positive_chunk_audit"),
        CheckConstraint(
            "step > 0 AND phase BETWEEN 0 AND 11 AND removed_rows BETWEEN 0 AND 500 "
            "AND prefix_rows >= removed_rows",
            name="progress_shape",
        ),
        CheckConstraint("prefix_sha256 ~ '^[0-9a-f]{64}$'", name="prefix_digest"),
        CheckConstraint(
            "(step = 1) = (initial_seal IS NOT NULL) "
            "AND (initial_seal IS NULL OR (jsonb_typeof(initial_seal) = 'object' "
            "AND octet_length(initial_seal::text) <= 2097152))",
            name="initial_seal",
        ),
    )
    tenant_id: Mapped[UUID] = mapped_column(primary_key=True)
    erasure_id: Mapped[UUID] = mapped_column(primary_key=True)
    step: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    phase: Mapped[int] = mapped_column(Integer)
    removed_rows: Mapped[int] = mapped_column(Integer)
    prefix_rows: Mapped[int] = mapped_column(BigInteger)
    prefix_sha256: Mapped[str] = mapped_column(String(64))
    finished_phase: Mapped[bool] = mapped_column(Boolean)
    initial_seal: Mapped[dict[str, object] | None] = mapped_column(JSONB(none_as_null=True))
    audit_id: Mapped[UUID]


class RetentionRun(LeaseFields, Base):
    __tablename__ = "retention_runs"
    __table_args__ = (
        UniqueConstraint("tenant_id", "source_session_id", name="uq_retention_run_source"),
        ForeignKeyConstraint(
            ["tenant_id", "source_session_id"],
            ["source_sessions.tenant_id", "source_sessions.id"],
            name="fk_retention_run_source",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "completion_id", "source_session_id"],
            [
                "source_completions.tenant_id",
                "source_completions.id",
                "source_completions.source_session_id",
            ],
            name="fk_retention_run_completion",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "policy_version", "retention_days"],
            [
                "retention_policy_revisions.tenant_id",
                "retention_policy_revisions.version",
                "retention_policy_revisions.completed_source_days",
            ],
            name="fk_retention_run_policy_duration",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "approved_by"],
            ["users.tenant_id", "users.id"],
            name="fk_retention_run_actor",
            ondelete="RESTRICT",
        ),
        CheckConstraint("version >= 1", name="version_positive"),
        CheckConstraint("retention_days BETWEEN 1 AND 3650", name="duration"),
        CheckConstraint(
            "eligible_after = source_ready_at + retention_days * INTERVAL '24 hours' "
            "AND fenced_at >= eligible_after",
            name="expiry_clock",
        ),
        CheckConstraint("available_at >= fenced_at", name="availability_clock"),
        CheckConstraint("finished_at IS NULL OR finished_at >= fenced_at", name="finish_clock"),
        CheckConstraint("phase BETWEEN 0 AND 9 AND (state = 'done') = (phase = 9)", name="phase"),
        *lease_checks("done"),
        *(
            CheckConstraint(f"{name} >= 0", name=f"{name}_nonnegative")
            for name in (
                "anchors_removed",
                "evaluations_removed",
                "tasks_removed",
                "results_removed",
                "admissions_removed",
                "candidates_removed",
                "jobs_removed",
                "batches_removed",
                "events_removed",
            )
        ),
        Index("ix_retention_runs_ready", "tenant_id", "state", "available_at", "fenced_at", "id"),
    )
    tenant_id: Mapped[UUID] = mapped_column(primary_key=True)
    id: Mapped[UUID] = mapped_column(primary_key=True)
    version: Mapped[int] = mapped_column(BigInteger, default=1, server_default=text("1"))
    source_session_id: Mapped[UUID]
    completion_id: Mapped[UUID]
    policy_version: Mapped[int] = mapped_column(Integer)
    retention_days: Mapped[int] = mapped_column(Integer)
    approved_by: Mapped[UUID]
    source_ready_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    eligible_after: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    fenced_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    state: Mapped[str] = mapped_column(String(16), default="pending", server_default="pending")
    phase: Mapped[int] = mapped_column(Integer, default=0, server_default=text("0"))
    anchors_removed: Mapped[int] = mapped_column(BigInteger, default=0, server_default=text("0"))
    evaluations_removed: Mapped[int] = mapped_column(
        BigInteger, default=0, server_default=text("0")
    )
    tasks_removed: Mapped[int] = mapped_column(BigInteger, default=0, server_default=text("0"))
    results_removed: Mapped[int] = mapped_column(BigInteger, default=0, server_default=text("0"))
    admissions_removed: Mapped[int] = mapped_column(BigInteger, default=0, server_default=text("0"))
    candidates_removed: Mapped[int] = mapped_column(BigInteger, default=0, server_default=text("0"))
    jobs_removed: Mapped[int] = mapped_column(BigInteger, default=0, server_default=text("0"))
    batches_removed: Mapped[int] = mapped_column(BigInteger, default=0, server_default=text("0"))
    events_removed: Mapped[int] = mapped_column(BigInteger, default=0, server_default=text("0"))


class SessionRetentionRun(Base):
    __tablename__ = "session_retention_runs"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "policy_version", "retention_days"],
            [
                "retention_policy_revisions.tenant_id",
                "retention_policy_revisions.version",
                "retention_policy_revisions.expired_session_days",
            ],
            name="fk_session_retention_policy",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "approved_by"],
            ["users.tenant_id", "users.id"],
            name="fk_session_retention_actor",
            ondelete="RESTRICT",
        ),
        CheckConstraint("sessions_removed BETWEEN 0 AND 100", name="batch_size"),
        CheckConstraint(
            "cutoff_at = executed_at - retention_days * INTERVAL '24 hours'",
            name="cutoff_clock",
        ),
    )

    tenant_id: Mapped[UUID] = mapped_column(primary_key=True)
    id: Mapped[UUID] = mapped_column(primary_key=True)
    policy_version: Mapped[int]
    retention_days: Mapped[int]
    approved_by: Mapped[UUID]
    executed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    cutoff_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    sessions_removed: Mapped[int]


class CredentialRetentionRun(Base):
    __tablename__ = "credential_retention_runs"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "policy_version", "retention_days"],
            [
                "retention_policy_revisions.tenant_id",
                "retention_policy_revisions.version",
                "retention_policy_revisions.revoked_credential_days",
            ],
            name="fk_credential_retention_policy",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "approved_by"],
            ["users.tenant_id", "users.id"],
            name="fk_credential_retention_actor",
            ondelete="RESTRICT",
        ),
        CheckConstraint("proofs_erased BETWEEN 0 AND 100", name="batch_size"),
        CheckConstraint(
            "cutoff_at = executed_at - retention_days * INTERVAL '24 hours'",
            name="cutoff_clock",
        ),
    )
    tenant_id: Mapped[UUID] = mapped_column(primary_key=True)
    id: Mapped[UUID] = mapped_column(primary_key=True)
    policy_version: Mapped[int]
    retention_days: Mapped[int]
    approved_by: Mapped[UUID]
    executed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    cutoff_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    proofs_erased: Mapped[int]


class HeartbeatRetentionRun(Base):
    __tablename__ = "heartbeat_retention_runs"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "policy_version", "retention_days"],
            [
                "retention_policy_revisions.tenant_id",
                "retention_policy_revisions.version",
                "retention_policy_revisions.heartbeat_diagnostics_days",
            ],
            name="fk_heartbeat_retention_policy",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "approved_by"],
            ["users.tenant_id", "users.id"],
            name="fk_heartbeat_retention_actor",
            ondelete="RESTRICT",
        ),
        CheckConstraint("diagnostics_erased BETWEEN 0 AND 100", name="batch_size"),
        CheckConstraint(
            "cutoff_at = executed_at - retention_days * INTERVAL '24 hours'",
            name="cutoff_clock",
        ),
    )
    tenant_id: Mapped[UUID] = mapped_column(primary_key=True)
    id: Mapped[UUID] = mapped_column(primary_key=True)
    policy_version: Mapped[int]
    retention_days: Mapped[int]
    approved_by: Mapped[UUID]
    executed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    cutoff_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    diagnostics_erased: Mapped[int]


def _run_constraints(short: str, column: str) -> tuple[object, ...]:
    return (
        ForeignKeyConstraint(
            ["tenant_id", "policy_version", "retention_days"],
            [
                "retention_policy_revisions.tenant_id",
                "retention_policy_revisions.version",
                f"retention_policy_revisions.{column}",
            ],
            name=f"fk_{short}_retention_policy",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "approved_by"],
            ["users.tenant_id", "users.id"],
            name=f"fk_{short}_retention_actor",
            ondelete="RESTRICT",
        ),
        CheckConstraint("observations_erased BETWEEN 0 AND 100", name="batch_size"),
        CheckConstraint(
            "cutoff_at = executed_at - retention_days * INTERVAL '24 hours'", name="cutoff_clock"
        ),
    )


class DnsRetentionRun(Base):
    """Receipt for one approved removal of non-positive DNS observations."""

    __tablename__ = "dns_retention_runs"
    __table_args__ = _run_constraints("dns", "dns_observation_days")
    tenant_id: Mapped[UUID] = mapped_column(primary_key=True)
    id: Mapped[UUID] = mapped_column(primary_key=True)
    policy_version: Mapped[int]
    retention_days: Mapped[int]
    approved_by: Mapped[UUID]
    executed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    cutoff_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    observations_erased: Mapped[int]


class IdentityRetentionRun(Base):
    """Receipt for one approved removal of non-positive passive-identity observations."""

    __tablename__ = "identity_retention_runs"
    __table_args__ = _run_constraints("identity", "passive_identity_days")
    tenant_id: Mapped[UUID] = mapped_column(primary_key=True)
    id: Mapped[UUID] = mapped_column(primary_key=True)
    policy_version: Mapped[int]
    retention_days: Mapped[int]
    approved_by: Mapped[UUID]
    executed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    cutoff_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    observations_erased: Mapped[int]
