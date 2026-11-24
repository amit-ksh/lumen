"""Tenant-owned investigative projections, bounded independently of event detail."""

import json
from collections import defaultdict
from collections.abc import Sequence
from datetime import datetime, timedelta
from typing import Any, cast
from uuid import UUID

from pydantic import BaseModel, ValidationError
from sqlalchemy import Select, and_, func, or_, select, text
from sqlalchemy.orm import InstrumentedAttribute, Session
from sqlalchemy.sql.elements import ColumnElement

from mediguard_api import pagination
from mediguard_api.auth.dependencies import AuthContext
from mediguard_api.auth.models import Role
from mediguard_api.baselines.models import (
    BaselineDomain,
    BaselineRevision,
    BaselineState,
)
from mediguard_api.detection.gap_models import SensorGapAlert, SensorGapEpisode, SensorGapIncident
from mediguard_api.detection.models import (
    AlertMatch,
    IncidentAlert,
    NetworkAlert,
    NetworkIncident,
    RuleEvaluation,
)
from mediguard_api.detection.rules import RULE_FAMILY, Observation, evaluate
from mediguard_api.detection.temporal_models import (
    FailureWindowSnapshot,
    FailureWindowWitness,
    WindowAdmission,
)
from mediguard_api.detection.worker import bucket, definition
from mediguard_api.dns.models import DnsObservation
from mediguard_api.errors import ApiError
from mediguard_api.identity.models import IdentityObservation, IdentityRuleEvaluation
from mediguard_api.ingestion.models import NetworkEvent
from mediguard_api.investigations.models import ManualIncident
from mediguard_api.investigations.registry import IncidentKind
from mediguard_api.investigations.retirement import active_case
from mediguard_api.investigations.schemas import (
    AlertBase,
    AlertPage,
    AlertView,
    ConnectionVolume,
    DnsEvidence,
    EvidenceFact,
    EvidencePage,
    FailureSnapshotPage,
    FailureSnapshotView,
    IdentityEvidence,
    IdentityWitness,
    IncidentBase,
    IncidentPage,
    IncidentQuery,
    IncidentView,
    InvestigationQuery,
    Kind,
    ManualIncidentView,
    NetworkAlertView,
    NetworkEvidence,
    NetworkIncidentView,
    PageQuery,
    SearchQuery,
    SensorAlertView,
    SensorEpisodeView,
    SensorEvidence,
    SensorIncidentView,
    SignalAlertView,
    SignalIncidentView,
    TypedPageQuery,
)
from mediguard_api.investigations.workflow_schemas import IncidentPageQuery
from mediguard_api.retention.guards import source_is_active
from mediguard_api.signals.models import (
    SignalAlert,
    SignalAlertEvidence,
    SignalIncident,
    SignalIncidentAlert,
)

Alert = NetworkAlert | SensorGapAlert | SignalAlert
Incident = NetworkIncident | SensorGapIncident | ManualIncident | SignalIncident
SIGNAL_RULES = frozenset(RULE_FAMILY)


def unavailable() -> ApiError:
    return ApiError(503, "evidence_unavailable", "Investigation evidence is incomplete")


def deadline(context: AuthContext) -> None:
    context.session.execute(text("SET LOCAL statement_timeout = '3s'"))


def positive_revision(session: Session, tenant: UUID, event: NetworkEvent) -> BaselineRevision:
    if event.baseline_reason != "active":
        raise unavailable()
    if event.baseline_id is None or event.baseline_revision_id is None:
        raise unavailable()
    revisions = cast(
        dict[tuple[UUID, UUID], BaselineRevision], session.info.setdefault("positive_revisions", {})
    )
    key = (tenant, event.baseline_revision_id)
    if key not in revisions:
        revision = session.scalar(
            select(BaselineRevision).where(
                BaselineRevision.tenant_id == tenant,
                BaselineRevision.id == event.baseline_revision_id,
            )
        )
        if revision is None:
            raise unavailable()
        revisions[key] = revision
    revision = revisions[key]
    if (
        revision.baseline_id != event.baseline_id
        or revision.state is not BaselineState.ACTIVE
        or revision.effective_from > event.observed_at
        or (revision.effective_until is not None and event.observed_at >= revision.effective_until)
    ):
        raise unavailable()
    return revision


def positive_volume(session: Session, tenant: UUID, event: NetworkEvent) -> ConnectionVolume:
    revision = positive_revision(session, tenant, event)
    decision = evaluate(
        "NET-004",
        Observation(
            event.identity_status,
            event.identity_method,
            event.identity_confidence,
            event.baseline_reason,
            event.responder_ip,
            event.responder_port,
            event.transport,
            event.origin_bytes,
            event.response_bytes,
        ),
        frozenset(),
        (),
        revision.connection_byte_limit,
    )
    if decision.outcome != "matched":
        raise unavailable()
    try:
        return ConnectionVolume.model_validate(
            {
                "origin_bytes": event.origin_bytes,
                "response_bytes": event.response_bytes,
                "connection_byte_limit": revision.connection_byte_limit,
            }
        )
    except ValidationError:
        raise unavailable() from None


def positive_fact(
    session: Session, tenant: UUID, event: NetworkEvent, rule_id: str
) -> EvidenceFact:
    if rule_id == "NET-003" and (
        event.transport != "tcp" or event.connection_state not in {"S0", "REJ"}
    ):
        raise unavailable()
    if rule_id == "NET-004":
        positive_volume(session, tenant, event)
    else:
        positive_revision(session, tenant, event)
    try:
        return EvidenceFact.model_validate(event)
    except ValidationError:
        raise unavailable() from None


