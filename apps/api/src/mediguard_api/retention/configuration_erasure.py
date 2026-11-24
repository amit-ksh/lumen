"""Preview and commit bounded erasure of an approved historical revision."""

from datetime import datetime
from hmac import compare_digest
from typing import Literal
from uuid import UUID

from pydantic import Field, field_validator
from sqlalchemy import delete, text, update
from sqlalchemy.orm import Session

from mediguard_api.audit.service import (
    CONFIGURATION_ERASURE_ACTION,
    CONFIGURATION_ERASURE_RESOURCE,
    AuditActor,
    append_audit,
)
from mediguard_api.auth.dependencies import AuthContext, require_admin
from mediguard_api.auth.schemas import RequestContract
from mediguard_api.auth.session_service import lock_tenant
from mediguard_api.baselines.models import (
    BaselineDomain,
    BaselinePeer,
    BaselineRevision,
    BaselineService,
)
from mediguard_api.baselines.schemas import RevisionView as BaselineRevisionView
from mediguard_api.errors import ApiError
from mediguard_api.inventory.models import MappingRevision
from mediguard_api.retention.configuration import (
    ConfigurationKind,
    ConfigurationReview,
    SelectionWindow,
    configuration_fingerprint,
    read_publication,
    review,
)
from mediguard_api.retention.configuration_approval import (
    ConfigurationApprovalReceipt,
    Hash,
    receipt,
)
from mediguard_api.retention.configuration_erasure_receipt import (
    ConfigurationErasureReceipt,
    Publication,
    audit_metadata,
    find_audit,
    header_facts,
    unavailable,
    verified_erasure,
)
from mediguard_api.retention.eligibility import server_time
from mediguard_api.retention.models import ConfigurationErasure
from mediguard_api.retention.schemas import RetentionView


class ConfigurationErasurePlan(RetentionView):
    approval_id: UUID
    tenant_id: UUID
    kind: ConfigurationKind
    revision_id: UUID
    parent_id: UUID
    revision_version: int = Field(ge=1, le=2**31 - 1)
    policy_version: int = Field(ge=1, le=2**31 - 1)
    selection_window: SelectionWindow | None
    peer_rows: int = Field(ge=0, le=100)
    service_rows: int = Field(ge=0, le=100)
    plan_sha256: Hash
    execution_available: bool


class ConfigurationErasureRequest(RequestContract):
    confirm_erasure: Literal[True]
    operation_id: UUID
    plan_sha256: Hash

    @field_validator("confirm_erasure", mode="before")
    @classmethod
    def explicit_erasure(cls, value: object) -> object:
        if value is not True:
            raise ValueError("Configuration erasure requires explicit confirmation")
        return value


def _prepare(
    context: AuthContext, operation_id: UUID, now: datetime
) -> tuple[
    ConfigurationErasurePlan, Publication, ConfigurationApprovalReceipt, ConfigurationReview
]:
    approved = receipt(context, operation_id)
    if now < approved.approved_at:
        raise ApiError(503, "clock_not_ready", "Server clock is not ready")
    reviewed = review(context, approved.kind, approved.revision_id, now=now)
    if reviewed.timing.status != "age_reached" or reviewed.matching_approval_id != approved.id:
        raise ApiError(
            409, "configuration_erasure_review_changed", "The approved configuration review changed"
        )

    publication = read_publication(
        context.session,
        context.identity.scope,
        approved.kind,
        approved.parent_id,
        approved.revision_id,
    )
    peers = len(publication.peers) if isinstance(publication, BaselineRevisionView) else 0
    services = len(publication.services) if isinstance(publication, BaselineRevisionView) else 0
    window = reviewed.selection_window
    if window is not None and window.until is None:
        raise unavailable()
    digest = configuration_fingerprint(
        (
            "configuration-retention-erasure-plan-v1",
            approved.model_dump(mode="python"),
            (window.start, window.until) if window is not None else None,
            publication.model_dump(mode="python"),
        )
    )
    prepared = ConfigurationErasurePlan(
        approval_id=approved.id,
        tenant_id=approved.tenant_id,
        kind=approved.kind,
        revision_id=approved.revision_id,
        parent_id=approved.parent_id,
        revision_version=publication.version,
        policy_version=approved.policy_version,
        selection_window=window,
        peer_rows=peers,
        service_rows=services,
        plan_sha256=digest,
        execution_available=context.runtime.settings.app_env == "test",
    )
    return prepared, publication, approved, reviewed


def plan(context: AuthContext, operation_id: UUID) -> ConfigurationErasurePlan:
    # The browser authorization transaction holds the shared tenant lock.
    prepared, _, _, _ = _prepare(context, operation_id, server_time(context.runtime.clock()))
    return prepared


