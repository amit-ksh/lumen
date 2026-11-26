from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

from mediguard_api.audit.service import (
    AuditAction,
    AuditActor,
    AuditMetadata,
    ResourceType,
    append_audit,
)
from mediguard_api.auth.session_service import lock_tenant
from mediguard_api.errors import ApiError
from mediguard_api.inventory.models import (
    CaptureSegment,
    CaptureSegmentRevision,
    Device,
    DeviceMapping,
    MappingRevision,
    MappingState,
    SegmentChange,
)
from mediguard_api.inventory.schemas import (
    DeviceArchive,
    DeviceCreate,
    DevicePatch,
    MappingCreate,
    MappingFields,
    MappingPublish,
    SegmentArchive,
    SegmentCreate,
    SegmentPatch,
    SegmentRestore,
)
from mediguard_api.tenancy.repository import TenantScope


def record_change(
    session: Session,
    scope: TenantScope,
    actor_id: UUID,
    request_id: UUID,
    action: AuditAction,
    resource_type: ResourceType,
    resource_id: UUID,
    fields: tuple[str, ...] = (),
) -> None:
    append_audit(
        session,
        scope,
        actor=AuditActor(actor_type="user", user_id=actor_id),
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        request_id=request_id,
        metadata=AuditMetadata(fields_changed=fields),
    )


def find_device(session: Session, scope: TenantScope, device_id: UUID) -> Device:
    row = session.scalar(
        select(Device).where(Device.tenant_id == scope.tenant_id, Device.id == device_id)
    )
    if row is None:
        raise ApiError(404, "not_found", "Resource not found")
    return row


def find_segment(session: Session, scope: TenantScope, segment_id: UUID) -> CaptureSegment:
    row = session.scalar(
        select(CaptureSegment).where(
            CaptureSegment.tenant_id == scope.tenant_id, CaptureSegment.id == segment_id
        )
    )
    if row is None:
        raise ApiError(404, "not_found", "Resource not found")
    return row


def writable_segment(session: Session, scope: TenantScope, segment_id: UUID) -> CaptureSegment:
    """Find a segment that may take NEW devices, mappings, sensors, bindings or baselines.

    Reads of an archived segment stay available so history resolves as it was at event time.
    """
    row = find_segment(session, scope, segment_id)
    if row.archived_at is not None:
        raise ApiError(
            409,
            "segment_archived",
            "This capture segment is archived; restore it before assigning anything new to it",
        )
    return row


def find_mapping(session: Session, scope: TenantScope, mapping_id: UUID) -> DeviceMapping:
    row = session.scalar(
        select(DeviceMapping).where(
            DeviceMapping.tenant_id == scope.tenant_id, DeviceMapping.id == mapping_id
        )
    )
    if row is None:
        raise ApiError(404, "not_found", "Resource not found")
    return row


def current_version(actual: int, expected: int) -> None:
    if actual != expected:
        raise ApiError(409, "version_conflict", "The resource changed; refresh and retry")


def editable(device: Device) -> None:
    if device.archived_at is not None:
        raise ApiError(409, "inventory_archived", "Archived inventory cannot be changed")


def create_segment(
    session: Session,
    scope: TenantScope,
    actor_id: UUID,
    payload: SegmentCreate,
    now: datetime,
    request_id: UUID,
    *,
    segment_id: UUID | None = None,
) -> CaptureSegment:
    lock_tenant(session, scope, write=True)
    values = payload.model_dump()
    if not values["description"]:
        # The column default supplies '', so an INSERT stays valid on a pre-0052 schema.
        del values["description"]
    row = CaptureSegment(
        id=segment_id or uuid4(),
        tenant_id=scope.tenant_id,
        **values,
        created_at=now,
        # Same instant as created_at, so the 0055 backfill (updated_at = created_at) round-trips.
        updated_at=now,
    )
    session.add(row)
    session.flush()
    record_change(session, scope, actor_id, request_id, "segment.created", "segment", row.id)
    return row


def segment_stale(row: CaptureSegment, expected: int) -> None:
    if row.version != expected:
        raise ApiError(
            409,
            "version_conflict",
            "This capture segment changed since you opened it; refresh and review before retrying",
        )