def positive_match(
    session: Session, tenant: UUID, event: NetworkEvent, alert: NetworkAlert
) -> EvidenceFact:
    if (
        not alert.first_seen_at <= event.observed_at <= alert.last_seen_at
        or bucket(event.observed_at) != alert.bucket_at
    ):
        raise unavailable()
    return positive_fact(session, tenant, event, alert.rule_id)


def positive_reason(evaluation: RuleEvaluation) -> str:
    expected = {
        ("NET-001", 1): "peer_not_approved",
        ("NET-002", 1): "port_transport_not_approved",
        ("NET-003", 1): "failure_threshold",
        ("NET-004", 1): "connection_byte_limit_exceeded",
    }.get((evaluation.rule_id, evaluation.rule_version))
    if expected is None or evaluation.reason != expected:
        raise unavailable()
    return expected


def values(item: object, schema: type[BaseModel]) -> dict[str, object]:
    return {name: getattr(item, name) for name in schema.model_fields if hasattr(item, name)}


def rule(session: Session, rule_id: str, version: int, digest: str) -> None:
    # Global rule catalog is intentionally not tenant-owned. Cache only in this
    # request's Session; every resource row must still bind the same digest.
    verified = cast(dict[tuple[str, int], str], session.info.setdefault("read_specs", {}))
    key = rule_id, version
    if key not in verified:
        try:
            verified[key] = definition(session, rule_id, version).spec_sha256
        except ValueError:
            raise unavailable() from None
    if verified[key] != digest:
        raise unavailable()


def episode(context: AuthContext, identifier: UUID) -> SensorGapEpisode:
    result = context.session.scalar(
        select(SensorGapEpisode).where(
            SensorGapEpisode.tenant_id == context.identity.scope.tenant_id,
            SensorGapEpisode.id == identifier,
        )
    )
    if result is None:
        raise unavailable()
    rule(context.session, result.rule_id, result.rule_version, result.spec_sha256)
    return result


def alert_view(
    context: AuthContext, item: Alert
) -> NetworkAlertView | SensorAlertView | SignalAlertView:
    if isinstance(item, NetworkAlert):
        rule(context.session, item.rule_id, item.rule_version, item.spec_sha256)
        return NetworkAlertView.model_validate(item)
    if isinstance(item, SignalAlert):
        rule(context.session, item.rule_id, item.rule_version, item.spec_sha256)
        return SignalAlertView.model_validate(item)
    gap = episode(context, item.episode_id)
    return SensorAlertView.model_validate(
        {**values(item, SensorAlertView), "spec_sha256": gap.spec_sha256, "episode": gap}
    )


def incident_view(
    context: AuthContext, item: Incident
) -> NetworkIncidentView | SensorIncidentView | ManualIncidentView | SignalIncidentView:
    if isinstance(item, ManualIncident):
        return ManualIncidentView.model_validate(item)
    if isinstance(item, SignalIncident):
        return SignalIncidentView.model_validate(item)
    if isinstance(item, NetworkIncident):
        return NetworkIncidentView.model_validate(item)
    gap = episode(context, item.episode_id)
    return SensorIncidentView.model_validate({**values(item, SensorIncidentView), "episode": gap})


def load_alert(context: AuthContext, kind: Kind, identifier: UUID) -> Alert:
    alert_models: dict[Kind, type[Alert]] = {
        "network": NetworkAlert,
        "sensor": SensorGapAlert,
        "signal": SignalAlert,
    }
    model = alert_models[kind]
    statement = select(model).where(
        model.tenant_id == context.identity.scope.tenant_id, model.id == identifier
    )
    if kind == "network":
        statement = statement.where(NetworkAlert.evidence_expiry_id.is_(None))
    elif kind == "signal":
        statement = statement.where(SignalAlert.evidence_expiry_id.is_(None))
    result = context.session.scalar(statement)
    if result is None:
        raise ApiError(404, "alert_not_found", "Alert not found")
    return cast(Alert, result)


def load_incident(context: AuthContext, kind: IncidentKind, identifier: UUID) -> Incident:
    models: dict[IncidentKind, type[Incident]] = {
        "network": NetworkIncident,
        "sensor": SensorGapIncident,
        "manual": ManualIncident,
        "signal": SignalIncident,
    }
    model = models[kind]
    result = context.session.scalar(
        select(model).where(
            model.tenant_id == context.identity.scope.tenant_id,
            model.id == identifier,
            active_case(model.tenant_id, kind, model.id),
        )
    )
    if result is None:
        raise ApiError(404, "incident_not_found", "Incident not found")
    return cast(Incident, result)


def position(
    context: AuthContext, query: PageQuery, purpose: str, parent: tuple[str, str] | None = None
) -> tuple[str, pagination.Position | None]:
    proofs = context.runtime.proofs
    assert proofs is not None
    filters = query.model_dump_json(exclude={"limit", "after"})
    if isinstance(query, SearchQuery):
        # Preserve the prior kind-first wire context when sharing the new
        # common filter base between two-kind alerts and three-kind incidents.
        fields = query.model_dump(mode="json", exclude={"limit", "after"})
        fields = {"kind": fields.pop("kind"), **fields}
        filters = json.dumps(fields, separators=(",", ":"), ensure_ascii=False)
    binding = pagination.binding(
        proofs,
        context.identity.scope.tenant_id,
        context.identity.user.id,
        purpose,
        str(parent) + filters,
    )
    result = pagination.decode(proofs, binding, query.after) if query.after else None
    if result is not None and result.kind is None:
        raise ApiError(422, "invalid_cursor", "Page cursor is invalid for this request")
    return binding, result


