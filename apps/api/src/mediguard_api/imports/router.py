"""Synthetic external imports and binding suggestions (F11). Local lab only; external gate open."""

from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Query, Request, Response

from mediguard_api.auth.dependencies import (
    Administrator,
    Analyst,
    admin_mutation_budget,
    investigation_read_budget,
    metadata_read_budget,
)
from mediguard_api.auth.router import ERROR_RESPONSES, request_id
from mediguard_api.errors import ApiError
from mediguard_api.imports import service
from mediguard_api.imports.schemas import (
    AssetAttributePage,
    ImportBatchDetail,
    ImportBatchPage,
    ImportCreate,
    ImportExportFile,
    ImportPreview,
    SuggestionDecision,
    SuggestionPage,
    SuggestionView,
)

router = APIRouter(prefix="/api/v1", tags=["external imports"], responses=ERROR_RESPONSES)


def unique_query(request: Request) -> None:
    names = [name for name, _ in request.query_params.multi_items()]
    if len(names) != len(set(names)):
        raise ApiError(422, "invalid_request", "Request could not be validated")


def no_query(request: Request) -> None:
    if request.query_params:
        raise ApiError(422, "invalid_request", "Request could not be validated")


@router.post("/imports", response_model=ImportPreview, status_code=201)
def preview_import(
    payload: ImportCreate, context: Administrator, request: Request, response: Response
) -> ImportPreview:
    """Dry run: validate the whole file and report the diff. Nothing is applied."""
    no_query(request)
    admin_mutation_budget(request, context)
    result = service.preview(context, payload, request_id(request))
    if result.duplicate:
        response.status_code = 200
    return result


@router.get("/imports", response_model=ImportBatchPage)
def import_batches(
    context: Administrator,
    request: Request,
    limit: int = Query(default=25, ge=1, le=100),
    after: UUID | None = None,
) -> ImportBatchPage:
    unique_query(request)
    investigation_read_budget(request, context)
    return service.batch_page(context, limit, after)


@router.get("/imports/{batch_id}", response_model=ImportBatchDetail)
def import_batch_detail(
    batch_id: UUID, context: Administrator, request: Request
) -> ImportBatchDetail:
    no_query(request)
    investigation_read_budget(request, context)
    return service.batch_detail(context, batch_id)


@router.post("/imports/{batch_id}/apply", response_model=ImportBatchDetail)
def apply_import(batch_id: UUID, context: Administrator, request: Request) -> ImportBatchDetail:
    no_query(request)
    admin_mutation_budget(request, context)
    return service.apply(context, batch_id, request_id(request))


@router.get("/imports/{batch_id}/export", response_model=ImportExportFile)
def export_import(batch_id: UUID, context: Administrator, request: Request) -> ImportExportFile:
    no_query(request)
    investigation_read_budget(request, context)
    return service.export_batch(context, batch_id)


@router.get("/devices/{device_id}/external-attributes", response_model=AssetAttributePage)
def device_external_attributes(
    device_id: UUID, context: Analyst, request: Request
) -> AssetAttributePage:
    no_query(request)
    metadata_read_budget(request, context)
    return service.device_attributes(context, device_id)


@router.get("/binding-suggestions", response_model=SuggestionPage)
def binding_suggestions(
    context: Analyst,
    request: Request,
    limit: int = Query(default=50, ge=1, le=100),
    after: UUID | None = None,
    status: Literal["pending", "approved", "rejected"] | None = None,
) -> SuggestionPage:
    unique_query(request)
    metadata_read_budget(request, context)
    return service.suggestion_page(context, limit, after, status)


@router.post("/binding-suggestions/{suggestion_id}/approve", response_model=SuggestionView)
def approve_binding_suggestion(
    suggestion_id: UUID, payload: SuggestionDecision, context: Administrator, request: Request
) -> SuggestionView:
    """Approval creates an ordinary hardware binding; nothing else ever does."""
    no_query(request)
    admin_mutation_budget(request, context)
    return service.approve(context, suggestion_id, payload, request_id(request))


@router.post("/binding-suggestions/{suggestion_id}/reject", response_model=SuggestionView)
def reject_binding_suggestion(
    suggestion_id: UUID, payload: SuggestionDecision, context: Administrator, request: Request
) -> SuggestionView:
    no_query(request)
    admin_mutation_budget(request, context)
    return service.reject(context, suggestion_id, payload, request_id(request))
