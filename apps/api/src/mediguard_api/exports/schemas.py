import hashlib
from typing import Literal
from uuid import UUID

from pydantic import AwareDatetime, ConfigDict, Field, model_validator

from mediguard_api.auth.schemas import RequestContract

MAX_CSV_BYTES = 131_072


class ExportRecord(RequestContract):
    kind: Literal["event", "network", "sensor", "manual", "signal"]
    id: UUID


class ExportSelection(RequestContract):
    resource: Literal["events", "incidents"]
    records: tuple[ExportRecord, ...] = Field(
        min_length=1, max_length=100, json_schema_extra={"uniqueItems": True}
    )

    @model_validator(mode="after")
    def selection(self) -> "ExportSelection":
        keys = {(row.kind, row.id) for row in self.records}
        if len(keys) != len(self.records) or any(
            (row.kind == "event") != (self.resource == "events") for row in self.records
        ):
            raise ValueError("Use unique records of the selected resource")
        return self


class ExportFile(ExportSelection):
    model_config = ConfigDict(frozen=True, json_schema_serialization_defaults_required=True)
    data_scope: Literal["synthetic_lab"] = "synthetic_lab"
    export_id: UUID
    prepared_at: AwareDatetime
    columns_version: Literal[1] = 1
    filename: Literal["mediguard-events.csv", "mediguard-incidents.csv"]
    media_type: Literal["text/csv;charset=utf-8"] = "text/csv;charset=utf-8"
    row_count: int = Field(ge=1, le=100, strict=True)
    byte_length: int = Field(ge=1, le=MAX_CSV_BYTES, strict=True)
    csv_content: str = Field(min_length=1, max_length=MAX_CSV_BYTES)
    content_sha256: str = Field(min_length=64, max_length=64, pattern=r"^[a-f0-9]{64}$")

    @model_validator(mode="after")
    def file(self) -> "ExportFile":
        data = self.csv_content.encode("utf-8")
        if (
            self.filename != "mediguard-" + self.resource + ".csv"
            or self.row_count != len(self.records)
            or self.byte_length != len(data)
            or self.content_sha256 != hashlib.sha256(data).hexdigest()
        ):
            raise ValueError("Export receipt does not match its content or selection")
        return self