def seek(
    at: InstrumentedAttribute[datetime],
    identifier: InstrumentedAttribute[UUID],
    kind: IncidentKind,
    pos: pagination.Position,
) -> ColumnElement[bool]:
    assert pos.kind is not None
    if kind < pos.kind:
        return at <= pos.at
    if kind > pos.kind:
        return at < pos.at
    return or_(at < pos.at, and_(at == pos.at, identifier < pos.id))


def finish[T: AlertBase | IncidentBase | ManualIncidentView | SignalAlertView](
    context: AuthContext, items: list[T], query: PageQuery, binding: str
) -> tuple[tuple[T, ...], str | None]:
    items.sort(key=lambda item: (item.created_at, item.kind, item.id.int), reverse=True)
    cursor = None
    if len(items) > query.limit:
        last = items[query.limit - 1]
        assert context.runtime.proofs is not None
        cursor = pagination.encode(
            context.runtime.proofs, binding, last.created_at, last.id, kind=last.kind
        )
    return tuple(items[: query.limit]), cursor


def matching_sensor(
    context: AuthContext, alert_id: InstrumentedAttribute[UUID], sensor: UUID
) -> ColumnElement[bool]:
    tenant = context.identity.scope.tenant_id
    return (
        select(AlertMatch.evaluation_id)
        .join(
            RuleEvaluation,
            and_(RuleEvaluation.tenant_id == tenant, RuleEvaluation.id == AlertMatch.evaluation_id),
        )
        .join(
            NetworkEvent,
            and_(NetworkEvent.tenant_id == tenant, NetworkEvent.id == RuleEvaluation.event_id),
        )
        .where(
            AlertMatch.tenant_id == tenant,
            AlertMatch.alert_id == alert_id,
            NetworkEvent.sensor_id == sensor,
        )
        .exists()
    )


def signal_filters(
    statement: Select[Any],
    tenant: UUID,
    query: InvestigationQuery | IncidentQuery,
    *,
    incidents: bool,
) -> Select[Any]:
    """Device, rule and sensor filters for the signal branch (same tenant scope as the others)."""
    if incidents:
        member = (
            select(SignalIncidentAlert.alert_id)
            .join(
                SignalAlert,
                and_(
                    SignalAlert.tenant_id == tenant,
                    SignalAlert.id == SignalIncidentAlert.alert_id,
                ),
            )
            .where(
                SignalIncidentAlert.tenant_id == tenant,
                SignalIncidentAlert.incident_id == SignalIncident.id,
            )
        )
        if query.device_id is not None:
            statement = statement.where(SignalIncident.device_id == query.device_id)
        if query.rule_id:
            member = member.where(SignalAlert.rule_id == query.rule_id)
        if query.sensor_id:
            member = member.where(signal_on_sensor(tenant, SignalAlert.id, query.sensor_id))
        if query.rule_id or query.sensor_id:
            statement = statement.where(member.exists())
        return statement
    # Alerts of an expired group keep their facts but leave the live alert list (as NET does).
    statement = statement.where(SignalAlert.evidence_expiry_id.is_(None))
    if query.device_id is not None:
        statement = statement.where(SignalAlert.device_id == query.device_id)
    if query.rule_id:
        statement = statement.where(SignalAlert.rule_id == query.rule_id)
    if query.sensor_id:
        statement = statement.where(signal_on_sensor(tenant, SignalAlert.id, query.sensor_id))
    return statement


def signal_on_sensor(
    tenant: UUID, alert_id: InstrumentedAttribute[UUID], sensor: UUID
) -> ColumnElement[bool]:
    dns = (
        select(SignalAlertEvidence.id)
        .join(
            DnsObservation,
            and_(
                DnsObservation.tenant_id == tenant,
                DnsObservation.id == SignalAlertEvidence.dns_observation_id,
            ),
        )
        .where(
            SignalAlertEvidence.tenant_id == tenant,
            SignalAlertEvidence.alert_id == alert_id,
            DnsObservation.sensor_id == sensor,
        )
        .exists()
    )
    identity = (
        select(SignalAlertEvidence.id)
        .join(
            IdentityRuleEvaluation,
            and_(
                IdentityRuleEvaluation.tenant_id == tenant,
                IdentityRuleEvaluation.id == SignalAlertEvidence.identity_evaluation_id,
            ),
        )
        .join(
            IdentityObservation,
            and_(
                IdentityObservation.tenant_id == tenant,
                IdentityObservation.id == IdentityRuleEvaluation.observation_id,
            ),
        )
        .where(
            SignalAlertEvidence.tenant_id == tenant,
            SignalAlertEvidence.alert_id == alert_id,
            IdentityObservation.sensor_id == sensor,
        )
        .exists()
    )
    return or_(dns, identity)


