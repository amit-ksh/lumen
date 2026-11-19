from uuid import UUID, uuid4

from pydantic import ValidationError
from sqlalchemy import func, select, text

from mediguard_api.audit.service import AuditAction, AuditActor, AuditMetadata, append_audit
from mediguard_api.auth.dependencies import AuthContext
from mediguard_api.auth.models import Role
from mediguard_api.errors import ApiError
from mediguard_api.inventory.models import CaptureSegment, Device
from mediguard_api.retention.eligibility import server_time
from mediguard_api.saved_filters.models import SavedFilter
from mediguard_api.saved_filters.schemas import (
    Resource,
    SavedFilterCreate,
    SavedFilterDeleted,
    SavedFilterList,
    SavedFilterPatch,
    SavedFilterView,
    Selection,
)
from mediguard_api.sensors.models import Sensor
from mediguard_api.sources.models import SourceSession


def deadline(context: AuthContext) -> None:
    context.session.execute(text("SET LOCAL statement_timeout = '3s'"))
    context.session.execute(text("SET LOCAL lock_timeout = '1s'"))


def can_filter_events(context: AuthContext) -> bool:
    return context.identity.user.role in {Role.ADMIN, Role.ANALYST}


def allowed(context: AuthContext, resource: str) -> None:
    if resource == "events" and not can_filter_events(context):
        raise ApiError(403, "forbidden", "Analyst role required")


def owned(context: AuthContext, identifier: UUID) -> SavedFilter:
    row = context.session.scalar(
        select(SavedFilter).where(
            SavedFilter.id == identifier,
            SavedFilter.tenant_id == context.identity.scope.tenant_id,
            SavedFilter.owner_id == context.identity.user.id,
        )
    )
    if row is None:
        raise ApiError(404, "not_found", "Saved filter was not found")
    allowed(context, row.resource)
    return row


def projection(row: SavedFilter) -> SavedFilterView:
    try:
        result = SavedFilterView.model_validate(
            {
                "id": row.id,
                "tenant_id": row.tenant_id,
                "owner_id": row.owner_id,
                "name": row.name,
                "selection": {"resource": row.resource, "filters": row.filters},
                "version": row.version,
                "schema_version": row.schema_version,
                "created_at": row.created_at,
                "updated_at": row.updated_at,
            }
        )
        if (
            result.name != row.name
            or result.selection.filters.model_dump(mode="json", exclude_none=True) != row.filters
            or result.updated_at < result.created_at
        ):
            raise ValueError("Noncanonical saved filter")
        return result
    except (ValidationError, ValueError, UnicodeError):
        raise ApiError(503, "saved_filter_unavailable", "Saved filter is unavailable") from None


def parents(context: AuthContext, selection: Selection) -> None:
    tenant = context.identity.scope.tenant_id
    values = selection.filters.model_dump()
    queries = {
        "device_id": select(Device.id).where(Device.tenant_id == tenant),
        "sensor_id": select(Sensor.id).where(Sensor.tenant_id == tenant),
        "capture_segment_id": select(CaptureSegment.id).where(CaptureSegment.tenant_id == tenant),
        "source_session_id": select(SourceSession.id).where(SourceSession.tenant_id == tenant),
    }
    for key, query in queries.items():
        if (
            values.get(key) is not None
            and context.session.scalar(query.where(query.selected_columns[0] == values[key]))
            is None
        ):
            raise ApiError(404, "not_found", "Filter reference was not found")


def record(
    context: AuthContext,
    row: SavedFilter,
    action: AuditAction,
    fields: tuple[str, ...],
    request_id: UUID,
) -> None:
    append_audit(
        context.session,
        context.identity.scope,
        actor=AuditActor(actor_type="user", user_id=context.identity.user.id),
        action=action,
        resource_type="saved_filter",
        resource_id=row.id,
        request_id=request_id,
        metadata=AuditMetadata(fields_changed=fields),
    )


