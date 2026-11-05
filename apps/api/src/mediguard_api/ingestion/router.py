from fastapi import APIRouter, Request

from mediguard_api.auth.router import ERROR_RESPONSES, request_id
from mediguard_api.ingestion.schemas import BatchReceipt, IngestRequest
from mediguard_api.ingestion.service import accept_batch
from mediguard_api.sensors.dependencies import AuthenticatedSensor

router = APIRouter(
    prefix="/api/v1/ingest/zeek", tags=["metadata ingestion"], responses=ERROR_RESPONSES
)


@router.post("/connections", response_model=BatchReceipt)
def connections(
    payload: IngestRequest, context: AuthenticatedSensor, request: Request
) -> BatchReceipt:
    return accept_batch(
        context.session,
        context.identity,
        payload,
        context.received_at,
        request_id(request),
    )
