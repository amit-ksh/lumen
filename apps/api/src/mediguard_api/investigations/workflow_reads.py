from uuid import UUID

from pydantic import ValidationError
from sqlalchemy import and_, or_, select

from mediguard_api import pagination
from mediguard_api.auth.dependencies import AuthContext
from mediguard_api.auth.models import Role, User
from mediguard_api.errors import ApiError
from mediguard_api.investigations import service
from mediguard_api.investigations.models import (
    InvestigationHandle,
    InvestigationHistory,
    InvestigationNote,
    ManualIncidentAlert,
)
from mediguard_api.investigations.registry import IncidentKind
from mediguard_api.investigations.schemas import PageQuery
from mediguard_api.investigations.workflow_schemas import (
    AlertReference,
    AssignedUserView,
    AssigneesPage,
    AssigneeView,
    AssignmentView,
    Disposition,
    HistoryAnchor,
    HistoryPage,
    HistoryView,
    IncidentPageQuery,
    NotesPage,
    NotesQuery,
    NoteView,
)


def history_view(
    row: InvestigationHistory, note: UUID | None, alert: AlertReference | None
) -> HistoryView:
    try:
        if (row.action == "noted") != (note is not None) or (row.action == "attached") != (
            alert is not None
        ):
            raise service.unavailable()
        return HistoryView.model_validate(
            {**service.values(row, HistoryView), "note_id": note, "alert_ref": alert}
        )
    except ValidationError:
        raise service.unavailable() from None


def owned_handle(context: AuthContext, kind: IncidentKind, identifier: UUID) -> InvestigationHandle:
    from mediguard_api.investigations.workflow import check_chain

    parent = service.load_incident(context, kind, identifier)
    item = context.session.scalar(
        select(InvestigationHandle).where(
            InvestigationHandle.tenant_id == context.identity.scope.tenant_id,
            InvestigationHandle.kind == kind,
            InvestigationHandle.id == identifier,
        )
    )
    if item is None:
        raise service.unavailable()
    check_chain(context, kind, parent, item)
    return item


def notes(context: AuthContext, identifier: UUID, query: NotesQuery) -> NotesPage:
    service.deadline(context)
    owned_handle(context, query.kind, identifier)
    binding, pos = service.position(
        context, query, "incident-notes-v1", (query.kind, str(identifier))
    )
    statement = select(InvestigationNote).where(
        InvestigationNote.tenant_id == context.identity.scope.tenant_id,
        InvestigationNote.kind == query.kind,
        InvestigationNote.incident_id == identifier,
    )
    if pos:
        if pos.version is None:
            raise ApiError(422, "invalid_cursor", "Page cursor is invalid for this request")
        statement = statement.where(InvestigationNote.version < pos.version)
    rows = context.session.scalars(
        statement.order_by(InvestigationNote.version.desc()).limit(query.limit + 1)
    ).all()
    cursor = None
    if len(rows) > query.limit:
        item = rows[query.limit - 1]
        assert context.runtime.proofs is not None
        cursor = pagination.encode(
            context.runtime.proofs,
            binding,
            item.created_at,
            item.id,
            kind=query.kind,
            version=item.version,
        )
    return NotesPage(
        items=tuple(NoteView.model_validate(row) for row in rows[: query.limit]), next_cursor=cursor
    )