def search(
    context: AuthContext, query: InvestigationQuery | IncidentQuery, *, incidents: bool
) -> AlertPage | IncidentPage:
    deadline(context)
    binding, pos = position(context, query, "incidents-v1" if incidents else "alerts-v1")
    tenant = context.identity.scope.tenant_id
    alert_items: list[NetworkAlertView | SensorAlertView | SignalAlertView] = []
    incident_items: list[
        NetworkIncidentView | SensorIncidentView | ManualIncidentView | SignalIncidentView
    ] = []
    if incidents and isinstance(query, IncidentQuery) and query.kind in {None, "manual"}:
        from mediguard_api.investigations.manual_reads import page_rows

        incident_items.extend(page_rows(context, query, pos))
    for kind in ("network", "sensor", "signal"):
        if query.kind is not None and query.kind != kind:
            continue
        if kind == "sensor" and (query.device_id or query.rule_id not in {None, "SYS-001"}):
            continue
        if kind == "network" and query.rule_id in {"SYS-001", *SIGNAL_RULES}:
            continue
        if kind == "signal" and query.rule_id not in {None, *SIGNAL_RULES}:
            continue
        model: type[Incident] | type[Alert]
        incident_models: dict[str, type[Incident]] = {
            "network": NetworkIncident,
            "sensor": SensorGapIncident,
            "signal": SignalIncident,
        }
        alert_models: dict[str, type[Alert]] = {
            "network": NetworkAlert,
            "sensor": SensorGapAlert,
            "signal": SignalAlert,
        }
        model = incident_models[kind] if incidents else alert_models[kind]
        statement: Select[Any] = select(model).where(model.tenant_id == tenant)
        if incidents:
            statement = statement.where(active_case(model.tenant_id, kind, model.id))
        if query.created_from is not None:
            statement = statement.where(model.created_at >= query.created_from)
        if query.created_until is not None:
            statement = statement.where(model.created_at < query.created_until)
        if query.severity is not None:
            column = getattr(model, "severity_max" if incidents else "severity")
            statement = statement.where(column == query.severity)
        if isinstance(query, IncidentQuery) and query.status is not None:
            status_column = {
                "network": NetworkIncident.status,
                "sensor": SensorGapIncident.status,
                "signal": SignalIncident.status,
            }[kind]
            statement = statement.where(status_column == query.status)
        if kind == "network":
            if query.device_id is not None:
                device_column = NetworkIncident.device_id if incidents else NetworkAlert.device_id
                statement = statement.where(device_column == query.device_id)
            if incidents and (query.rule_id or query.sensor_id):
                membership = (
                    select(IncidentAlert.alert_id)
                    .join(
                        NetworkAlert,
                        and_(
                            NetworkAlert.tenant_id == tenant,
                            NetworkAlert.id == IncidentAlert.alert_id,
                        ),
                    )
                    .where(IncidentAlert.tenant_id == tenant, IncidentAlert.incident_id == model.id)
                )
                if query.rule_id:
                    membership = membership.where(NetworkAlert.rule_id == query.rule_id)
                if query.sensor_id:
                    membership = membership.where(
                        matching_sensor(context, NetworkAlert.id, query.sensor_id)
                    )
                statement = statement.where(membership.exists())
            elif not incidents:
                statement = statement.where(NetworkAlert.evidence_expiry_id.is_(None))
                if query.rule_id:
                    statement = statement.where(NetworkAlert.rule_id == query.rule_id)
                if query.sensor_id:
                    statement = statement.where(
                        matching_sensor(context, NetworkAlert.id, query.sensor_id)
                    )
        elif kind == "signal":
            statement = signal_filters(statement, tenant, query, incidents=incidents)
        elif query.sensor_id:
            statement = statement.where(
                select(SensorGapEpisode.id)
                .where(
                    SensorGapEpisode.tenant_id == tenant,
                    SensorGapEpisode.id
                    == (SensorGapIncident.episode_id if incidents else SensorGapAlert.episode_id),
                    SensorGapEpisode.sensor_id == query.sensor_id,
                )
                .exists()
            )
        if pos is not None:
            statement = statement.where(seek(model.created_at, model.id, kind, pos))
        rows = context.session.scalars(
            statement.order_by(model.created_at.desc(), model.id.desc()).limit(query.limit + 1)
        ).all()
        for item in rows:
            if incidents:
                incident_items.append(incident_view(context, cast(Incident, item)))
            else:
                alert_items.append(alert_view(context, cast(Alert, item)))
    if incidents:
        items, cursor = finish(context, incident_items, query, binding)
        return IncidentPage(items=items, next_cursor=cursor)
    alerts, cursor = finish(context, alert_items, query, binding)
    return AlertPage(items=alerts, next_cursor=cursor)


def alert_detail(context: AuthContext, kind: Kind, identifier: UUID) -> AlertView:
    deadline(context)
    return alert_view(context, load_alert(context, kind, identifier))


def incident_detail(context: AuthContext, kind: IncidentKind, identifier: UUID) -> IncidentView:
    deadline(context)
    return incident_view(context, load_incident(context, kind, identifier))


