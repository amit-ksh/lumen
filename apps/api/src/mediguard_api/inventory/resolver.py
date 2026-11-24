"""Bounded historical resolution; ambiguity is evidence, never a guessed device."""

from dataclasses import dataclass
from datetime import datetime, timedelta
from ipaddress import IPv4Address, IPv6Address
from typing import Literal
from uuid import UUID

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from mediguard_api.errors import ApiError
from mediguard_api.identity.models import (
    DeviceHardwareBinding,
    DeviceHardwareBindingRevision,
    IdentityObservation,
)
from mediguard_api.inventory.models import Device, DeviceMapping, MappingRevision, MappingState
from mediguard_api.tenancy.repository import TenantScope


@dataclass(frozen=True)
class IdentityResolution:
    status: Literal["resolved", "unknown", "ambiguous"]
    device_id: UUID | None = None
    mapping_revision_id: UUID | None = None
    identity_method: Literal["static_ip", "dhcp_lease", "arp_observation", "unresolved"] = (
        "unresolved"
    )
    identity_confidence: Literal["high", "medium", "low", "unknown"] = "unknown"
    candidate_parents: tuple[tuple[UUID, UUID], ...] = ()
    candidate_count_lower_bound: int = 0
    candidates_truncated: bool = False
    binding_revision_id: UUID | None = None
    conflicting_macs: tuple[str, ...] = ()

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


# ARP has no lease: an observation only counts as a current claim for this long (ADR-0048).
ARP_FRESH_SECONDS = 300


def bound_revision(
    session: Session, scope: TenantScope, capture_segment_id: UUID, mac: str, at: datetime
) -> tuple[DeviceHardwareBindingRevision, UUID] | None:
    """The administrator-approved binding revision for this MAC effective at ``at``, if any."""
    binding = session.scalar(
        select(DeviceHardwareBinding).where(
            DeviceHardwareBinding.tenant_id == scope.tenant_id,
            DeviceHardwareBinding.capture_segment_id == capture_segment_id,
            DeviceHardwareBinding.mac == mac,
        )
    )
    if binding is None:
        return None
    # Highest version recorded with effective_from <= at decides; retired or expired means none.
    revision = session.scalar(
        select(DeviceHardwareBindingRevision)
        .where(
            DeviceHardwareBindingRevision.tenant_id == scope.tenant_id,
            DeviceHardwareBindingRevision.binding_id == binding.id,
            DeviceHardwareBindingRevision.effective_from <= at,
        )
        .order_by(DeviceHardwareBindingRevision.version.desc())
        .limit(1)
    )
    if (
        revision is None
        or revision.state != "active"
        or (revision.effective_until is not None and revision.effective_until <= at)
    ):
        return None
    device = session.scalar(
        select(Device).where(Device.tenant_id == scope.tenant_id, Device.id == binding.device_id)
    )
    if device is None or (device.archived_at is not None and device.archived_at <= at):
        return None
    return revision, binding.device_id


def resolve_identity(
    session: Session,
    scope: TenantScope,
    capture_segment_id: UUID,
    address: IPv4Address | IPv6Address,
    observed_at: datetime,
) -> IdentityResolution:
    """Static mapping wins; otherwise a bound MAC with a current lease or ARP claim.

    Precedence (ADR-0048): ``static_ip`` (high) > ``dhcp_lease`` (medium) > ``arp_observation``
    (low). Two MACs claiming the address at ``observed_at`` give ``ambiguous`` with the claimants
    recorded, never a guessed device. NET-001 to NET-004 keep using ``resolve_static_identity``.
    """
    static = resolve_static_identity(session, scope, capture_segment_id, address, observed_at)
    if static.status != "unknown":
        return static
    claims = list(
        session.scalars(
            select(IdentityObservation)
            .where(
                IdentityObservation.tenant_id == scope.tenant_id,
                IdentityObservation.capture_segment_id == capture_segment_id,
                IdentityObservation.ip == address,
                IdentityObservation.observed_at <= observed_at,
                IdentityObservation.observed_at > observed_at - timedelta(seconds=604_800),
            )
            .order_by(IdentityObservation.observed_at.desc(), IdentityObservation.id.desc())
            .limit(500)
        )
    )
    current: dict[str, IdentityObservation] = {}
    for claim in claims:
        if claim.mac in current:
            continue
        lease = (
            timedelta(seconds=claim.lease_seconds or 0)
            if claim.observation_kind == "dhcp_lease"
            else timedelta(seconds=ARP_FRESH_SECONDS)
        )
        if claim.observed_at + lease <= observed_at:
            continue
        latest = session.scalar(
            select(IdentityObservation.ip)
            .where(
                IdentityObservation.tenant_id == scope.tenant_id,
                IdentityObservation.capture_segment_id == capture_segment_id,
                IdentityObservation.mac == claim.mac,
                IdentityObservation.observed_at <= observed_at,
            )
            .order_by(IdentityObservation.observed_at.desc(), IdentityObservation.id.desc())
            .limit(1)
        )
        if latest == address:  # A later sighting elsewhere ends this MAC's claim on the address.
            current[claim.mac] = claim
    if not current:
        return IdentityResolution("unknown")
    if len(current) > 1:
        return IdentityResolution("ambiguous", conflicting_macs=tuple(sorted(current)))
    mac, claim = next(iter(current.items()))
    bound = bound_revision(session, scope, capture_segment_id, mac, observed_at)
    if bound is None:
        return IdentityResolution("unknown")
    revision, device_id = bound
    dhcp = claim.observation_kind == "dhcp_lease"
    return IdentityResolution(
        "resolved",
        device_id,
        None,
        "dhcp_lease" if dhcp else "arp_observation",
        "medium" if dhcp else "low",
        binding_revision_id=revision.id,
    )