def append_segment_revision(
    session: Session,
    scope: TenantScope,
    row: CaptureSegment,
    change: SegmentChange,
    actor_id: UUID | None,
    rationale: str | None,
    now: datetime,
    *,
    effective_from: datetime | None = None,
) -> None:
    session.add(
        CaptureSegmentRevision(
            id=uuid4(),
            tenant_id=scope.tenant_id,
            segment_id=row.id,
            version=row.version,
            change=change,
            name=row.name,
            description=row.description,
            capture_scope=row.capture_scope,
            archived=row.archived_at is not None,
            rationale=rationale,
            actor_user_id=actor_id,
            effective_from=effective_from or now,
            recorded_at=now,
        )
    )
    session.flush()


def snapshot_creation(
    session: Session, scope: TenantScope, row: CaptureSegment, now: datetime
) -> None:
    """Record the as-created state before the first change, so history starts at creation."""
    exists = session.scalar(
        select(CaptureSegmentRevision.id)
        .where(
            CaptureSegmentRevision.tenant_id == scope.tenant_id,
            CaptureSegmentRevision.segment_id == row.id,
        )
        .limit(1)
    )
    if exists is None:
        append_segment_revision(
            session,
            scope,
            row,
            SegmentChange.CREATED,
            None,
            None,
            now,
            effective_from=min(row.created_at, now),
        )


def update_segment(
    session: Session,
    scope: TenantScope,
    actor_id: UUID,
    segment_id: UUID,
    payload: SegmentPatch,
    now: datetime,
    request_id: UUID,
) -> CaptureSegment:
    lock_tenant(session, scope, write=True)
    row = find_segment(session, scope, segment_id)
    segment_stale(row, payload.version)
    if row.archived_at is not None:
        raise ApiError(409, "segment_archived", "Restore the capture segment before editing it")
    changes = payload.model_dump(exclude_unset=True, exclude={"version"})
    changed = tuple(sorted(key for key, value in changes.items() if getattr(row, key) != value))
    if not changed:
        return row
    snapshot_creation(session, scope, row, now)
    for key in changed:
        setattr(row, key, changes[key])
    row.version += 1
    row.updated_at = now
    append_segment_revision(session, scope, row, SegmentChange.UPDATED, actor_id, None, now)
    record_change(
        session, scope, actor_id, request_id, "segment.updated", "segment", row.id, changed
    )
    return row


def archive_segment(
    session: Session,
    scope: TenantScope,
    actor_id: UUID,
    segment_id: UUID,
    payload: SegmentArchive,
    now: datetime,
    request_id: UUID,
) -> CaptureSegment:
    lock_tenant(session, scope, write=True)
    row = find_segment(session, scope, segment_id)
    segment_stale(row, payload.version)
    if row.archived_at is not None:
        raise ApiError(409, "segment_archived", "This capture segment is already archived")
    snapshot_creation(session, scope, row, now)
    row.archived_at, row.archive_reason = now, payload.rationale
    row.version += 1
    row.updated_at = now
    append_segment_revision(
        session, scope, row, SegmentChange.ARCHIVED, actor_id, payload.rationale, now
    )
    record_change(session, scope, actor_id, request_id, "segment.archived", "segment", row.id)
    return row


def restore_segment(
    session: Session,
    scope: TenantScope,
    actor_id: UUID,
    segment_id: UUID,
    payload: SegmentRestore,
    now: datetime,
    request_id: UUID,
) -> CaptureSegment:
    lock_tenant(session, scope, write=True)
    row = find_segment(session, scope, segment_id)
    segment_stale(row, payload.version)
    if row.archived_at is None:
        raise ApiError(409, "segment_not_archived", "This capture segment is not archived")
    snapshot_creation(session, scope, row, now)
    row.archived_at, row.archive_reason = None, None
    row.version += 1
    row.updated_at = now
    append_segment_revision(
        session, scope, row, SegmentChange.RESTORED, actor_id, payload.rationale, now
    )
    record_change(session, scope, actor_id, request_id, "segment.restored", "segment", row.id)
    return row


def create_device(
    session: Session,
    scope: TenantScope,
    actor_id: UUID,
    payload: DeviceCreate,
    now: datetime,
    request_id: UUID,
    *,
    device_id: UUID | None = None,
) -> Device:
    lock_tenant(session, scope, write=True)
    row = Device(
        id=device_id or uuid4(),
        tenant_id=scope.tenant_id,
        **payload.model_dump(),
        created_at=now,
        updated_at=now,
    )
    session.add(row)
    session.flush()
    record_change(session, scope, actor_id, request_id, "device.created", "device", row.id)
    return row