def network_match_rows(
    tenant: UUID, *, retained_positive_expiry: UUID | None = None
) -> Select[RuleEvaluation, NetworkEvent]:
    return (
        select(RuleEvaluation, NetworkEvent)
        .select_from(RuleEvaluation)
        .join(
            NetworkEvent,
            and_(NetworkEvent.tenant_id == tenant, NetworkEvent.id == RuleEvaluation.event_id),
        )
        .join(
            AlertMatch,
            and_(AlertMatch.tenant_id == tenant, AlertMatch.evaluation_id == RuleEvaluation.id),
        )
        .join(
            NetworkAlert,
            and_(NetworkAlert.tenant_id == tenant, NetworkAlert.id == AlertMatch.alert_id),
        )
        .where(
            RuleEvaluation.tenant_id == tenant,
            AlertMatch.device_id == NetworkAlert.device_id,
            RuleEvaluation.outcome == "matched",
            RuleEvaluation.rule_id == NetworkAlert.rule_id,
            RuleEvaluation.rule_version == NetworkAlert.rule_version,
            RuleEvaluation.spec_sha256 == NetworkAlert.spec_sha256,
            NetworkEvent.device_id == NetworkAlert.device_id,
            NetworkEvent.responder_ip == NetworkAlert.responder_ip,
            NetworkEvent.responder_port == NetworkAlert.responder_port,
            NetworkEvent.transport == NetworkAlert.transport,
            or_(
                NetworkAlert.rule_id != "NET-003",
                select(WindowAdmission.event_id)
                .where(
                    WindowAdmission.tenant_id == tenant,
                    WindowAdmission.event_id == NetworkEvent.id,
                    WindowAdmission.source_session_id == NetworkEvent.source_session_id,
                    WindowAdmission.status == "eligible",
                )
                .correlate_except(WindowAdmission)
                .exists(),
            ),
            source_is_active(
                NetworkEvent.tenant_id,
                NetworkEvent.source_session_id,
                retained_positive_expiry=retained_positive_expiry,
            ),
        )
    )


def evidence(context: AuthContext, identifier: UUID, query: TypedPageQuery) -> EvidencePage:
    deadline(context)
    item = load_alert(context, query.kind, identifier)
    alert_view(context, item)  # Verify original rule catalog/digest before evidence.
    binding, pos = position(context, query, "alert-evidence-v1", (query.kind, str(identifier)))
    tenant = context.identity.scope.tenant_id
    if isinstance(item, SensorGapAlert):
        if pos is not None:
            raise ApiError(422, "invalid_cursor", "Page cursor is invalid for this request")
        return EvidencePage(
            items=(
                SensorEvidence(
                    episode=SensorEpisodeView.model_validate(episode(context, item.episode_id))
                ),
            ),
            next_cursor=None,
            total_matches=1,
        )
    if isinstance(item, SignalAlert):
        return signal_evidence(context, item, query, binding, pos)
    statement = network_match_rows(tenant).where(NetworkAlert.id == item.id)
    count = context.session.scalar(select(func.count()).select_from(statement.subquery()))
    if count != item.match_count:
        raise unavailable()
    if pos is not None:
        statement = statement.where(seek(NetworkEvent.observed_at, NetworkEvent.id, "network", pos))
    rows = context.session.execute(
        statement.order_by(NetworkEvent.observed_at.desc(), NetworkEvent.id.desc()).limit(
            query.limit + 1
        )
    ).all()
    cursor = None
    if len(rows) > query.limit:
        last = rows[query.limit - 1][1]
        assert context.runtime.proofs is not None
        cursor = pagination.encode(
            context.runtime.proofs, binding, last.observed_at, last.id, kind="network"
        )
    return EvidencePage(
        items=tuple(
            NetworkEvidence.model_validate(
                {
                    "evaluation_id": evaluation.id,
                    "reason": positive_reason(evaluation),
                    "event": positive_match(context.session, tenant, event, item),
                    "volume": positive_volume(context.session, tenant, event)
                    if item.rule_id == "NET-004" and context.identity.user.role is not Role.VIEWER
                    else None,
                }
            )
            for evaluation, event in rows[: query.limit]
        ),
        next_cursor=cursor,
        total_matches=count,
    )


def signal_evidence(
    context: AuthContext,
    item: SignalAlert,
    query: TypedPageQuery,
    binding: str,
    pos: pagination.Position | None,
) -> EvidencePage:
    """Matched observations behind a signal alert; names and MACs only for analyst and admin."""
    if item.family == "identity":
        return identity_evidence(context, item, query, binding, pos)
    tenant = context.identity.scope.tenant_id
    withheld = context.identity.user.role is Role.VIEWER
    statement = (
        select(DnsObservation)
        .join(
            SignalAlertEvidence,
            and_(
                SignalAlertEvidence.tenant_id == tenant,
                SignalAlertEvidence.dns_observation_id == DnsObservation.id,
            ),
        )
        .where(
            DnsObservation.tenant_id == tenant,
            SignalAlertEvidence.alert_id == item.id,
            SignalAlertEvidence.rule_id == item.rule_id,
            SignalAlertEvidence.rule_version == item.rule_version,
            DnsObservation.eval_outcome == "matched",
            DnsObservation.eval_reason == "domain_not_approved",
            DnsObservation.rule_id == item.rule_id,
            DnsObservation.rule_version == item.rule_version,
            DnsObservation.rule_spec_sha256 == item.spec_sha256,
            DnsObservation.device_id == item.device_id,
        )
    )
    count = context.session.scalar(select(func.count()).select_from(statement.subquery()))
    if count != item.match_count:
        raise unavailable()
    if pos is not None:
        statement = statement.where(
            seek(DnsObservation.observed_at, DnsObservation.id, "signal", pos)
        )
    rows = context.session.scalars(
        statement.order_by(DnsObservation.observed_at.desc(), DnsObservation.id.desc()).limit(
            query.limit + 1
        )
    ).all()
    cursor = None
    if len(rows) > query.limit:
        last = rows[query.limit - 1]
        assert context.runtime.proofs is not None
        cursor = pagination.encode(
            context.runtime.proofs, binding, last.observed_at, last.id, kind="signal"
        )
    selected = rows[: query.limit]
    revisions = {
        row.id: row
        for row in context.session.scalars(
            select(BaselineRevision).where(
                BaselineRevision.tenant_id == tenant,
                BaselineRevision.id.in_({row.baseline_revision_id for row in selected}),
            )
        )
    }
    suffixes: defaultdict[UUID, list[str]] = defaultdict(list)
    if selected and not withheld:
        for revision_id, suffix in context.session.execute(
            select(BaselineDomain.revision_id, BaselineDomain.suffix)
            .where(
                BaselineDomain.tenant_id == tenant,
                BaselineDomain.revision_id.in_(list(revisions)),
            )
            .order_by(BaselineDomain.revision_id, BaselineDomain.suffix)
            .limit(2501)
        ):
            suffixes[revision_id].append(suffix)
    items = []
    for row in selected:
        revision = revisions.get(row.baseline_revision_id) if row.baseline_revision_id else None
        if (
            revision is None
            or row.device_id is None
            or row.mapping_id is None
            or row.mapping_revision_id is None
            or row.identity_method != "static_ip"
            or row.identity_confidence != "high"
            or row.baseline_reason != "active"
        ):
            raise unavailable()
        try:
            items.append(
                DnsEvidence.model_validate(
                    {
                        **values(row, DnsEvidence),
                        "observation_id": row.id,
                        "reason": "domain_not_approved",
                        "names_withheld": withheld,
                        "baseline_version": revision.version,
                        "baseline_state": revision.state.value,
                        "baseline_erased": revision.erasure_id is not None,
                        "query": None if withheld else row.query,
                        "answers": None if withheld else tuple(row.answers),
                        "approved_domains": None if withheld else tuple(suffixes[revision.id]),
                    }
                )
            )
        except ValidationError:
            raise unavailable() from None
    return EvidencePage(items=tuple(items), next_cursor=cursor, total_matches=count)