def _scrub(session: Session, publication: Publication, operation_id: UUID) -> None:
    tenant, revision_id = publication.tenant_id, publication.id
    clearing: dict[str, object] = {"erasure_id": operation_id, "rationale": None}
    if isinstance(publication, BaselineRevisionView):
        for table, entries in (
            (BaselineService, publication.services),
            (BaselinePeer, publication.peers),
            (BaselineDomain, publication.approved_domains),
        ):
            expected = {entry.id for entry in entries}
            if not expected:
                continue
            removed = set(
                session.scalars(
                    delete(table)
                    .where(
                        table.tenant_id == tenant,
                        table.revision_id == revision_id,
                        table.id.in_(expected),
                    )
                    .returning(table.id)
                )
            )
            if removed != expected:
                raise unavailable()
        model: type[BaselineRevision] | type[MappingRevision] = BaselineRevision
        clearing.update(connection_byte_limit=None, peer_count=0, service_count=0, domain_count=0)
    else:
        model = MappingRevision
        clearing.update(address=None, identity_confidence=None)
    changed = session.scalar(
        update(model)
        .where(
            model.tenant_id == tenant,
            model.id == revision_id,
            model.version == publication.version,
            model.erasure_id.is_(None),
        )
        .values(**clearing)
        .returning(model.id)
    )
    if changed != revision_id:
        raise unavailable()


def erasure_receipt(context: AuthContext, operation_id: UUID) -> ConfigurationErasureReceipt:
    require_admin(context)
    session, tenant = context.session, context.identity.scope.tenant_id
    session.execute(text("SET LOCAL transaction_timeout = '10s'"))
    row = session.get(ConfigurationErasure, (tenant, operation_id))
    audit = find_audit(session, tenant, operation_id)
    if row is None:
        if audit is not None:
            raise unavailable()
        raise ApiError(404, "not_found", "Resource not found")
    return verified_erasure(session, row, audit)


def erase(
    context: AuthContext, approval_id: UUID, payload: ConfigurationErasureRequest, request_id: UUID
) -> ConfigurationErasureReceipt:
    require_admin(context)
    # Keep the writer confined to test runtimes until erased-state recovery is covered.
    if context.runtime.settings.app_env != "test":
        raise ApiError(
            403, "configuration_erasure_disabled", "Configuration erasure is unavailable"
        )
    session, scope = context.session, context.identity.scope
    tenant, actor = scope.tenant_id, context.identity.user.id
    session.execute(text("SET LOCAL transaction_timeout = '10s'"))
    lock_tenant(session, scope, write=True)

    previous = session.get(ConfigurationErasure, (tenant, payload.operation_id))
    audit = find_audit(session, tenant, payload.operation_id)
    if previous is not None:
        if (
            previous.approval_id != approval_id
            or previous.actor_id != actor
            or not compare_digest(previous.plan_sha256, payload.plan_sha256)
        ):
            raise ApiError(409, "operation_conflict", "Erasure conflicts with prior intent")
        return verified_erasure(session, previous, audit)
    if audit is not None:
        raise unavailable()

    now = server_time(context.runtime.clock())
    prepared, publication, approved, reviewed = _prepare(context, approval_id, now)
    if not compare_digest(prepared.plan_sha256, payload.plan_sha256):
        raise ApiError(
            409, "configuration_erasure_review_changed", "The configuration erasure plan changed"
        )
    result = ConfigurationErasureReceipt(
        id=payload.operation_id,
        tenant_id=tenant,
        approval_id=approval_id,
        kind=approved.kind,
        parent_id=approved.parent_id,
        revision_id=approved.revision_id,
        revision_version=publication.version,
        actor_id=actor,
        erased_at=now,
        selection_window=prepared.selection_window,
        plan_sha256=prepared.plan_sha256,
        removed_peer_rows=prepared.peer_rows,
        removed_service_rows=prepared.service_rows,
    )
    publication_sha256 = configuration_fingerprint(publication.model_dump(mode="python"))
    metadata = audit_metadata(
        result,
        approved,
        publication_sha256,
        header_facts(publication, reviewed.device_id, reviewed.capture_segment_id),
    )
    audit = append_audit(
        session,
        scope,
        actor=AuditActor(actor_type="user", user_id=actor),
        action=CONFIGURATION_ERASURE_ACTION,
        resource_type=CONFIGURATION_ERASURE_RESOURCE,
        resource_id=result.id,
        request_id=request_id,
        metadata=metadata,
    )
    window = result.selection_window
    row = ConfigurationErasure(
        tenant_id=tenant,
        id=result.id,
        approval_id=approval_id,
        actor_id=actor,
        audit_id=audit.id,
        baseline_revision_id=approved.revision_id if approved.kind == "baseline" else None,
        mapping_revision_id=approved.revision_id if approved.kind == "mapping" else None,
        erased_at=now,
        selection_start=window.start if window is not None else None,
        selection_until=window.until if window is not None else None,
        plan_sha256=prepared.plan_sha256,
        publication_sha256=publication_sha256,
        removed_peer_rows=prepared.peer_rows,
        removed_service_rows=prepared.service_rows,
    )
    session.add(row)
    session.flush()
    _scrub(session, publication, result.id)
    return verified_erasure(session, row, audit)
