"""Bounded historical resolution; ambiguity is evidence, never a guessed device."""

from dataclasses import dataclass
from datetime import datetime
from ipaddress import IPv4Address, IPv6Address
from typing import Literal
from uuid import UUID

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from mediguard_api.errors import ApiError
from mediguard_api.inventory.models import Device, DeviceMapping, MappingRevision, MappingState
from mediguard_api.tenancy.repository import TenantScope


@dataclass(frozen=True)
class IdentityResolution:
    status: Literal["resolved", "unknown", "ambiguous"]
    device_id: UUID | None = None
    mapping_revision_id: UUID | None = None
    identity_method: Literal["static_ip", "unresolved"] = "unresolved"
    identity_confidence: Literal["high", "medium", "low", "unknown"] = "unknown"
    candidate_parents: tuple[tuple[UUID, UUID], ...] = ()
    candidate_count_lower_bound: int = 0
    candidates_truncated: bool = False

    @property
    def candidate_revision_ids(self) -> tuple[UUID, ...]:
        return tuple(revision for revision, _ in self.candidate_parents)


def resolve_static_identity(
    session: Session,
    scope: TenantScope,
    capture_segment_id: UUID,
    address: IPv4Address | IPv6Address,
    observed_at: datetime,
) -> IdentityResolution:
    if observed_at.tzinfo is None or observed_at.utcoffset() is None:
        raise ValueError("Source time must be timezone-aware")
    if getattr(address, "scope_id", None):
        raise ValueError("IPv6 zones are not supported")
    ranked = (
        select(
            MappingRevision.id,
            func.row_number()
            .over(
                partition_by=MappingRevision.mapping_id,
                order_by=MappingRevision.version.desc(),
            )
            .label("rank"),
        )
        .join(
            DeviceMapping,
            (DeviceMapping.id == MappingRevision.mapping_id)
            & (DeviceMapping.tenant_id == scope.tenant_id),
        )
        .where(
            MappingRevision.tenant_id == scope.tenant_id,
            DeviceMapping.capture_segment_id == capture_segment_id,
            MappingRevision.effective_from <= observed_at,
        )
        .subquery()
    )
    # State/address/end apply AFTER rank=1 so an old revision cannot reappear.
    matches = list(
        session.execute(
            select(MappingRevision, DeviceMapping.device_id)
            .join(ranked, ranked.c.id == MappingRevision.id)
            .join(
                DeviceMapping,
                (DeviceMapping.id == MappingRevision.mapping_id)
                & (DeviceMapping.tenant_id == scope.tenant_id),
            )
            .join(
                Device,
                (Device.id == DeviceMapping.device_id) & (Device.tenant_id == scope.tenant_id),
            )
            .where(
                MappingRevision.tenant_id == scope.tenant_id,
                ranked.c.rank == 1,
                MappingRevision.state == MappingState.ACTIVE,
                MappingRevision.address == address,
                DeviceMapping.capture_segment_id == capture_segment_id,
                or_(
                    MappingRevision.effective_until.is_(None),
                    MappingRevision.effective_until > observed_at,
                ),
                or_(Device.archived_at.is_(None), Device.archived_at > observed_at),
            )
            .order_by(MappingRevision.id)
            .limit(101)
        )
    )
    if not matches:
        return IdentityResolution("unknown")
    candidates = tuple((revision.id, revision.mapping_id) for revision, _ in matches[:100])
    if len(matches) > 1:
        return IdentityResolution(
            "ambiguous",
            candidate_parents=candidates,
            candidate_count_lower_bound=len(matches),
            candidates_truncated=len(matches) > 100,
        )
    revision, device_id = matches[0]
    if revision.identity_confidence is None:
        raise ApiError(
            503, "configuration_review_unavailable", "Configuration history is unavailable"
        )
    return IdentityResolution(
        "resolved",
        device_id,
        revision.id,
        "static_ip",
        revision.identity_confidence.value,
        candidates,
        1,
    )
