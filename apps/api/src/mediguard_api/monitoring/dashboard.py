"""Selected tenant aggregates; failure never becomes an invented empty dashboard."""

from datetime import UTC, datetime, timedelta

from pydantic import ValidationError
from sqlalchemy import and_, func, or_, select

from mediguard_api.auth.dependencies import AuthContext
from mediguard_api.detection.gap_models import SensorGapAlert, SensorGapIncident
from mediguard_api.detection.models import NetworkAlert, NetworkIncident
from mediguard_api.errors import ApiError
from mediguard_api.ingestion.models import NetworkEvent
from mediguard_api.inventory.models import Device
from mediguard_api.investigations.models import ManualIncident
from mediguard_api.investigations.retirement import active_case
from mediguard_api.investigations.service import deadline
from mediguard_api.monitoring.schemas import (
    AlertTotals,
    EventTotals,
    IncidentTotals,
    InventoryTotals,
    MonitoringSummary,
    SensorTotals,
)
from mediguard_api.retention.guards import source_is_active
from mediguard_api.sensors.models import Sensor, SensorCredential
from mediguard_api.signals.models import SignalAlert, SignalIncident


def unavailable() -> ApiError:
    return ApiError(503, "summary_unavailable", "Monitoring summary is unavailable")


def inventory(context: AuthContext) -> InventoryTotals:
    row = context.session.execute(
        select(
            func.count().label("registered"),
            func.count().filter(Device.archived_at.is_(None)).label("active"),
            func.count().filter(Device.archived_at.is_not(None)).label("archived"),
        ).where(Device.tenant_id == context.identity.scope.tenant_id)
    ).one()
    return InventoryTotals.model_validate(row._mapping)


def sensors(context: AuthContext, now: datetime) -> SensorTotals:
    tenant = context.identity.scope.tenant_id
    basis = func.coalesce(Sensor.last_seen_at, Sensor.created_at)
    uncertain = or_(
        basis > now,
        and_(SensorCredential.id.is_not(None), SensorCredential.created_at > now),
    )
    cutoff = now - timedelta(seconds=180)
    recent = and_(~uncertain, Sensor.last_seen_at.is_not(None), basis >= cutoff)
    stale = and_(~uncertain, basis < cutoff)
    unknown = or_(uncertain, and_(Sensor.last_seen_at.is_(None), basis >= cutoff))
    row = context.session.execute(
        select(
            func.count().label("registered"),
            func.count().filter(recent).label("recent_contact"),
            func.count().filter(stale).label("stale_contact"),
            func.count().filter(unknown).label("unknown_contact"),
            func.count().filter(uncertain).label("clock_uncertain"),
            func.max(Sensor.last_seen_at).label("latest_received_at"),
        )
        .select_from(Sensor)
        .outerjoin(
            SensorCredential,
            and_(
                SensorCredential.tenant_id == tenant,
                SensorCredential.sensor_id == Sensor.id,
                SensorCredential.revoked_at.is_(None),
            ),
        )
        .where(Sensor.tenant_id == tenant)
    ).one()
    return SensorTotals.model_validate(row._mapping)


def alerts(context: AuthContext) -> AlertTotals:
    counts: dict[str, int] = {}
    low = medium = 0
    times: list[datetime] = []
    for kind, model in (
        ("network", NetworkAlert),
        ("sensor", SensorGapAlert),
        ("signal", SignalAlert),
    ):
        statement = select(
            func.count(),
            func.count().filter(model.severity == "low"),
            func.count().filter(model.severity == "medium"),
            func.max(model.created_at),
        ).where(model.tenant_id == context.identity.scope.tenant_id)
        if kind == "network":
            statement = statement.where(NetworkAlert.evidence_expiry_id.is_(None))
        elif kind == "signal":
            statement = statement.where(SignalAlert.evidence_expiry_id.is_(None))
        total, part_low, part_medium, latest = context.session.execute(statement).one()
        counts[kind] = total
        low += part_low
        medium += part_medium
        if latest is not None:
            times.append(latest)
    return AlertTotals.model_validate(
        {
            "total": sum(counts.values()),
            **counts,
            "low": low,
            "medium": medium,
            "latest_created_at": max(times) if times else None,
        }
    )


def incidents(context: AuthContext) -> IncidentTotals:
    counts: dict[str, int] = {}
    opened = reviewed = resolved = unassigned = 0
    times: list[datetime] = []
    for kind, model in (
        ("network", NetworkIncident),
        ("sensor", SensorGapIncident),
        ("manual", ManualIncident),
        ("signal", SignalIncident),
    ):
        total, part_open, part_review, part_resolved, part_unassigned, latest = (
            context.session.execute(
                select(
                    func.count(),
                    func.count().filter(model.status == "open"),
                    func.count().filter(model.status == "under_review"),
                    func.count().filter(model.status == "resolved"),
                    func.count().filter(model.assigned_user_id.is_(None)),
                    func.max(model.created_at),
                ).where(
                    model.tenant_id == context.identity.scope.tenant_id,
                    active_case(model.tenant_id, kind, model.id),
                )
            ).one()
        )
        counts[kind] = total
        opened += part_open
        reviewed += part_review
        resolved += part_resolved
        unassigned += part_unassigned
        if latest is not None:
            times.append(latest)
    return IncidentTotals.model_validate(
        {
            "total": sum(counts.values()),
            **counts,
            "open": opened,
            "under_review": reviewed,
            "resolved": resolved,
            "unassigned": unassigned,
            "latest_created_at": max(times) if times else None,
        }
    )


def events(context: AuthContext) -> EventTotals:
    row = context.session.execute(
        select(
            func.count().label("retained"),
            func.count()
            .filter(NetworkEvent.identity_status == "resolved")
            .label("resolved_identity"),
            func.count()
            .filter(NetworkEvent.identity_status == "unknown")
            .label("unknown_identity"),
            func.count()
            .filter(NetworkEvent.identity_status == "ambiguous")
            .label("ambiguous_identity"),
            func.count()
            .filter(NetworkEvent.time_quality == "skew_suspected")
            .label("skew_suspected"),
            func.max(NetworkEvent.observed_at).label("latest_observed_at"),
            func.max(NetworkEvent.received_at).label("latest_received_at"),
            func.count()
            .filter(
                or_(
                    NetworkEvent.source_type != "fixture",
                    NetworkEvent.clock_basis != "registered_fixture",
                    NetworkEvent.service.is_not(None),
                )
            )
            .label("unsupported_profile"),
        ).where(
            NetworkEvent.tenant_id == context.identity.scope.tenant_id,
            source_is_active(NetworkEvent.tenant_id, NetworkEvent.source_session_id),
        )
    ).one()
    values = dict(row._mapping)
    if values.pop("unsupported_profile"):
        raise unavailable()
    return EventTotals.model_validate(values)


def summary(context: AuthContext) -> MonitoringSummary:
    deadline(context)
    now = context.runtime.clock()
    if now.tzinfo is None:
        raise unavailable()
    now = now.astimezone(UTC)
    try:
        return MonitoringSummary(
            as_of=now,
            inventory=inventory(context),
            sensors=sensors(context, now),
            alerts=alerts(context),
            incidents=incidents(context),
            events=events(context),
        )
    except ValidationError:
        raise unavailable() from None
