"""Typed boundaries for synthetic external imports (F11). Local lab only; external gate open."""

from typing import Literal
from uuid import UUID

from mediguard_contracts.imports import MAX_IMPORT_CHARS
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from mediguard_api.auth.schemas import RequestContract
from mediguard_api.inventory.schemas import Rationale

Kind = Literal["cmms_assets", "nac_endpoints", "lldp_neighbors"]
Outcome = Literal[
    "add",
    "change",
    "unchanged",
    "unmatched_device",
    "unmatched_segment",
    "device_archived",
    "duplicate_device",
]
SuggestionState = Literal["none", "new", "pending", "already_bound"]
MacPattern = r"^02(:[0-9a-f]{2}){5}$"


class ImportView(BaseModel):
    model_config = ConfigDict(
        from_attributes=True,
        extra="forbid",
        frozen=True,
        json_schema_serialization_defaults_required=True,
    )


class ImportCreate(RequestContract):
    kind: Kind
    format: Literal["csv", "json"]
    content: str = Field(min_length=1, max_length=MAX_IMPORT_CHARS)


class ImportChange(ImportView):
    attribute: Literal["model", "location_label", "nac_posture", "lldp_neighbor"]
    qualifier: str = Field(max_length=32)
    old_value: str | None = Field(max_length=64)
    new_value: str = Field(max_length=64)


class ImportEntry(ImportView):
    """One file row against current state. ``key`` is untrusted text: render it as text."""

    row: int = Field(ge=1, le=500)
    key: str = Field(max_length=96)
    outcome: Outcome
    suggestion: SuggestionState
    changes: tuple[ImportChange, ...] = Field(max_length=2)


class ImportSummary(ImportView):
    rows: int = Field(ge=0, le=500)
    add: int = Field(ge=0, le=500)
    change: int = Field(ge=0, le=500)
    unchanged: int = Field(ge=0, le=500)
    unmatched: int = Field(ge=0, le=500)
    suggestions_new: int = Field(ge=0, le=500)


class ImportBatchSummary(ImportView):
    id: UUID
    tenant_id: UUID
    kind: Kind
    contract_version: Literal[1]
    digest: str = Field(pattern=r"^[a-f0-9]{64}$")
    status: Literal["previewed", "applied"]
    row_count: int = Field(ge=1, le=500)
    summary: ImportSummary
    created_by: UUID
    created_at: AwareDatetime
    applied_by: UUID | None
    applied_at: AwareDatetime | None
    scope_note: Literal["local lab only; external gate open"] = "local lab only; external gate open"


class ImportBatchDetail(ImportBatchSummary):
    entries: tuple[ImportEntry, ...] = Field(max_length=500)


class ImportPreview(ImportBatchDetail):
    """The dry-run result; ``duplicate`` is true when this exact content was already uploaded."""

    duplicate: bool


class ImportBatchPage(ImportView):
    items: tuple[ImportBatchSummary, ...] = Field(max_length=100)
    next_cursor: UUID | None


class ImportExportFile(ImportView):
    batch_id: UUID
    filename: Literal["mediguard-import.csv"] = "mediguard-import.csv"
    media_type: Literal["text/csv;charset=utf-8"] = "text/csv;charset=utf-8"
    row_count: int = Field(ge=1, le=500)
    csv_content: str = Field(min_length=1, max_length=400_000)
    content_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")


class AssetAttributeView(ImportView):
    id: UUID
    device_id: UUID
    batch_id: UUID
    source_kind: Literal["cmms", "nac", "lldp"]
    attribute: Literal["model", "location_label", "nac_posture", "lldp_neighbor"]
    qualifier: str = Field(max_length=32)
    value: str = Field(max_length=64)
    confidence: Literal["low", "medium", "high"]
    effective_from: AwareDatetime
    effective_until: AwareDatetime | None
    scope_note: Literal["local lab only; external gate open"] = "local lab only; external gate open"


class AssetAttributePage(ImportView):
    items: tuple[AssetAttributeView, ...] = Field(max_length=100)


class SuggestionView(ImportView):
    id: UUID
    tenant_id: UUID
    batch_id: UUID
    device_id: UUID
    capture_segment_id: UUID
    mac: str = Field(pattern=MacPattern)
    ip: str = Field(max_length=45)
    status: Literal["pending", "approved", "rejected"]
    binding_id: UUID | None
    decided_by: UUID | None
    decided_at: AwareDatetime | None
    decision_rationale: str | None = Field(max_length=500)
    created_at: AwareDatetime


class SuggestionPage(ImportView):
    items: tuple[SuggestionView, ...] = Field(max_length=100)
    next_cursor: UUID | None


class SuggestionDecision(RequestContract):
    rationale: Rationale