def history(context: AuthContext, identifier: UUID, query: IncidentPageQuery) -> HistoryPage:
    service.deadline(context)
    handle = owned_handle(context, query.kind, identifier)
    binding, pos = service.position(
        context, query, "incident-history-v1", (query.kind, str(identifier))
    )
    statement = select(InvestigationHistory).where(
        InvestigationHistory.tenant_id == context.identity.scope.tenant_id,
        InvestigationHistory.kind == query.kind,
        InvestigationHistory.incident_id == identifier,
    )
    if pos:
        if pos.version is None:
            raise ApiError(422, "invalid_cursor", "Page cursor is invalid for this request")
        statement = statement.where(InvestigationHistory.version < pos.version)
    rows = context.session.scalars(
        statement.order_by(InvestigationHistory.version.desc()).limit(query.limit + 1)
    ).all()
    cursor = None
    if len(rows) > query.limit:
        item = rows[query.limit - 1]
        assert context.runtime.proofs is not None
        cursor = pagination.encode(
            context.runtime.proofs,
            binding,
            item.created_at,
            item.id,
            kind=query.kind,
            version=item.version,
        )
    selected = rows[: query.limit]
    notes: dict[UUID, UUID] = {}
    links: dict[UUID, AlertReference] = {}
    if selected:
        keys = [row.id for row in selected]
        notes = {
            key: value
            for key, value in context.session.execute(
                select(InvestigationNote.history_id, InvestigationNote.id)
                .where(
                    InvestigationNote.tenant_id == context.identity.scope.tenant_id,
                    InvestigationNote.kind == query.kind,
                    InvestigationNote.incident_id == identifier,
                    InvestigationNote.history_id.in_(keys),
                )
                .limit(101)
            ).all()
        }
        if query.kind == "manual":
            attached = context.session.execute(
                select(
                    ManualIncidentAlert.history_id,
                    ManualIncidentAlert.kind,
                    ManualIncidentAlert.alert_id,
                )
                .where(
                    ManualIncidentAlert.tenant_id == context.identity.scope.tenant_id,
                    ManualIncidentAlert.case_id == identifier,
                    ManualIncidentAlert.history_id.in_(keys),
                )
                .limit(101)
            ).all()
            links = {
                key: AlertReference.model_validate({"kind": kind, "id": aid})
                for key, kind, aid in attached
            }
        if len(notes) > 100 or len(links) > 100:
            raise service.unavailable()
    return HistoryPage(
        anchor=HistoryAnchor(
            registered_at=handle.registered_at,
            state=Disposition.model_validate(handle.initial_state),
        ),
        items=tuple(history_view(row, notes.get(row.id), links.get(row.id)) for row in selected),
        next_cursor=cursor,
    )


def assignment(context: AuthContext, kind: IncidentKind, identifier: UUID) -> AssignmentView:
    service.deadline(context)
    parent = service.load_incident(context, kind, identifier)
    if parent.assigned_user_id is None:
        return AssignmentView(assignee=None)
    person = context.session.scalar(
        select(User).where(
            User.tenant_id == context.identity.scope.tenant_id, User.id == parent.assigned_user_id
        )
    )
    if person is None:
        raise service.unavailable()
    return AssignmentView(assignee=AssignedUserView.model_validate(person))


def assignees(context: AuthContext, query: PageQuery) -> AssigneesPage:
    service.deadline(context)
    proofs = context.runtime.proofs
    assert proofs is not None
    binding = pagination.binding(
        proofs,
        context.identity.scope.tenant_id,
        context.identity.user.id,
        "incident-assignees-v1",
        "active-admin-analyst",
    )
    statement = select(User).where(
        User.tenant_id == context.identity.scope.tenant_id,
        User.active.is_(True),
        User.role.in_((Role.ADMIN, Role.ANALYST)),
    )
    if query.after:
        pos = pagination.decode(proofs, binding, query.after)
        statement = statement.where(
            or_(User.created_at < pos.at, and_(User.created_at == pos.at, User.id < pos.id))
        )
    rows = context.session.scalars(
        statement.order_by(User.created_at.desc(), User.id.desc()).limit(query.limit + 1)
    ).all()
    cursor = None
    if len(rows) > query.limit:
        item = rows[query.limit - 1]
        cursor = pagination.encode(proofs, binding, item.created_at, item.id)
    return AssigneesPage(
        items=tuple(AssigneeView.model_validate(row) for row in rows[: query.limit]),
        next_cursor=cursor,
    )