def update_device(
    session: Session,
    scope: TenantScope,
    actor_id: UUID,
    device_id: UUID,
    payload: DevicePatch,
    now: datetime,
    request_id: UUID,
) -> Device:
    lock_tenant(session, scope, write=True)
    row = find_device(session, scope, device_id)
    current_version(row.version, payload.version)
    editable(row)
    changes = payload.model_dump(exclude_unset=True, exclude={"version"})
    changed = tuple(sorted(key for key, value in changes.items() if getattr(row, key) != value))
    if not changed:
        return row
    for key in changed:
        setattr(row, key, changes[key])
    row.version += 1
    row.updated_at = now
    record_change(session, scope, actor_id, request_id, "device.updated", "device", row.id, changed)
    return row


def archive_device(
    session: Session,
    scope: TenantScope,
    actor_id: UUID,
    device_id: UUID,
    payload: DeviceArchive,
    now: datetime,
    request_id: UUID,
) -> Device:
    lock_tenant(session, scope, write=True)
    row = find_device(session, scope, device_id)
    current_version(row.version, payload.version)
    editable(row)
    row.archived_at, row.archive_reason = now, payload.rationale
    row.version += 1
    row.updated_at = now
    record_change(session, scope, actor_id, request_id, "device.archived", "device", row.id)
    return row


def append_revision(
    session: Session,
    scope: TenantScope,
    actor_id: UUID,
    mapping: DeviceMapping,
    fields: MappingFields,
    state: MappingState,
    now: datetime,
    *,
    revision_id: UUID | None = None,
) -> MappingRevision:
    start = fields.effective_from or now
    if start < now:
        raise ApiError(422, "backdated_mapping", "Mapping start cannot precede server time")
    if fields.effective_until is not None and fields.effective_until <= start:
        raise ApiError(422, "invalid_mapping_interval", "Mapping end must follow its start")
    row = MappingRevision(
        id=revision_id or uuid4(),
        tenant_id=scope.tenant_id,
        mapping_id=mapping.id,
        version=mapping.version,
        state=state,
        **fields.model_dump(
            include={
                "address",
                "identity_confidence",
                "effective_until",
                "rationale",
            }
        ),
        actor_user_id=actor_id,
        recorded_at=now,
        effective_from=start,
    )
    session.add(row)
    session.flush()
    return row


def create_mapping(
    session: Session,
    scope: TenantScope,
    actor_id: UUID,
    payload: MappingCreate,
    now: datetime,
    request_id: UUID,
    *,
    mapping_id: UUID | None = None,
    revision_id: UUID | None = None,
) -> DeviceMapping:
    lock_tenant(session, scope, write=True)
    device = find_device(session, scope, payload.device_id)
    editable(device)
    if now < device.created_at:
        raise ApiError(503, "clock_not_ready", "Server clock is not ready")
    writable_segment(session, scope, payload.capture_segment_id)
    row = DeviceMapping(
        id=mapping_id or uuid4(),
        tenant_id=scope.tenant_id,
        device_id=payload.device_id,
        capture_segment_id=payload.capture_segment_id,
        created_at=now,
    )
    session.add(row)
    session.flush()
    append_revision(
        session, scope, actor_id, row, payload, MappingState.ACTIVE, now, revision_id=revision_id
    )
    record_change(session, scope, actor_id, request_id, "mapping.created", "mapping", row.id)
    return row


def publish_mapping(
    session: Session,
    scope: TenantScope,
    actor_id: UUID,
    mapping_id: UUID,
    payload: MappingPublish,
    now: datetime,
    request_id: UUID,
) -> MappingRevision:
    lock_tenant(session, scope, write=True)
    mapping = find_mapping(session, scope, mapping_id)
    current_version(mapping.version, payload.version)
    device = find_device(session, scope, mapping.device_id)
    editable(device)
    previous = session.scalar(
        select(MappingRevision).where(
            MappingRevision.tenant_id == scope.tenant_id,
            MappingRevision.mapping_id == mapping.id,
            MappingRevision.version == mapping.version,
        )
    )
    if previous is None:
        raise ApiError(503, "unavailable", "Mapping history is unavailable")
    if now < max(device.created_at, mapping.created_at, previous.recorded_at):
        raise ApiError(503, "clock_not_ready", "Server clock is not ready")
    mapping.version += 1
    revision = append_revision(session, scope, actor_id, mapping, payload, payload.state, now)
    record_change(session, scope, actor_id, request_id, "mapping.published", "mapping", mapping.id)
    return revision