def identity_evidence(
    context: AuthContext,
    item: SignalAlert,
    query: TypedPageQuery,
    binding: str,
    pos: pagination.Position | None,
) -> EvidencePage:
    """Matched ID-001/ID-002 decisions with their frozen witness; MACs withheld from viewers."""
    tenant = context.identity.scope.tenant_id
    withheld = context.identity.user.role is Role.VIEWER
    statement = (
        select(IdentityRuleEvaluation, IdentityObservation)
        .join(
            SignalAlertEvidence,
            and_(
                SignalAlertEvidence.tenant_id == tenant,
                SignalAlertEvidence.identity_evaluation_id == IdentityRuleEvaluation.id,
            ),
        )
        .join(
            IdentityObservation,
            and_(
                IdentityObservation.tenant_id == tenant,
                IdentityObservation.id == IdentityRuleEvaluation.observation_id,
            ),
        )
        .where(
            IdentityRuleEvaluation.tenant_id == tenant,
            SignalAlertEvidence.alert_id == item.id,
            SignalAlertEvidence.rule_id == item.rule_id,
            SignalAlertEvidence.rule_version == item.rule_version,
            IdentityRuleEvaluation.eval_outcome == "matched",
            IdentityRuleEvaluation.rule_id == item.rule_id,
            IdentityRuleEvaluation.rule_version == item.rule_version,
            IdentityRuleEvaluation.rule_spec_sha256 == item.spec_sha256,
        )
    )
    count = context.session.scalar(select(func.count()).select_from(statement.subquery()))
    if count != item.match_count:
        raise unavailable()
    if pos is not None:
        statement = statement.where(
            seek(IdentityObservation.observed_at, IdentityRuleEvaluation.id, "signal", pos)
        )
    rows = context.session.execute(
        statement.order_by(
            IdentityObservation.observed_at.desc(), IdentityRuleEvaluation.id.desc()
        ).limit(query.limit + 1)
    ).all()
    cursor = None
    if len(rows) > query.limit:
        evaluation, observation = rows[query.limit - 1]
        assert context.runtime.proofs is not None
        cursor = pagination.encode(
            context.runtime.proofs, binding, observation.observed_at, evaluation.id, kind="signal"
        )
    items = []
    for evaluation, observation in rows[: query.limit]:
        witness = evaluation.witness
        if witness is None:
            raise unavailable()
        try:
            if evaluation.rule_id == "ID-001":
                claims = [
                    IdentityWitness(
                        observation_id=UUID(str(witness["prior_observation_id"])),
                        observation_kind=cast(Any, observation.observation_kind),
                        observed_at=datetime.fromisoformat(str(witness["prior_observed_at"])),
                        mac=None if withheld else observation.mac,
                    )
                ]
                prior_address = witness["prior_address"]
                window = None
                reason = "bound_mac_new_address"
            else:
                claims = [
                    IdentityWitness(
                        observation_id=UUID(str(claim["observation_id"])),
                        observation_kind=cast(Any, claim["observation_kind"]),
                        observed_at=datetime.fromisoformat(str(claim["observed_at"])),
                        mac=None if withheld else str(claim["mac"]),
                    )
                    for claim in witness["claims"]
                ]
                prior_address = None
                window = 60
                reason = "address_claimed_by_multiple_macs"
            items.append(
                IdentityEvidence.model_validate(
                    {
                        **values(observation, IdentityEvidence),
                        "evaluation_id": evaluation.id,
                        "observation_id": observation.id,
                        "rule_id": evaluation.rule_id,
                        "reason": reason,
                        "macs_withheld": withheld,
                        "address": observation.ip,
                        "binding_revision_id": evaluation.binding_revision_id,
                        "device_id": evaluation.device_id,
                        "prior_address": prior_address,
                        "window_seconds": window,
                        "mac": None if withheld else observation.mac,
                        "witnesses": tuple(claims),
                    }
                )
            )
        except (ValidationError, KeyError, ValueError):
            raise unavailable() from None
    return EvidencePage(items=tuple(items), next_cursor=cursor, total_matches=count)


