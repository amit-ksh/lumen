"""Reverse membership follows owned FKs, never inferred incident searches."""

from uuid import UUID

from pydantic import ValidationError
from sqlalchemy import and_, select

from mediguard_api.auth.dependencies import AuthContext
from mediguard_api.detection.gap_models import SensorGapIncident
from mediguard_api.detection.models import IncidentAlert, NetworkAlert, NetworkIncident
from mediguard_api.investigations import service
from mediguard_api.investigations.models import (
    InvestigationRetirement,
    ManualIncident,
    ManualIncidentAlert,
)
from mediguard_api.investigations.retirement import active_case
from mediguard_api.investigations.schemas import (
    IncidentPage,
    IncidentView,
    TypedPageQuery,
)
from mediguard_api.signals.models import SignalAlert, SignalIncident, SignalIncidentAlert


def page(context: AuthContext, identifier: UUID, query: TypedPageQuery) -> IncidentPage:
    service.deadline(context)
    tenant = context.identity.scope.tenant_id
    alert = service.load_alert(context, query.kind, identifier)
    service.alert_view(context, alert)
    binding, position = service.position(
        context, query, "alert-incidents-v1", (query.kind, str(identifier))
    )
    automatic: NetworkIncident | SensorGapIncident | SignalIncident | None
    if isinstance(alert, NetworkAlert):
        automatic = context.session.scalar(
            select(NetworkIncident)
            .join(
                IncidentAlert,
                and_(
                    IncidentAlert.tenant_id == tenant,
                    IncidentAlert.incident_id == NetworkIncident.id,
                ),
            )
            .where(
                NetworkIncident.tenant_id == tenant,
                IncidentAlert.alert_id == alert.id,
                IncidentAlert.device_id == alert.device_id,
            )
            .limit(1)
        )
        if automatic is None or (
            automatic.device_id,
            automatic.responder_ip,
            automatic.responder_port,
            automatic.transport,
            automatic.bucket_at,
        ) != (
            alert.device_id,
            alert.responder_ip,
            alert.responder_port,
            alert.transport,
            alert.bucket_at,
        ):
            raise service.unavailable()
    elif isinstance(alert, SignalAlert):
        automatic = context.session.scalar(
            select(SignalIncident)
            .join(
                SignalIncidentAlert,
                and_(
                    SignalIncidentAlert.tenant_id == tenant,
                    SignalIncidentAlert.incident_id == SignalIncident.id,
                ),
            )
            .where(
                SignalIncident.tenant_id == tenant,
                SignalIncidentAlert.alert_id == alert.id,
                SignalIncidentAlert.family == alert.family,
            )
            .limit(1)
        )
        if automatic is None or (
            automatic.family,
            automatic.subject_kind,
            automatic.device_id,
            automatic.capture_segment_id,
            automatic.subject_ip,
            automatic.bucket_at,
        ) != (
            alert.family,
            alert.subject_kind,
            alert.device_id,
            alert.capture_segment_id,
            alert.subject_ip,
            alert.bucket_at,
        ):
            raise service.unavailable()
    else:
        automatic = context.session.scalar(
            select(SensorGapIncident)
            .where(
                SensorGapIncident.tenant_id == tenant,
                SensorGapIncident.episode_id == alert.episode_id,
                SensorGapIncident.alert_id == alert.id,
            )
            .limit(1)
        )
        if automatic is None:
            raise service.unavailable()
    try:
        items: list[IncidentView] = []
        if context.session.get(InvestigationRetirement, (tenant, query.kind, automatic.id)) is None:
            original = service.incident_view(context, automatic)
            if position is None or (
                original.created_at,
                original.kind,
                original.id.int,
            ) < (position.at, position.kind, position.id.int):
                items.append(original)
        manual = (
            select(ManualIncident)
            .join(
                ManualIncidentAlert,
                and_(
                    ManualIncidentAlert.tenant_id == tenant,
                    ManualIncidentAlert.case_id == ManualIncident.id,
                ),
            )
            .where(
                ManualIncident.tenant_id == tenant,
                ManualIncidentAlert.kind == query.kind,
                ManualIncidentAlert.alert_id == alert.id,
                active_case(ManualIncident.tenant_id, "manual", ManualIncident.id),
            )
        )
        if position is not None:
            manual = manual.where(
                service.seek(ManualIncident.created_at, ManualIncident.id, "manual", position)
            )
        rows = context.session.scalars(
            manual.order_by(ManualIncident.created_at.desc(), ManualIncident.id.desc()).limit(
                query.limit + 1
            )
        )
        items.extend(service.incident_view(context, row) for row in rows)
        result, cursor = service.finish(context, items, query, binding)
        return IncidentPage(items=result, next_cursor=cursor)
    except ValidationError:
        raise service.unavailable() from None
