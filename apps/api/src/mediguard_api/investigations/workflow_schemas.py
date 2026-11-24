import unicodedata
from typing import Annotated, Literal
from uuid import UUID

from pydantic import AwareDatetime, BeforeValidator, Field, StringConstraints, model_validator

from mediguard_api.auth.schemas import RequestContract
from mediguard_api.inventory.schemas import Rationale, Version
from mediguard_api.investigations.registry import IncidentKind
from mediguard_api.investigations.schemas import Kind, PageQuery, Status, View

Action = Literal["created", "attached", "noted", "status_changed", "reopened", "assigned"]
NoteFormat = Literal["plain_text", "markdown"]


def plain(value: object) -> object:
    if not isinstance(value, str):
        return value
    try:
        value.encode("utf-8")
    except UnicodeError:
        raise ValueError("Text must be valid Unicode") from None
    if any((ord(c) < 32 and c not in "\n\t") or ord(c) == 127 for c in value):
        raise ValueError("Use plain text")
    return unicodedata.normalize("NFC", value)


NoteText = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=4000),
    BeforeValidator(plain),
]
Title = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=3, max_length=120),
    BeforeValidator(plain),
]
Summary = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=10, max_length=600),
    BeforeValidator(plain),
]


class Operation(RequestContract):
    operation_id: UUID


class CreateManual(Operation):
    title: Title
    summary: Summary


class Edit(Operation):
    expected_version: Version


class AddNote(Edit):
    body: NoteText
    body_format: NoteFormat = "plain_text"


class Reasoned(Edit):
    rationale: Rationale


class SetStatus(Reasoned):
    status: Status


class Reopen(Reasoned):
    pass


class Assign(Reasoned):
    assigned_user_id: UUID | None


class Attach(Reasoned):
    alert_kind: Literal["network", "sensor", "signal"]
    alert_id: UUID


class IncidentTypeQuery(RequestContract):
    kind: IncidentKind


class IncidentPageQuery(PageQuery):
    kind: IncidentKind


class NotesQuery(IncidentPageQuery):
    limit: int = Field(default=20, ge=1, le=50)


class Disposition(View):
    status: Status
    version: int = Field(ge=1, le=2**31 - 1)
    assigned_user_id: UUID | None
    resolved_at: AwareDatetime | None
    resolution_reason: str | None = Field(min_length=10, max_length=500)

    @model_validator(mode="after")
    def resolution(self) -> "Disposition":
        resolved = self.resolved_at is not None and self.resolution_reason is not None
        empty = self.resolved_at is None and self.resolution_reason is None
        if not (resolved if self.status == "resolved" else empty):
            raise ValueError("Invalid disposition")
        return self


class ReceiptView(View):
    operation_id: UUID
    kind: IncidentKind
    incident_id: UUID
    action: Action
    resulting_version: int = Field(ge=1, le=2**31 - 1)
    recorded_at: AwareDatetime


class NoteView(View):
    id: UUID
    actor_id: UUID
    actor_name: str = Field(min_length=1, max_length=100)
    operation_id: UUID
    version: int = Field(ge=1, le=2**31 - 1)
    body: str = Field(min_length=1, max_length=4000)
    body_format: NoteFormat
    created_at: AwareDatetime


class NotesPage(View):
    items: tuple[NoteView, ...] = Field(max_length=50)
    next_cursor: str | None = Field(max_length=2048)


class AlertReference(View):
    kind: Kind
    id: UUID


class HistoryView(View):
    id: UUID
    actor_id: UUID
    actor_name: str = Field(min_length=1, max_length=100)
    operation_id: UUID
    action: Action
    rationale: str = Field(min_length=10, max_length=500)
    version: int = Field(ge=1, le=2**31 - 1)
    before_state: Disposition | None
    after_state: Disposition
    created_at: AwareDatetime
    note_id: UUID | None = None
    alert_ref: AlertReference | None = None

    @model_validator(mode="after")
    def chronology(self) -> "HistoryView":
        if self.after_state.version != self.version:
            raise ValueError("History version differs from its state")
        if self.action == "created":
            if self.version != 1 or self.before_state is not None:
                raise ValueError("Invalid creation history")
        elif self.before_state is None or self.before_state.version + 1 != self.version:
            raise ValueError("Invalid history sequence")
        return self


class HistoryAnchor(View):
    provenance: Literal["registered_state"] = "registered_state"
    registered_at: AwareDatetime
    state: Disposition


class HistoryPage(View):
    anchor: HistoryAnchor
    items: tuple[HistoryView, ...] = Field(max_length=100)
    next_cursor: str | None = Field(max_length=2048)


class AssigneeView(View):
    id: UUID
    display_name: str = Field(min_length=1, max_length=100)
    role: Literal["admin", "analyst"]


class AssigneesPage(View):
    items: tuple[AssigneeView, ...] = Field(max_length=100)
    next_cursor: str | None = Field(max_length=2048)


class AssignedUserView(View):
    id: UUID
    display_name: str = Field(min_length=1, max_length=100)
    role: Literal["admin", "analyst", "viewer"]
    active: bool


class AssignmentView(View):
    assignee: AssignedUserView | None