def snapshots(context: AuthContext, identifier: UUID, query: TypedPageQuery) -> FailureSnapshotPage:
    deadline(context)
    item = load_alert(context, query.kind, identifier)
    alert_view(context, item)
    binding, pos = position(context, query, "failure-snapshots-v1", (query.kind, str(identifier)))
    if not isinstance(item, NetworkAlert) or item.rule_id != "NET-003":
        if pos is not None:
            raise ApiError(422, "invalid_cursor", "Page cursor is invalid for this request")
        return FailureSnapshotPage(applicable=False, items=(), next_cursor=None)
    tenant = context.identity.scope.tenant_id
    statement = (
        select(FailureWindowSnapshot)
        .join(
            AlertMatch,
            and_(
                AlertMatch.tenant_id == tenant,
                AlertMatch.evaluation_id == FailureWindowSnapshot.evaluation_id,
            ),
        )
        .where(
            FailureWindowSnapshot.tenant_id == tenant,
            AlertMatch.alert_id == item.id,
            FailureWindowSnapshot.device_id == item.device_id,
            source_is_active(
                FailureWindowSnapshot.tenant_id, FailureWindowSnapshot.source_session_id
            ),
        )
    )
    # Every positive match needs at least one original positive snapshot.
    # Count from the scoped derived table, never the unscoped underlying table.
    sub = statement.subquery()
    covered = context.session.scalar(select(func.count(func.distinct(sub.c.evaluation_id))))
    if covered != item.match_count:
        raise unavailable()
    if pos is not None:
        statement = statement.where(
            seek(FailureWindowSnapshot.recorded_at, FailureWindowSnapshot.id, "network", pos)
        )
    rows = context.session.scalars(
        statement.order_by(
            FailureWindowSnapshot.recorded_at.desc(), FailureWindowSnapshot.id.desc()
        ).limit(query.limit + 1)
    ).all()
    cursor = None
    if len(rows) > query.limit:
        last = rows[query.limit - 1]
        assert context.runtime.proofs is not None
        cursor = pagination.encode(
            context.runtime.proofs, binding, last.recorded_at, last.id, kind="network"
        )
    return FailureSnapshotPage(
        applicable=True,
        items=failure_snapshot_items(context.session, tenant, item, rows[: query.limit]),
        next_cursor=cursor,
    )


def failure_snapshot_items(
    session: Session,
    tenant: UUID,
    item: NetworkAlert,
    selected: Sequence[FailureWindowSnapshot],
) -> tuple[FailureSnapshotView, ...]:
    witnesses: dict[UUID, list[tuple[int, NetworkEvent]]] = defaultdict(list)
    if selected:
        entries = session.execute(
            select(FailureWindowWitness, NetworkEvent)
            .join(
                NetworkEvent,
                and_(
                    NetworkEvent.tenant_id == tenant,
                    NetworkEvent.id == FailureWindowWitness.event_id,
                    NetworkEvent.source_session_id == FailureWindowWitness.source_session_id,
                    NetworkEvent.device_id == FailureWindowWitness.device_id,
                ),
            )
            .where(
                FailureWindowWitness.tenant_id == tenant,
                FailureWindowWitness.snapshot_id.in_([row.id for row in selected]),
            )
            .order_by(FailureWindowWitness.snapshot_id, FailureWindowWitness.position)
            .limit(501)
        ).all()
        for witness, event in entries:
            witnesses[witness.snapshot_id].append((witness.position, event))
    evaluations = {
        evaluation.id: evaluation
        for evaluation in session.scalars(
            select(RuleEvaluation).where(
                RuleEvaluation.tenant_id == tenant,
                RuleEvaluation.id.in_([row.evaluation_id for row in selected]),
            )
        )
    }
    event_ids = {row.anchor_event_id for row in selected}
    event_ids.update(event.id for sample in witnesses.values() for _, event in sample)
    eligible = set(
        session.execute(
            select(WindowAdmission.event_id, WindowAdmission.source_session_id).where(
                WindowAdmission.tenant_id == tenant,
                WindowAdmission.source_session_id.in_([row.source_session_id for row in selected]),
                WindowAdmission.event_id.in_(event_ids),
                WindowAdmission.status == "eligible",
            )
        ).all()
    )
    result = []
    for row in selected:
        evaluation = evaluations.get(row.evaluation_id)
        if (
            evaluation is None
            or evaluation.event_id != row.anchor_event_id
            or evaluation.device_id != row.device_id
            or evaluation.rule_id != item.rule_id
            or evaluation.rule_version != item.rule_version
            or evaluation.spec_sha256 != item.spec_sha256
            or evaluation.outcome != "matched"
            or positive_reason(evaluation) != "failure_threshold"
        ):
            raise unavailable()
        anchor = session.scalar(
            select(NetworkEvent).where(
                NetworkEvent.tenant_id == tenant,
                NetworkEvent.id == row.anchor_event_id,
                NetworkEvent.source_session_id == row.source_session_id,
                NetworkEvent.device_id == row.device_id,
            )
        )
        sample = witnesses[row.id]
        if (
            anchor is None
            or [n for n, _ in sample] != list(range(5))
            or len({e.id for _, e in sample}) != 5
            or (anchor.id, row.source_session_id) not in eligible
            or any((event.id, row.source_session_id) not in eligible for _, event in sample)
            or (row.qualifying_count == 5 and anchor.id not in {event.id for _, event in sample})
        ):
            raise unavailable()
        if (
            anchor.responder_ip != item.responder_ip
            or anchor.responder_port != item.responder_port
            or anchor.transport != item.transport
            or anchor.connection_state not in {"S0", "REJ"}
        ):
            raise unavailable()
        for _, event in sample:
            if (
                event.source_session_id != row.source_session_id
                or event.device_id != row.device_id
                or event.responder_ip != anchor.responder_ip
                or event.responder_port != anchor.responder_port
                or event.transport != "tcp"
                or event.connection_state not in {"S0", "REJ"}
                or not anchor.observed_at - timedelta(seconds=60)
                < event.observed_at
                <= anchor.observed_at
            ):
                raise unavailable()
        result.append(
            FailureSnapshotView.model_validate(
                {
                    **values(row, FailureSnapshotView),
                    "anchor": positive_match(session, tenant, anchor, item),
                    "witnesses": tuple(
                        positive_fact(session, tenant, event, item.rule_id) for _, event in sample
                    ),
                }
            )
        )
    return tuple(result)


