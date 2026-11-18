"""Historical observed endpoint groups from original accepted attribution."""

import json
from uuid import UUID

from pydantic import ValidationError
from sqlalchemy import func, literal, or_, select, tuple_
from sqlalchemy.dialects.postgresql import INET
from sqlalchemy.engine import RowMapping

from mediguard_api import pagination
from mediguard_api.auth.dependencies import AuthContext
from mediguard_api.errors import ApiError
from mediguard_api.ingestion.models import NetworkEvent
from mediguard_api.inventory.service import find_device, find_segment
from mediguard_api.investigations.service import deadline
from mediguard_api.monitoring.schemas import ObservedPeer, ObservedPeerPage, PeerPosition, PeerQuery
from mediguard_api.retention.guards import source_is_active


def unavailable() -> ApiError:
    return ApiError(503, "observations_unavailable", "Observed metadata is unavailable")


def project(row: RowMapping) -> ObservedPeer:
    values = dict(row)
    if values.pop("unsupported_profile"):
        raise unavailable()
    values["identity_confidence_counts"] = {
        name: values.pop("confidence_" + name) for name in ("high", "medium", "low", "unknown")
    }
    try:
        return ObservedPeer.model_validate(values)
    except ValidationError:
        raise unavailable() from None


def page(context: AuthContext, identifier: UUID, query: PeerQuery) -> ObservedPeerPage:
    deadline(context)
    scope = context.identity.scope
    find_device(context.session, scope, identifier)
    if query.capture_segment_id is not None:
        find_segment(context.session, scope, query.capture_segment_id)
    proofs = context.runtime.proofs
    assert proofs is not None
    filters = json.dumps(
        [
            str(identifier),
            query.model_dump(mode="json", exclude={"limit", "after"}, exclude_none=True),
        ],
        separators=(",", ":"),
        sort_keys=True,
    )
    binding = pagination.binding(
        proofs, scope.tenant_id, context.identity.user.id, "device-peers-v1", filters
    )
    position = (
        pagination.decode_payload(proofs, binding, query.after, PeerPosition)
        if query.after
        else None
    )
    keys = (
        NetworkEvent.capture_segment_id,
        NetworkEvent.responder_ip,
        NetworkEvent.responder_port,
        NetworkEvent.transport,
    )
    statement = select(
        *keys,
        func.count().label("event_count"),
        *(
            func.count()
            .filter(NetworkEvent.identity_confidence == name)
            .label("confidence_" + name)
            for name in ("high", "medium", "low", "unknown")
        ),
        func.count()
        .filter(NetworkEvent.time_quality == "skew_suspected")
        .label("skew_suspected_count"),
        func.min(NetworkEvent.observed_at).label("first_observed_at"),
        func.max(NetworkEvent.observed_at).label("last_observed_at"),
        func.min(NetworkEvent.received_at).label("first_received_at"),
        func.max(NetworkEvent.received_at).label("last_received_at"),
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
        NetworkEvent.tenant_id == scope.tenant_id,
        NetworkEvent.device_id == identifier,
        source_is_active(NetworkEvent.tenant_id, NetworkEvent.source_session_id),
    )
    if query.capture_segment_id is not None:
        statement = statement.where(NetworkEvent.capture_segment_id == query.capture_segment_id)
    if query.observed_from is not None:
        statement = statement.where(NetworkEvent.observed_at >= query.observed_from)
    if query.observed_until is not None:
        statement = statement.where(NetworkEvent.observed_at < query.observed_until)
    if position is not None:
        statement = statement.where(
            tuple_(*keys)
            > tuple_(
                position.capture_segment_id,
                literal(str(position.responder_ip), type_=INET),
                position.responder_port,
                position.transport,
            )
        )
    rows = context.session.execute(
        statement.group_by(*keys).order_by(*keys).limit(query.limit + 1)
    ).all()
    items = tuple(project(row._mapping) for row in rows[: query.limit])
    cursor = None
    if len(rows) > query.limit:
        last = items[-1]
        cursor = pagination.encode_payload(
            proofs,
            PeerPosition(
                binding=binding,
                capture_segment_id=last.capture_segment_id,
                responder_ip=last.responder_ip,
                responder_port=last.responder_port,
                transport=last.transport,
            ),
        )
    return ObservedPeerPage(device_id=identifier, items=items, next_cursor=cursor)
