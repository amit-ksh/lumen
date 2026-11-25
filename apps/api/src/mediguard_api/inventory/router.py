from uuid import UUID

from fastapi import APIRouter, Query, Request
from sqlalchemy import select

from mediguard_api.auth.dependencies import Administrator, Authenticated, admin_mutation_budget
from mediguard_api.auth.models import Role
from mediguard_api.auth.router import ERROR_RESPONSES, request_id
from mediguard_api.inventory import service
from mediguard_api.inventory.models import (
    CaptureSegment,
    CaptureSegmentRevision,
    Device,
    DeviceMapping,
    MappingRevision,
)
from mediguard_api.inventory.schemas import (
    DeviceArchive,
    DeviceCreate,
    DeviceInventoryView,
    DevicePage,
    DevicePatch,
    DeviceView,
    ErasedMappingRevision,
    MappingCreate,
    MappingPage,
    MappingPublish,
    MappingView,
    RevisionPage,
    RevisionView,
    SegmentArchive,
    SegmentCreate,
    SegmentPage,
    SegmentPatch,
    SegmentRestore,
    SegmentRevisionPage,
    SegmentRevisionView,
    SegmentView,
    device_view,
)

router = APIRouter(prefix="/api/v1", tags=["inventory"], responses=ERROR_RESPONSES)


@router.get("/capture-segments", response_model=SegmentPage)
def segments(
    context: Authenticated,
    limit: int = Query(default=50, ge=1, le=100),
    after: UUID | None = None,
    include_archived: bool = False,
) -> SegmentPage:
    query = select(CaptureSegment).where(
        CaptureSegment.tenant_id == context.identity.scope.tenant_id
    )
    if not include_archived:
        query = query.where(CaptureSegment.archived_at.is_(None))
    if after is not None:
        query = query.where(CaptureSegment.id > after)
    rows = list(context.session.scalars(query.order_by(CaptureSegment.id).limit(limit + 1)))
    return SegmentPage(
        items=[SegmentView.model_validate(row) for row in rows[:limit]],
        next_cursor=rows[limit - 1].id if len(rows) > limit else None,
    )


@router.get("/capture-segments/{segment_id}", response_model=SegmentView)
def segment_detail(segment_id: UUID, context: Authenticated) -> SegmentView:
    return SegmentView.model_validate(
        service.find_segment(context.session, context.identity.scope, segment_id)
    )


@router.post("/capture-segments", response_model=SegmentView, status_code=201)
def create_segment(payload: SegmentCreate, context: Administrator, request: Request) -> SegmentView:
    admin_mutation_budget(request, context)
    return SegmentView.model_validate(
        service.create_segment(
            context.session,
            context.identity.scope,
            context.identity.user.id,
            payload,
            context.runtime.clock(),
            request_id(request),
        )
    )


@router.patch("/capture-segments/{segment_id}", response_model=SegmentView)
def update_segment(
    segment_id: UUID, payload: SegmentPatch, context: Administrator, request: Request
) -> SegmentView:
    admin_mutation_budget(request, context)
    return SegmentView.model_validate(
        service.update_segment(
            context.session,
            context.identity.scope,
            context.identity.user.id,
            segment_id,
            payload,
            context.runtime.clock(),
            request_id(request),
        )
    )


@router.post("/capture-segments/{segment_id}/archive", response_model=SegmentView)
def archive_segment(
    segment_id: UUID, payload: SegmentArchive, context: Administrator, request: Request
) -> SegmentView:
    admin_mutation_budget(request, context)
    return SegmentView.model_validate(
        service.archive_segment(
            context.session,
            context.identity.scope,
            context.identity.user.id,
            segment_id,
            payload,
            context.runtime.clock(),
            request_id(request),
        )
    )


@router.post("/capture-segments/{segment_id}/restore", response_model=SegmentView)
def restore_segment(
    segment_id: UUID, payload: SegmentRestore, context: Administrator, request: Request
) -> SegmentView:
    admin_mutation_budget(request, context)
    return SegmentView.model_validate(
        service.restore_segment(
            context.session,
            context.identity.scope,
            context.identity.user.id,
            segment_id,
            payload,
            context.runtime.clock(),
            request_id(request),
        )
    )


@router.get("/capture-segments/{segment_id}/revisions", response_model=SegmentRevisionPage)
def segment_history(
    segment_id: UUID,
    context: Authenticated,
    limit: int = Query(default=50, ge=1, le=100),
    after_version: int = Query(default=0, ge=0, le=2**31 - 1),
) -> SegmentRevisionPage:
    service.find_segment(context.session, context.identity.scope, segment_id)
    rows = list(
        context.session.scalars(
            select(CaptureSegmentRevision)
            .where(
                CaptureSegmentRevision.tenant_id == context.identity.scope.tenant_id,
                CaptureSegmentRevision.segment_id == segment_id,
                CaptureSegmentRevision.version > after_version,
            )
            .order_by(CaptureSegmentRevision.version)
            .limit(limit + 1)
        )
    )
    return SegmentRevisionPage(
        items=[SegmentRevisionView.model_validate(row) for row in rows[:limit]],
        next_version=rows[limit - 1].version if len(rows) > limit else None,
    )