def members(
    context: AuthContext, identifier: UUID, query: TypedPageQuery | IncidentPageQuery
) -> AlertPage:
    deadline(context)
    item = load_incident(context, query.kind, identifier)
    incident_view(context, item)
    binding, pos = position(context, query, "incident-alerts-v1", (query.kind, str(identifier)))
    if isinstance(item, ManualIncident):
        from mediguard_api.investigations.manual_reads import members_page

        return members_page(context, item, query, binding, pos)
    if isinstance(item, SensorGapIncident):
        if pos is not None:
            raise ApiError(422, "invalid_cursor", "Page cursor is invalid for this request")
        alert = load_alert(context, "sensor", item.alert_id)
        if not isinstance(alert, SensorGapAlert) or alert.episode_id != item.episode_id:
            raise unavailable()
        return AlertPage(items=(alert_view(context, alert),), next_cursor=None)
    tenant = context.identity.scope.tenant_id
    if isinstance(item, SignalIncident):
        return signal_members(context, item, query, binding, pos)
    statement = (
        select(NetworkAlert)
        .join(
            IncidentAlert,
            and_(IncidentAlert.tenant_id == tenant, IncidentAlert.alert_id == NetworkAlert.id),
        )
        .where(
            NetworkAlert.tenant_id == tenant,
            IncidentAlert.incident_id == item.id,
            NetworkAlert.device_id == item.device_id,
            NetworkAlert.responder_ip == item.responder_ip,
            NetworkAlert.responder_port == item.responder_port,
            NetworkAlert.transport == item.transport,
            NetworkAlert.bucket_at == item.bucket_at,
            NetworkAlert.evidence_expiry_id.is_(None),
        )
    )
    count = context.session.scalar(select(func.count()).select_from(statement.subquery()))
    if count != item.alert_count:
        raise unavailable()
    if pos is not None:
        statement = statement.where(seek(NetworkAlert.created_at, NetworkAlert.id, "network", pos))
    rows = context.session.scalars(
        statement.order_by(NetworkAlert.created_at.desc(), NetworkAlert.id.desc()).limit(
            query.limit + 1
        )
    ).all()
    items = [alert_view(context, row) for row in rows]
    results, cursor = finish(context, items, query, binding)
    return AlertPage(items=results, next_cursor=cursor)


def signal_members(
    context: AuthContext,
    item: SignalIncident,
    query: TypedPageQuery | IncidentPageQuery,
    binding: str,
    pos: pagination.Position | None,
) -> AlertPage:
    tenant = context.identity.scope.tenant_id
    statement = (
        select(SignalAlert)
        .join(
            SignalIncidentAlert,
            and_(
                SignalIncidentAlert.tenant_id == tenant,
                SignalIncidentAlert.alert_id == SignalAlert.id,
            ),
        )
        .where(
            SignalAlert.tenant_id == tenant,
            SignalIncidentAlert.incident_id == item.id,
            SignalAlert.family == item.family,
            SignalAlert.subject_kind == item.subject_kind,
            SignalAlert.device_id.is_not_distinct_from(item.device_id),
            SignalAlert.capture_segment_id.is_not_distinct_from(item.capture_segment_id),
            SignalAlert.subject_ip.is_not_distinct_from(item.subject_ip),
            SignalAlert.bucket_at == item.bucket_at,
        )
    )
    count = context.session.scalar(select(func.count()).select_from(statement.subquery()))
    if count != item.alert_count:
        raise unavailable()
    if pos is not None:
        statement = statement.where(seek(SignalAlert.created_at, SignalAlert.id, "signal", pos))
    rows = context.session.scalars(
        statement.order_by(SignalAlert.created_at.desc(), SignalAlert.id.desc()).limit(
            query.limit + 1
        )
    ).all()
    results, cursor = finish(context, [alert_view(context, row) for row in rows], query, binding)
    return AlertPage(items=results, next_cursor=cursor)