def page(context: AuthContext, resource: Resource) -> SavedFilterList:
    deadline(context)
    allowed(context, resource)
    rows = context.session.scalars(
        select(SavedFilter)
        .where(
            SavedFilter.tenant_id == context.identity.scope.tenant_id,
            SavedFilter.owner_id == context.identity.user.id,
            SavedFilter.resource == resource,
        )
        .order_by(SavedFilter.name, SavedFilter.id)
        .limit(51)
    ).all()
    if len(rows) > 50:
        raise ApiError(503, "saved_filter_unavailable", "Saved filters are unavailable")
    return SavedFilterList(items=tuple(projection(row) for row in rows))


def detail(context: AuthContext, identifier: UUID) -> SavedFilterView:
    deadline(context)
    return projection(owned(context, identifier))


def create(context: AuthContext, payload: SavedFilterCreate, request_id: UUID) -> SavedFilterView:
    deadline(context)
    allowed(context, payload.selection.resource)
    count = context.session.scalar(
        select(func.count())
        .select_from(SavedFilter)
        .where(
            SavedFilter.tenant_id == context.identity.scope.tenant_id,
            SavedFilter.owner_id == context.identity.user.id,
            SavedFilter.resource == payload.selection.resource,
        )
    )
    if count is not None and count >= 50:
        raise ApiError(409, "saved_filter_limit", "Remove a saved filter before saving another")
    parents(context, payload.selection)
    now = server_time(context.runtime.clock())
    row = SavedFilter(
        id=uuid4(),
        tenant_id=context.identity.scope.tenant_id,
        owner_id=context.identity.user.id,
        resource=payload.selection.resource,
        name=payload.name,
        schema_version=1,
        version=1,
        filters=payload.selection.filters.model_dump(mode="json", exclude_none=True),
        created_at=now,
        updated_at=now,
    )
    context.session.add(row)
    context.session.flush()
    record(context, row, "saved_filter.created", ("name", "filters"), request_id)
    return projection(row)


def update(
    context: AuthContext, identifier: UUID, payload: SavedFilterPatch, request_id: UUID
) -> SavedFilterView:
    deadline(context)
    row = owned(context, identifier)
    current = projection(row)
    if payload.version != row.version:
        raise ApiError(409, "version_conflict", "Saved filter changed; refresh and review")
    if payload.selection.resource != row.resource:
        raise ApiError(422, "invalid_request", "Saved filter resource cannot change")
    filters = payload.selection.filters.model_dump(mode="json", exclude_none=True)
    fields = tuple(
        key
        for key, changed in (
            ("name", payload.name != row.name),
            ("filters", filters != row.filters),
        )
        if changed
    )
    if not fields:
        return current
    if row.version == 2**31 - 1:
        raise ApiError(409, "version_limit", "Saved filter requires version maintenance")
    parents(context, payload.selection)
    now = server_time(context.runtime.clock())
    if now < row.updated_at:
        raise ApiError(503, "clock_not_ready", "Server clock is not ready")
    row.name, row.filters = payload.name, filters
    row.version += 1
    row.updated_at = now
    context.session.flush()
    record(context, row, "saved_filter.updated", fields, request_id)
    return projection(row)


def delete(
    context: AuthContext, identifier: UUID, version: int, request_id: UUID
) -> SavedFilterDeleted:
    deadline(context)
    row = owned(context, identifier)
    current = projection(row)
    if version != row.version:
        raise ApiError(409, "version_conflict", "Saved filter changed; refresh and review")
    result = SavedFilterDeleted(
        id=current.id,
        tenant_id=current.tenant_id,
        owner_id=current.owner_id,
        resource=current.selection.resource,
        deleted_version=current.version,
    )
    record(context, row, "saved_filter.deleted", ("name", "filters"), request_id)
    context.session.delete(row)
    context.session.flush()
    return result