@router.get("/devices", response_model=DevicePage)
def devices(
    context: Authenticated,
    limit: int = Query(default=50, ge=1, le=100),
    after: UUID | None = None,
    include_archived: bool = False,
) -> DevicePage:
    query = select(Device).where(Device.tenant_id == context.identity.scope.tenant_id)
    if after is not None:
        query = query.where(Device.id > after)
    if not include_archived:
        query = query.where(Device.archived_at.is_(None))
    rows = list(context.session.scalars(query.order_by(Device.id).limit(limit + 1)))
    return DevicePage(
        items=[
            device_view(row, show_receipt=context.identity.user.role == Role.ADMIN)
            for row in rows[:limit]
        ],
        next_cursor=rows[limit - 1].id if len(rows) > limit else None,
    )


@router.get("/devices/{device_id}", response_model=DeviceInventoryView)
def device_detail(device_id: UUID, context: Authenticated) -> DeviceInventoryView:
    return device_view(
        service.find_device(context.session, context.identity.scope, device_id),
        show_receipt=context.identity.user.role == Role.ADMIN,
    )


@router.post("/devices", response_model=DeviceView, status_code=201)
def create_device(payload: DeviceCreate, context: Administrator, request: Request) -> DeviceView:
    admin_mutation_budget(request, context)
    return DeviceView.model_validate(
        service.create_device(
            context.session,
            context.identity.scope,
            context.identity.user.id,
            payload,
            context.runtime.clock(),
            request_id(request),
        )
    )


@router.patch("/devices/{device_id}", response_model=DeviceView)
def update_device(
    device_id: UUID, payload: DevicePatch, context: Administrator, request: Request
) -> DeviceView:
    admin_mutation_budget(request, context)
    return DeviceView.model_validate(
        service.update_device(
            context.session,
            context.identity.scope,
            context.identity.user.id,
            device_id,
            payload,
            context.runtime.clock(),
            request_id(request),
        )
    )


@router.post("/devices/{device_id}/archive", response_model=DeviceView)
def archive_device(
    device_id: UUID, payload: DeviceArchive, context: Administrator, request: Request
) -> DeviceView:
    admin_mutation_budget(request, context)
    return DeviceView.model_validate(
        service.archive_device(
            context.session,
            context.identity.scope,
            context.identity.user.id,
            device_id,
            payload,
            context.runtime.clock(),
            request_id(request),
        )
    )


@router.get("/device-mappings", response_model=MappingPage)
def mappings(
    context: Authenticated,
    limit: int = Query(default=50, ge=1, le=100),
    after: UUID | None = None,
    device_id: UUID | None = None,
    capture_segment_id: UUID | None = None,
) -> MappingPage:
    query = select(DeviceMapping).where(DeviceMapping.tenant_id == context.identity.scope.tenant_id)
    if device_id is not None:
        service.find_device(context.session, context.identity.scope, device_id)
        query = query.where(DeviceMapping.device_id == device_id)
    if capture_segment_id is not None:
        service.find_segment(context.session, context.identity.scope, capture_segment_id)
        query = query.where(DeviceMapping.capture_segment_id == capture_segment_id)
    if after is not None:
        query = query.where(DeviceMapping.id > after)
    rows = list(context.session.scalars(query.order_by(DeviceMapping.id).limit(limit + 1)))
    return MappingPage(
        items=[MappingView.model_validate(row) for row in rows[:limit]],
        next_cursor=rows[limit - 1].id if len(rows) > limit else None,
    )


@router.get("/device-mappings/{mapping_id}", response_model=MappingView)
def mapping_detail(mapping_id: UUID, context: Authenticated) -> MappingView:
    return MappingView.model_validate(
        service.find_mapping(context.session, context.identity.scope, mapping_id)
    )


@router.post("/device-mappings", response_model=MappingView, status_code=201)
def create_mapping(payload: MappingCreate, context: Administrator, request: Request) -> MappingView:
    admin_mutation_budget(request, context)
    return MappingView.model_validate(
        service.create_mapping(
            context.session,
            context.identity.scope,
            context.identity.user.id,
            payload,
            context.runtime.clock(),
            request_id(request),
        )
    )


@router.get("/device-mappings/{mapping_id}/revisions", response_model=RevisionPage)
def mapping_history(
    mapping_id: UUID,
    context: Authenticated,
    limit: int = Query(default=50, ge=1, le=100),
    after_version: int = Query(default=0, ge=0, le=2**31 - 1),
) -> RevisionPage:
    service.find_mapping(context.session, context.identity.scope, mapping_id)
    rows = list(
        context.session.scalars(
            select(MappingRevision)
            .where(
                MappingRevision.tenant_id == context.identity.scope.tenant_id,
                MappingRevision.mapping_id == mapping_id,
                MappingRevision.version > after_version,
            )
            .order_by(MappingRevision.version)
            .limit(limit + 1)
        )
    )
    show_receipt = context.identity.user.role is Role.ADMIN
    return RevisionPage(
        items=[
            ErasedMappingRevision.history_view(row, show_receipt)
            if row.erasure_id is not None
            else RevisionView.model_validate(row)
            for row in rows[:limit]
        ],
        next_version=rows[limit - 1].version if len(rows) > limit else None,
    )


@router.post(
    "/device-mappings/{mapping_id}/revisions", response_model=RevisionView, status_code=201
)
def publish_mapping(
    mapping_id: UUID, payload: MappingPublish, context: Administrator, request: Request
) -> RevisionView:
    admin_mutation_budget(request, context)
    return RevisionView.model_validate(
        service.publish_mapping(
            context.session,
            context.identity.scope,
            context.identity.user.id,
            mapping_id,
            payload,
            context.runtime.clock(),
            request_id(request),
        )
    )
