from typing import cast
from uuid import UUID

from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import InstrumentedAttribute
from sqlalchemy.sql import Select

from mediguard_api import pagination
from mediguard_api.auth.dependencies import AuthContext
from mediguard_api.detection.gap_models import SensorGapAlert, SensorGapEpisode
from mediguard_api.detection.models import NetworkAlert
from mediguard_api.investigations import service
from mediguard_api.investigations.models import ManualIncident, ManualIncidentAlert
from mediguard_api.investigations.retirement import active_case
from mediguard_api.investigations.schemas import (
    AlertPage,
    IncidentQuery,
    Kind,
    ManualIncidentView,
    NetworkAlertView,
    PageQuery,
    SensorAlertView,
    SignalAlertView,
)
from mediguard_api.signals.models import SignalAlert


def linked(
    context: AuthContext, item_id: UUID | InstrumentedAttribute[UUID], kind: Kind
) -> Select[tuple[NetworkAlert | SensorGapAlert | SignalAlert]]:
    tenant = context.identity.scope.tenant_id
    models: dict[str, type[NetworkAlert] | type[SensorGapAlert] | type[SignalAlert]] = {
        "network": NetworkAlert,
        "sensor": SensorGapAlert,
        "signal": SignalAlert,
    }
    model = models[kind]
    statement = (
        select(model)
        .join(
            ManualIncidentAlert,
            and_(
                ManualIncidentAlert.tenant_id == tenant,
                ManualIncidentAlert.kind == kind,
                ManualIncidentAlert.alert_id == model.id,
            ),
        )
        .where(model.tenant_id == tenant, ManualIncidentAlert.case_id == item_id)
    )
    if kind == "network":
        statement = statement.where(NetworkAlert.evidence_expiry_id.is_(None))
    elif kind == "signal":
        statement = statement.where(SignalAlert.evidence_expiry_id.is_(None))
    return cast(Select[tuple[NetworkAlert | SensorGapAlert | SignalAlert]], statement)


def page_rows(
    context: AuthContext, query: IncidentQuery, pos: pagination.Position | None
) -> list[ManualIncidentView]:
    statement = select(ManualIncident).where(
        ManualIncident.tenant_id == context.identity.scope.tenant_id,
        active_case(ManualIncident.tenant_id, "manual", ManualIncident.id),
    )
    for name, operation in (("created_from", "from"), ("created_until", "until")):
        value = getattr(query, name)
        if value is not None:
            statement = statement.where(
                ManualIncident.created_at >= value
                if operation == "from"
                else ManualIncident.created_at < value
            )
    if query.status:
        statement = statement.where(ManualIncident.status == query.status)
    if query.severity:
        statement = statement.where(ManualIncident.severity_max == query.severity)
    if query.rule_id or query.sensor_id or query.device_id:
        choices = []
        if query.rule_id not in {"SYS-001", *service.SIGNAL_RULES}:
            net = linked(context, ManualIncident.id, "network")
            if query.device_id:
                net = net.where(NetworkAlert.device_id == query.device_id)
            if query.rule_id:
                net = net.where(NetworkAlert.rule_id == query.rule_id)
            if query.sensor_id:
                net = net.where(service.matching_sensor(context, NetworkAlert.id, query.sensor_id))
            choices.append(net.exists())
        if query.rule_id in {None, *service.SIGNAL_RULES}:
            signal = linked(context, ManualIncident.id, "signal")
            if query.device_id:
                signal = signal.where(SignalAlert.device_id == query.device_id)
            if query.rule_id:
                signal = signal.where(SignalAlert.rule_id == query.rule_id)
            if query.sensor_id:
                signal = signal.where(
                    service.signal_on_sensor(
                        context.identity.scope.tenant_id, SignalAlert.id, query.sensor_id
                    )
                )
            choices.append(signal.exists())
        if not query.device_id and query.rule_id in {None, "SYS-001"}:
            sensor = linked(context, ManualIncident.id, "sensor")
            if query.sensor_id:
                sensor = sensor.join(
                    SensorGapEpisode,
                    and_(
                        SensorGapEpisode.tenant_id == context.identity.scope.tenant_id,
                        SensorGapEpisode.id == SensorGapAlert.episode_id,
                    ),
                ).where(SensorGapEpisode.sensor_id == query.sensor_id)
            choices.append(sensor.exists())
        if not choices:
            return []
        statement = statement.where(or_(*choices))
    if pos:
        statement = statement.where(
            service.seek(ManualIncident.created_at, ManualIncident.id, "manual", pos)
        )
    return [
        ManualIncidentView.model_validate(row)
        for row in context.session.scalars(
            statement.order_by(ManualIncident.created_at.desc(), ManualIncident.id.desc()).limit(
                query.limit + 1
            )
        )
    ]


def members_page(
    context: AuthContext,
    item: ManualIncident,
    query: PageQuery,
    binding: str,
    pos: pagination.Position | None,
) -> AlertPage:
    items: list[NetworkAlertView | SensorAlertView | SignalAlertView] = []
    total = 0
    maximum = None
    for kind, model in (
        ("network", NetworkAlert),
        ("sensor", SensorGapAlert),
        ("signal", SignalAlert),
    ):
        statement = linked(context, item.id, cast(Kind, kind))
        sub = statement.subquery()
        count, severity = context.session.execute(
            select(func.count(), func.max(sub.c.severity)).select_from(sub)
        ).one()
        total += count
        if severity is not None and (maximum is None or severity > maximum):
            maximum = severity
        if pos:
            statement = statement.where(
                service.seek(model.created_at, model.id, cast(Kind, kind), pos)
            )
        for row in context.session.scalars(
            statement.order_by(model.created_at.desc(), model.id.desc()).limit(query.limit + 1)
        ):
            items.append(service.alert_view(context, cast(service.Alert, row)))
    if total != item.alert_count or maximum != item.severity_max:
        raise service.unavailable()
    selected, cursor = service.finish(context, items, query, binding)
    return AlertPage(items=selected, next_cursor=cursor)
