import csv
import hashlib
import io
import json
from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import DateTime, literal, select, text, union_all

from mediguard_api.audit.service import AuditActor, AuditMetadata, ExportAudit, append_audit
from mediguard_api.auth.dependencies import AuthContext
from mediguard_api.detection.gap_models import SensorGapIncident
from mediguard_api.detection.models import NetworkIncident
from mediguard_api.errors import ApiError
from mediguard_api.events.schemas import EventSummary
from mediguard_api.exports.schemas import MAX_CSV_BYTES, ExportFile, ExportSelection
from mediguard_api.ingestion.models import NetworkEvent
from mediguard_api.investigations.models import ManualIncident
from mediguard_api.investigations.retirement import active_case
from mediguard_api.retention.guards import source_is_active
from mediguard_api.signals.models import SignalIncident

EVENT_COLUMNS = (
    "data_scope",
    "id",
    "observed_at",
    "received_at",
    "snapshot_at",
    "source_type",
    "clock_basis",
    "fixture_id",
    "sensor_id",
    "capture_segment_id",
    "source_session_id",
    "origin_ip",
    "responder_ip",
    "origin_port",
    "responder_port",
    "transport",
    "connection_state",
    "time_quality",
    "identity_status",
    "identity_method",
    "identity_confidence",
    "device_id",
    "baseline_reason",
)
INCIDENT_COLUMNS = (
    "data_scope",
    "kind",
    "id",
    "title",
    "summary",
    "status",
    "version",
    "assigned_user_id",
    "resolved_at",
    "resolution_reason",
    "created_at",
    "updated_at",
    "first_seen_at",
    "last_seen_at",
    "time_basis",
    "severity_max",
    "alert_count",
)


def csv_text(columns: tuple[str, ...], rows: list[dict[str, Any]]) -> str:
    output = io.StringIO(newline="")
    writer = csv.writer(output, quoting=csv.QUOTE_ALL, lineterminator="\r\n")
    writer.writerow(columns)
    for row in rows:
        values = []
        for column in columns:
            value = row[column]
            if isinstance(value, datetime):
                value = (
                    value.astimezone(UTC).isoformat(timespec="microseconds").replace("+00:00", "Z")
                )
            # CSV has no cell types. Prefix every recorded value as literal spreadsheet text.
            values.append("" if value is None else "'" + str(value))
        writer.writerow(values)
    result = "\ufeff" + output.getvalue()
    if len(result.encode("utf-8")) > MAX_CSV_BYTES:
        raise ApiError(413, "export_too_large", "Select fewer records for this export")
    return result


def selected_rows(context: AuthContext, selection: ExportSelection) -> list[dict[str, Any]]:
    tenant = context.identity.scope.tenant_id
    context.session.execute(text("SET LOCAL statement_timeout = '3s'"))
    if selection.resource == "events":
        identifiers = [row.id for row in selection.records]
        rows = context.session.scalars(
            select(NetworkEvent)
            .where(
                NetworkEvent.tenant_id == tenant,
                NetworkEvent.id.in_(identifiers),
                source_is_active(NetworkEvent.tenant_id, NetworkEvent.source_session_id),
            )
            .limit(len(identifiers))
        ).all()
        found = {
            ("event", row.id): {
                **EventSummary.model_validate(row).model_dump(mode="json"),
                "data_scope": "synthetic_lab",
            }
            for row in rows
        }
    else:
        statements = []
        for kind, model, basis in (
            ("network", NetworkIncident, "source_event_time"),
            ("sensor", SensorGapIncident, "server_time"),
            ("manual", ManualIncident, "human_record_time"),
            ("signal", SignalIncident, "source_event_time"),
        ):
            identifiers = [row.id for row in selection.records if row.kind == kind]
            if not identifiers:
                continue
            columns = []
            for name in INCIDENT_COLUMNS:
                column: Any
                if name == "data_scope":
                    column = literal("synthetic_lab")
                elif name == "kind":
                    column = literal(kind)
                elif name == "time_basis":
                    column = literal(basis)
                elif name in {"first_seen_at", "last_seen_at"} and kind == "manual":
                    column = literal(None, type_=DateTime(timezone=True))
                elif name == "alert_count" and kind == "sensor":
                    column = literal(1)
                else:
                    column = getattr(model, name)
                columns.append(column.label(name))
            statements.append(
                select(*columns).where(
                    model.tenant_id == tenant,
                    model.id.in_(identifiers),
                    active_case(model.tenant_id, kind, model.id),
                )
            )
        statement = statements[0] if len(statements) == 1 else union_all(*statements)
        # One SQL statement gives all selected incident kinds the same MVCC snapshot.
        results = context.session.execute(statement.limit(len(selection.records))).mappings().all()
        found = {(row["kind"], row["id"]): dict(row) for row in results}
    if len(found) != len(selection.records):
        raise ApiError(
            404, "export_selection_unavailable", "One or more selected records are unavailable"
        )
    return [found[(row.kind, row.id)] for row in selection.records]


def prepare(context: AuthContext, selection: ExportSelection, request_id: UUID) -> ExportFile:
    rows = selected_rows(context, selection)
    columns = EVENT_COLUMNS if selection.resource == "events" else INCIDENT_COLUMNS
    content = csv_text(columns, rows)
    data = content.encode("utf-8")
    receipt = ExportFile(
        **selection.model_dump(),
        export_id=uuid4(),
        prepared_at=context.runtime.clock(),
        filename="mediguard-events.csv"
        if selection.resource == "events"
        else "mediguard-incidents.csv",
        row_count=len(rows),
        byte_length=len(data),
        csv_content=content,
        content_sha256=hashlib.sha256(data).hexdigest(),
    )
    selected_hash = hashlib.sha256(
        json.dumps(
            selection.model_dump(mode="json"), sort_keys=True, separators=(",", ":")
        ).encode()
    ).hexdigest()
    append_audit(
        context.session,
        context.identity.scope,
        actor=AuditActor(actor_type="user", user_id=context.identity.user.id),
        action="export.prepared",
        resource_type="metadata_export",
        resource_id=receipt.export_id,
        request_id=request_id,
        metadata=AuditMetadata(
            export=ExportAudit(
                resource=selection.resource,
                record_count=len(rows),
                selection_sha256=selected_hash,
                content_sha256=receipt.content_sha256,
                columns_version=1,
            )
        ),
    )
    return receipt
