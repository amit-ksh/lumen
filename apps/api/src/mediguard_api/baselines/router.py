from uuid import UUID

from fastapi import APIRouter, Query, Request
from sqlalchemy import select

from mediguard_api.auth.dependencies import Administrator, Authenticated, admin_mutation_budget
from mediguard_api.auth.models import Role
from mediguard_api.auth.router import ERROR_RESPONSES, request_id
from mediguard_api.baselines import service
from mediguard_api.baselines.models import Baseline, BaselineRevision
from mediguard_api.baselines.schemas import (
    BaselineContext,
    BaselinePage,
    BaselinePublish,
    BaselineView,
    ErasedBaselineRevision,
    RevisionHeader,
    RevisionPage,
    RevisionView,
)
from mediguard_api.errors import ErrorEnvelope
from mediguard_api.inventory.service import find_device, find_segment

router = APIRouter(prefix="/api/v1", tags=["baselines"], responses=ERROR_RESPONSES)


@router.get("/baselines", response_model=BaselinePage)
def baselines(
    context: Authenticated,
    limit: int = Query(default=50, ge=1, le=100),
    after: UUID | None = None,
    device_id: UUID | None = None,
    capture_segment_id: UUID | None = None,
) -> BaselinePage:
    query = select(Baseline).where(Baseline.tenant_id == context.identity.scope.tenant_id)
    if device_id is not None:
        find_device(context.session, context.identity.scope, device_id)
        query = query.where(Baseline.device_id == device_id)
    if capture_segment_id is not None:
        find_segment(context.session, context.identity.scope, capture_segment_id)
        query = query.where(Baseline.capture_segment_id == capture_segment_id)
    if after is not None:
        query = query.where(Baseline.id > after)
    rows = list(context.session.scalars(query.order_by(Baseline.id).limit(limit + 1)))
    return BaselinePage(
        items=[BaselineView.model_validate(row) for row in rows[:limit]],
        next_cursor=rows[limit - 1].id if len(rows) > limit else None,
    )


@router.get(
    "/devices/{device_id}/baseline",
    response_model=BaselineContext,
    responses={410: {"model": ErrorEnvelope}},
)
def current(device_id: UUID, capture_segment_id: UUID, context: Authenticated) -> BaselineContext:
    find_device(context.session, context.identity.scope, device_id)
    find_segment(context.session, context.identity.scope, capture_segment_id)
    return service.effective_baseline(
        context.session,
        context.identity.scope,
        device_id,
        capture_segment_id,
        context.runtime.clock(),
    )


@router.get("/devices/{device_id}/baseline/revisions", response_model=RevisionPage)
def history(
    device_id: UUID,
    capture_segment_id: UUID,
    context: Authenticated,
    limit: int = Query(default=50, ge=1, le=100),
    after_version: int = Query(default=0, ge=0, le=2**31 - 1),
) -> RevisionPage:
    find_device(context.session, context.identity.scope, device_id)
    find_segment(context.session, context.identity.scope, capture_segment_id)
    parent = context.session.scalar(
        select(Baseline).where(
            Baseline.tenant_id == context.identity.scope.tenant_id,
            Baseline.device_id == device_id,
            Baseline.capture_segment_id == capture_segment_id,
        )
    )
    if parent is None:
        return RevisionPage(items=[], next_version=None)
    rows = list(
        context.session.scalars(
            select(BaselineRevision)
            .where(
                BaselineRevision.tenant_id == context.identity.scope.tenant_id,
                BaselineRevision.baseline_id == parent.id,
                BaselineRevision.version > after_version,
            )
            .order_by(BaselineRevision.version)
            .limit(limit + 1)
        )
    )
    show_receipt = context.identity.user.role is Role.ADMIN
    return RevisionPage(
        items=[
            ErasedBaselineRevision.history_view(row, show_receipt)
            if row.erasure_id is not None
            else RevisionHeader.model_validate(row)
            for row in rows[:limit]
        ],
        next_version=rows[limit - 1].version if len(rows) > limit else None,
    )


@router.get(
    "/baselines/{baseline_id}/revisions/{revision_id}",
    response_model=RevisionView,
    responses={410: {"model": ErrorEnvelope}},
)
def detail(baseline_id: UUID, revision_id: UUID, context: Authenticated) -> RevisionView:
    service.find_baseline(context.session, context.identity.scope, baseline_id)
    revision = service.find_revision(
        context.session, context.identity.scope, baseline_id, revision_id
    )
    return service.snapshot_view(context.session, context.identity.scope, revision)


@router.post(
    "/devices/{device_id}/baseline/revisions", response_model=RevisionView, status_code=201
)
def publish(
    device_id: UUID,
    capture_segment_id: UUID,
    payload: BaselinePublish,
    context: Administrator,
    request: Request,
) -> RevisionView:
    admin_mutation_budget(request, context)
    revision = service.publish_baseline(
        context.session,
        context.identity.scope,
        context.identity.user.id,
        device_id,
        capture_segment_id,
        payload,
        context.runtime.clock(),
        request_id(request),
    )
    return service.snapshot_view(context.session, context.identity.scope, revision)
