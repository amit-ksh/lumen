from uuid import UUID

from sqlalchemy import and_, or_, select, text

from mediguard_api import pagination
from mediguard_api.auth.dependencies import AuthContext
from mediguard_api.dns.service import observed_names
from mediguard_api.errors import ApiError
from mediguard_api.events.schemas import Candidate, EventDetail, EventPage, EventQuery, EventSummary
from mediguard_api.ingestion.models import EventIdentityCandidate, NetworkEvent
from mediguard_api.inventory.models import DeviceMapping, MappingRevision
from mediguard_api.retention.guards import source_is_active


def page(context: AuthContext, query: EventQuery) -> EventPage:
    scope = context.identity.scope
    proofs = context.runtime.proofs
    assert proofs is not None
    filters = query.canonical_filters()
    binding = pagination.binding(
        proofs, scope.tenant_id, context.identity.user.id, "events-v1", filters
    )
    statement = select(NetworkEvent).where(
        NetworkEvent.tenant_id == scope.tenant_id,
        source_is_active(NetworkEvent.tenant_id, NetworkEvent.source_session_id),
    )
    for name in (
        "device_id",
        "sensor_id",
        "capture_segment_id",
        "source_session_id",
        "origin_ip",
        "responder_ip",
        "transport",
        "identity_status",
        "time_quality",
        "origin_port",
        "responder_port",
    ):
        value = getattr(query, name)
        if value is not None:
            statement = statement.where(getattr(NetworkEvent, name) == value)
    if query.observed_from is not None:
        statement = statement.where(NetworkEvent.observed_at >= query.observed_from)
    if query.observed_until is not None:
        statement = statement.where(NetworkEvent.observed_at < query.observed_until)
    if query.after is not None:
        position = pagination.decode(proofs, binding, query.after)
        statement = statement.where(
            or_(
                NetworkEvent.observed_at < position.at,
                and_(NetworkEvent.observed_at == position.at, NetworkEvent.id < position.id),
            )
        )
    context.session.execute(text("SET LOCAL statement_timeout = '3s'"))
    rows = list(
        context.session.scalars(
            statement.order_by(NetworkEvent.observed_at.desc(), NetworkEvent.id.desc()).limit(
                query.limit + 1
            )
        )
    )
    cursor = None
    if len(rows) > query.limit:
        last = rows[query.limit - 1]
        cursor = pagination.encode(proofs, binding, last.observed_at, last.id)
    return EventPage(
        items=tuple(EventSummary.model_validate(row) for row in rows[: query.limit]),
        next_cursor=cursor,
    )


def detail(context: AuthContext, identifier: UUID) -> EventDetail:
    scope = context.identity.scope
    context.session.execute(text("SET LOCAL statement_timeout = '3s'"))
    item = context.session.scalar(
        select(NetworkEvent).where(
            NetworkEvent.tenant_id == scope.tenant_id,
            NetworkEvent.id == identifier,
            source_is_active(NetworkEvent.tenant_id, NetworkEvent.source_session_id),
        )
    )
    if item is None:
        raise ApiError(404, "event_not_found", "Event not found")
    candidates = context.session.execute(
        select(EventIdentityCandidate, DeviceMapping.device_id)
        .join(
            MappingRevision,
            and_(
                MappingRevision.tenant_id == scope.tenant_id,
                MappingRevision.id == EventIdentityCandidate.mapping_revision_id,
                MappingRevision.mapping_id == EventIdentityCandidate.mapping_id,
            ),
        )
        .join(
            DeviceMapping,
            and_(
                DeviceMapping.tenant_id == scope.tenant_id,
                DeviceMapping.id == EventIdentityCandidate.mapping_id,
                DeviceMapping.capture_segment_id == item.capture_segment_id,
            ),
        )
        .where(
            EventIdentityCandidate.tenant_id == scope.tenant_id,
            EventIdentityCandidate.event_id == item.id,
            EventIdentityCandidate.capture_segment_id == item.capture_segment_id,
        )
        .order_by(EventIdentityCandidate.mapping_revision_id)
        .limit(101)
    ).all()
    if len(candidates) != min(item.candidate_count_lower_bound, 100):
        raise ApiError(503, "evidence_unavailable", "Event evidence is incomplete")
    values = {
        name: getattr(item, name)
        for name in EventDetail.model_fields
        if name not in {"candidates", "observed_names"}
    }
    return EventDetail.model_validate(
        {
            **values,
            "observed_names": observed_names(
                context.session,
                scope,
                capture_segment_id=item.capture_segment_id,
                origin_ip=item.origin_ip,
                responder_ip=item.responder_ip,
                observed_at=item.observed_at,
            ),
            "candidates": tuple(
                Candidate(
                    mapping_id=row.mapping_id,
                    mapping_revision_id=row.mapping_revision_id,
                    device_id=device,
                )
                for row, device in candidates
            ),
        }
    )
