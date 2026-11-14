import csv
import hashlib
import io
from datetime import UTC, datetime
from uuid import uuid4

import pytest
from mediguard_api.audit.service import AuditMetadata
from mediguard_api.errors import ApiError
from mediguard_api.exports.schemas import ExportFile, ExportSelection
from mediguard_api.exports.service import csv_text
from pydantic import ValidationError


@pytest.mark.parametrize(
    "value",
    [
        "=1+1",
        "+SUM(1,2)",
        "-2+3",
        "@SUM(1,2)",
        "\t=1",
        "\r=1",
        "\n=1",
        "  =1",
        "＝1+1",
        "＋SUM(1,2)",
        "－2+3",
        "＠SUM(1,2)",
        'text ",=1\nnext',
        "semi;=1",
        "😀",
    ],
)
def test_csv_keeps_untrusted_values_in_exactly_one_literal_text_cell(value):
    content = csv_text(("value",), [{"value": value}])
    rows = list(csv.reader(io.StringIO(content.removeprefix("\ufeff"), newline="")))
    assert rows == [["value"], ["'" + value]]
    assert content.startswith('\ufeff"value"\r\n') and content.endswith("\r\n")


def test_csv_preserves_zero_large_integers_and_missing_values():
    content = csv_text(
        ("port", "count", "missing"), [{"port": 0, "count": 2**63 - 1, "missing": None}]
    )
    assert list(csv.reader(io.StringIO(content.removeprefix("\ufeff"))))[1] == [
        "'0",
        "'9223372036854775807",
        "",
    ]


def test_csv_enforces_actual_utf8_byte_bound_without_truncation():
    with pytest.raises(ApiError) as error:
        csv_text(("summary",), [{"summary": "😀" * 600}] * 100)
    assert error.value.status == 413


@pytest.mark.parametrize(
    "records",
    [
        [],
        [{"kind": "event", "id": str(uuid4())}] * 2,
        [{"kind": "manual", "id": str(uuid4())}],
        [{"kind": "event", "id": str(uuid4())}] * 101,
    ],
)
def test_event_selection_rejects_empty_duplicate_wrong_kind_and_oversized_requests(records):
    with pytest.raises(ValidationError):
        ExportSelection(resource="events", records=records)


def test_incident_selection_preserves_kind_identity_even_when_uuid_collides():
    identifier = uuid4()
    selected = ExportSelection(
        resource="incidents",
        records=[
            {"kind": "network", "id": identifier},
            {"kind": "sensor", "id": identifier},
        ],
    )
    assert len(selected.records) == 2
    with pytest.raises(ValidationError):
        ExportSelection(resource="incidents", records=[{"kind": "event", "id": identifier}])


@pytest.mark.parametrize(
    "field,value",
    [
        ("row_count", 2),
        ("byte_length", 1),
        ("content_sha256", "0" * 64),
        ("filename", "mediguard-incidents.csv"),
        ("row_count", True),
    ],
)
def test_export_receipt_rejects_mismatched_selection_bytes_digest_filename_and_bool(field, value):
    content = csv_text(("id",), [{"id": uuid4()}])
    data = dict(
        resource="events",
        records=[{"kind": "event", "id": uuid4()}],
        export_id=uuid4(),
        prepared_at=datetime.now(UTC),
        filename="mediguard-events.csv",
        row_count=1,
        byte_length=len(content.encode()),
        csv_content=content,
        content_sha256=hashlib.sha256(content.encode()).hexdigest(),
    )
    data[field] = value
    with pytest.raises(ValidationError):
        ExportFile.model_validate(data)


def test_existing_audit_metadata_storage_shape_remains_exactly_unchanged():
    assert AuditMetadata().model_dump(mode="json", exclude_none=True) == {
        "outcome": "success",
        "fields_changed": [],
        "reason_code": "user_requested",
    }
