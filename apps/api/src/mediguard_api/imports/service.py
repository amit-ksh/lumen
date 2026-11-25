"""Synthetic CMMS/NAC/LLDP file imports: dry-run diff, apply and binding suggestions (F11).

Local lab only; the external gate is open. Nothing here opens a connection or reads a vendor API.
Applying a batch writes descriptive, effective-dated attributes and, for NAC rows, pending binding
suggestions. The identity resolver never reads either table: a suggestion becomes a binding only
when an administrator approves it, and that goes through the same ``create_binding`` path (and the
same checks and audit) as a hand-made binding.
"""

import hashlib
from datetime import datetime, timedelta
from ipaddress import ip_address
from typing import Any, cast
from uuid import UUID, uuid4

from mediguard_contracts.imports import (
    COLUMNS,
    IMPORT_CONTRACT_VERSION,
    ImportParseError,
    parse_import,
)
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from mediguard_api.auth.dependencies import AuthContext
from mediguard_api.auth.session_service import lock_tenant
from mediguard_api.errors import ApiError
from mediguard_api.exports.service import csv_text
from mediguard_api.identity.models import DeviceHardwareBinding
from mediguard_api.identity.schemas import BindingCreate
from mediguard_api.identity.service import create_binding
from mediguard_api.imports.models import BindingSuggestion, ExternalAssetAttribute, ImportBatch
from mediguard_api.imports.schemas import (
    AssetAttributePage,
    AssetAttributeView,
    ImportBatchDetail,
    ImportBatchPage,
    ImportBatchSummary,
    ImportCreate,
    ImportEntry,
    ImportExportFile,
    ImportPreview,
    ImportSummary,
    SuggestionDecision,
    SuggestionPage,
    SuggestionView,
)
from mediguard_api.inventory.models import CaptureSegment, Device
from mediguard_api.inventory.resolver import resolve_static_identity
from mediguard_api.inventory.service import find_device, record_change
from mediguard_api.tenancy.repository import TenantScope

CONFIDENCE = {"cmms_assets": "medium", "lldp_neighbors": "medium", "nac_endpoints": "low"}
SOURCE = {"cmms_assets": "cmms", "lldp_neighbors": "lldp", "nac_endpoints": "nac"}
PARSE_MESSAGES = {
    "file_too_large": (413, "The file is too large"),
    "too_many_rows": (422, "The file has too many rows"),
    "forbidden_person_field": (422, "The file has a person or patient column; remove it"),
    "columns_not_allowed": (422, "The file columns do not match the import contract"),
    "duplicate_column": (422, "The file repeats a column"),
    "duplicate_row": (422, "The file repeats a row for the same asset"),
    "empty_file": (422, "The file has no data rows"),
    "malformed_csv": (422, "The file is not well-formed CSV"),
    "malformed_json": (422, "The file is not well-formed JSON for this contract"),
    "unsupported_version": (422, "The contract version is not supported"),
    "invalid_asset_tag": (422, "A row has an invalid asset tag"),
    "invalid_label": (422, "A row has an unusable text value"),
    "invalid_segment": (422, "A row has an invalid segment label"),
    "invalid_chassis": (422, "A row has an invalid synthetic chassis identifier"),
    "invalid_port": (422, "A row has an invalid port label"),
    "invalid_value": (422, "A row has an invalid or non-synthetic value"),
}


def _refuse(error: ImportParseError) -> ApiError:
    status, message = PARSE_MESSAGES.get(error.code, (422, "The file was not accepted"))
    suffix = f" (row {error.row})" if error.row is not None else ""
    return ApiError(status, "import_" + error.code, message + suffix)


def _device_by_tag(session: Session, scope: TenantScope, tags: set[str]) -> dict[str, Device]:
    if not tags:
        return {}
    rows = session.scalars(
        select(Device).where(Device.tenant_id == scope.tenant_id, Device.asset_tag.in_(tags))
    )
    return {row.asset_tag: row for row in rows if row.asset_tag is not None}


def _current(
    session: Session, scope: TenantScope, devices: set[UUID]
) -> dict[tuple[UUID, str, str], ExternalAssetAttribute]:
    if not devices:
        return {}
    rows = session.scalars(
        select(ExternalAssetAttribute).where(
            ExternalAssetAttribute.tenant_id == scope.tenant_id,
            ExternalAssetAttribute.device_id.in_(devices),
            ExternalAssetAttribute.effective_until.is_(None),
        )
    )
    return {(row.device_id, row.attribute, row.qualifier): row for row in rows}


def _wanted(kind: str, row: dict[str, str]) -> list[tuple[str, str, str]]:
    """The attributes a row asserts as (attribute, qualifier, value)."""
    if kind == "cmms_assets":
        return [
            ("model", "", row["model"]),
            ("location_label", "", row["location_label"]),
        ]
    if kind == "nac_endpoints":
        return [("nac_posture", "", row["posture"])]
    return [("lldp_neighbor", row["neighbor_port"], row["neighbor_chassis"])]


def _key(kind: str, row: dict[str, str]) -> str:
    if kind == "nac_endpoints":
        return f"{row['segment']} / {row['mac']}"
    if kind == "lldp_neighbors":
        return f"{row['asset_tag']} / {row['neighbor_port']}"
    return row["asset_tag"]


def plan(
    session: Session, scope: TenantScope, kind: str, rows: list[dict[str, str]], now: datetime
) -> tuple[list[dict[str, Any]], list[tuple[dict[str, Any], Any]]]:
    """Compare the file with current state. Returns entries plus the pending writes.

    Writes are ``(entry, payload)`` pairs: payload is ``("attr", device_id, attribute, qualifier,
    value, previous)`` or ``("suggest", device_id, segment_id, mac, ip)`` tuples.
    """
    entries: list[dict[str, Any]] = []
    writes: list[tuple[dict[str, Any], Any]] = []
    segments: dict[str, CaptureSegment] = {}
    by_tag: dict[str, Device] = {}
    resolved: dict[int, tuple[Device | None, CaptureSegment | None, str]] = {}
    if kind == "nac_endpoints":
        slugs = {row["segment"] for row in rows}
        segments = {
            segment.slug: segment
            for segment in session.scalars(
                select(CaptureSegment).where(
                    CaptureSegment.tenant_id == scope.tenant_id, CaptureSegment.slug.in_(slugs)
                )
            )
        }
        tenant_devices = {
            device.id: device
            for device in session.scalars(select(Device).where(Device.tenant_id == scope.tenant_id))
        }
        for index, row in enumerate(rows, start=1):
            segment = segments.get(row["segment"])
            if segment is None:
                resolved[index] = (None, None, "unmatched_segment")
                continue
            found = resolve_static_identity(session, scope, segment.id, ip_address(row["ip"]), now)
            device = tenant_devices.get(found.device_id) if found.device_id else None
            resolved[index] = (
                (device, segment, "ok")
                if found.status == "resolved" and device
                else (None, segment, "unmatched_device")
            )
    else:
        by_tag = _device_by_tag(session, scope, {row["asset_tag"] for row in rows})
    device_ids = {device.id for device in by_tag.values()} | {
        found[0].id for found in resolved.values() if found[0] is not None
    }
    current = _current(session, scope, device_ids)
    bound = (
        {
            (binding.capture_segment_id, binding.mac)
            for binding in session.scalars(
                select(DeviceHardwareBinding).where(
                    DeviceHardwareBinding.tenant_id == scope.tenant_id
                )
            )
        }
        if kind == "nac_endpoints"
        else set()
    )
    pending = (
        {
            (suggestion.capture_segment_id, suggestion.mac)
            for suggestion in session.scalars(
                select(BindingSuggestion).where(
                    BindingSuggestion.tenant_id == scope.tenant_id,
                    BindingSuggestion.status == "pending",
                )
            )
        }
        if kind == "nac_endpoints"
        else set()
    )
    scheduled: set[tuple[UUID, str, str]] = set()
    for index, row in enumerate(rows, start=1):
        if kind == "nac_endpoints":
            device, segment, state = resolved[index]
        else:
            device, segment, state = by_tag.get(row["asset_tag"]), None, "ok"
            if device is None:
                state = "unmatched_device"
        entry: dict[str, Any] = {
            "row": index,
            "key": _key(kind, row),
            "outcome": state,
            "suggestion": "none",
            "changes": [],
        }
        entries.append(entry)
        if state != "ok" or device is None:
            continue
        if device.archived_at is not None:
            entry["outcome"] = "device_archived"
            continue
        wanted = _wanted(kind, row)
        if any(
            (device.id, attribute, qualifier) in scheduled for attribute, qualifier, _ in wanted
        ):
            # Two rows assert the same attribute of one device: neither is guessed; the first wins.
            entry["outcome"] = "duplicate_device"
            continue
        outcomes = []
        for attribute, qualifier, value in wanted:
            scheduled.add((device.id, attribute, qualifier))
            previous = current.get((device.id, attribute, qualifier))
            if previous is not None and previous.value == value:
                outcomes.append("unchanged")
                continue
            outcomes.append("change" if previous is not None else "add")
            entry["changes"].append(
                {
                    "attribute": attribute,
                    "qualifier": qualifier,
                    "old_value": previous.value if previous is not None else None,
                    "new_value": value,
                }
            )
            writes.append((entry, ("attr", device.id, attribute, qualifier, value, previous)))
        entry["outcome"] = (
            "change" if "change" in outcomes else "add" if "add" in outcomes else "unchanged"
        )
        if kind == "nac_endpoints" and segment is not None:
            if (segment.id, row["mac"]) in bound:
                entry["suggestion"] = "already_bound"
            elif (segment.id, row["mac"]) in pending:
                entry["suggestion"] = "pending"
            else:
                entry["suggestion"] = "new"
                writes.append((entry, ("suggest", device.id, segment.id, row["mac"], row["ip"])))
    return entries, writes


def _summary(entries: list[dict[str, Any]]) -> dict[str, int]:
    outcomes = [entry["outcome"] for entry in entries]
    return {
        "rows": len(entries),
        "add": outcomes.count("add"),
        "change": outcomes.count("change"),
        "unchanged": outcomes.count("unchanged"),
        "unmatched": len(entries) - sum(outcomes.count(x) for x in ("add", "change", "unchanged")),
        "suggestions_new": sum(1 for entry in entries if entry["suggestion"] == "new"),
    }


def _diff(entries: list[dict[str, Any]]) -> dict[str, Any]:
    return {"summary": _summary(entries), "entries": entries}


def _summary_view(batch: ImportBatch) -> ImportBatchSummary:
    return ImportBatchSummary(
        id=batch.id,
        tenant_id=batch.tenant_id,
        kind=cast(Any, batch.kind),
        contract_version=1,
        digest=batch.digest,
        status=cast(Any, batch.status),
        row_count=batch.row_count,
        summary=ImportSummary.model_validate(batch.diff["summary"]),
        created_by=batch.created_by,
        created_at=batch.created_at,
        applied_by=batch.applied_by,
        applied_at=batch.applied_at,
    )


def _detail(batch: ImportBatch) -> ImportBatchDetail:
    return ImportBatchDetail(
        **_summary_view(batch).model_dump(),
        entries=tuple(ImportEntry.model_validate(entry) for entry in batch.diff["entries"]),
    )


def find_batch(session: Session, scope: TenantScope, batch_id: UUID) -> ImportBatch:
    row = session.scalar(
        select(ImportBatch).where(
            ImportBatch.tenant_id == scope.tenant_id, ImportBatch.id == batch_id
        )
    )
    if row is None:
        raise ApiError(404, "import_not_found", "Import batch not found")
    return row


def preview(context: AuthContext, payload: ImportCreate, request_id: UUID) -> ImportPreview:
    session, scope = context.session, context.identity.scope
    now = context.runtime.clock()
    session.execute(text("SET LOCAL statement_timeout = '5s'"))
    try:
        parsed = parse_import(payload.kind, payload.format, payload.content)
    except ImportParseError as error:
        raise _refuse(error) from None
    lock_tenant(session, scope, write=True)
    existing = session.scalar(
        select(ImportBatch).where(
            ImportBatch.tenant_id == scope.tenant_id,
            ImportBatch.kind == parsed.kind,
            ImportBatch.digest == parsed.digest,
        )
    )
    if existing is not None:
        if existing.status == "previewed":
            entries, _ = plan(session, scope, parsed.kind, list(parsed.rows), now)
            existing.diff = _diff(entries)
            session.flush()
        return ImportPreview(**_detail(existing).model_dump(), duplicate=True)
    entries, _ = plan(session, scope, parsed.kind, list(parsed.rows), now)
    batch = ImportBatch(
        id=uuid4(),
        tenant_id=scope.tenant_id,
        kind=parsed.kind,
        contract_version=IMPORT_CONTRACT_VERSION,
        digest=parsed.digest,
        status="previewed",
        row_count=len(parsed.rows),
        content_rows=list(parsed.rows),
        diff=_diff(entries),
        created_by=context.identity.user.id,
        created_at=now,
    )
    session.add(batch)
    session.flush()
    record_change(
        session,
        scope,
        context.identity.user.id,
        request_id,
        "import.previewed",
        "import_batch",
        batch.id,
    )
    return ImportPreview(**_detail(batch).model_dump(), duplicate=False)


def apply(context: AuthContext, batch_id: UUID, request_id: UUID) -> ImportBatchDetail:
    session, scope = context.session, context.identity.scope
    now = context.runtime.clock()
    session.execute(text("SET LOCAL statement_timeout = '5s'"))
    lock_tenant(session, scope, write=True)
    batch = find_batch(session, scope, batch_id)
    if batch.status == "applied":
        return _detail(batch)  # Idempotent: a repeat applies nothing and audits nothing.
    entries, writes = plan(session, scope, batch.kind, list(batch.content_rows), now)
    source, confidence = SOURCE[batch.kind], CONFIDENCE[batch.kind]
    for _, write in writes:
        if write[0] == "attr":
            _, device_id, attribute, qualifier, value, previous = write
            start = now
            if previous is not None:
                start = max(now, previous.effective_from + timedelta(microseconds=1))
                previous.effective_until = start
                session.flush()
            session.add(
                ExternalAssetAttribute(
                    id=uuid4(),
                    tenant_id=scope.tenant_id,
                    device_id=device_id,
                    batch_id=batch.id,
                    source_kind=source,
                    attribute=attribute,
                    qualifier=qualifier,
                    value=value,
                    confidence=confidence,
                    effective_from=start,
                    recorded_at=now,
                )
            )
        else:
            _, device_id, segment_id, mac, address = write
            session.add(
                BindingSuggestion(
                    id=uuid4(),
                    tenant_id=scope.tenant_id,
                    batch_id=batch.id,
                    device_id=device_id,
                    capture_segment_id=segment_id,
                    mac=mac,
                    ip=ip_address(address),
                    status="pending",
                    created_at=now,
                )
            )
    batch.diff = _diff(entries)
    batch.status = "applied"
    batch.applied_by = context.identity.user.id
    batch.applied_at = now
    session.flush()
    record_change(
        session,
        scope,
        context.identity.user.id,
        request_id,
        "import.applied",
        "import_batch",
        batch.id,
    )
    return _detail(batch)


def batch_page(context: AuthContext, limit: int, after: UUID | None) -> ImportBatchPage:
    scope = context.identity.scope
    query = select(ImportBatch).where(ImportBatch.tenant_id == scope.tenant_id)
    if after is not None:
        query = query.where(ImportBatch.id > after)
    rows = list(context.session.scalars(query.order_by(ImportBatch.id).limit(limit + 1)))
    return ImportBatchPage(
        items=tuple(_summary_view(row) for row in rows[:limit]),
        next_cursor=rows[limit - 1].id if len(rows) > limit else None,
    )


def batch_detail(context: AuthContext, batch_id: UUID) -> ImportBatchDetail:
    return _detail(find_batch(context.session, context.identity.scope, batch_id))


def export_batch(context: AuthContext, batch_id: UUID) -> ImportExportFile:
    """The uploaded rows as CSV. Every cell is prefixed so a spreadsheet reads it as text."""
    batch = find_batch(context.session, context.identity.scope, batch_id)
    columns = COLUMNS[batch.kind]
    content = csv_text(columns, list(batch.content_rows))
    return ImportExportFile(
        batch_id=batch.id,
        row_count=batch.row_count,
        csv_content=content,
        content_sha256=hashlib.sha256(content.encode("utf-8")).hexdigest(),
    )


def device_attributes(context: AuthContext, device_id: UUID) -> AssetAttributePage:
    scope = context.identity.scope
    find_device(context.session, scope, device_id)
    rows = context.session.scalars(
        select(ExternalAssetAttribute)
        .where(
            ExternalAssetAttribute.tenant_id == scope.tenant_id,
            ExternalAssetAttribute.device_id == device_id,
        )
        .order_by(
            ExternalAssetAttribute.effective_until.is_(None).desc(),
            ExternalAssetAttribute.effective_from.desc(),
            ExternalAssetAttribute.id,
        )
        .limit(100)
    )
    return AssetAttributePage(items=tuple(AssetAttributeView.model_validate(r) for r in rows))


def suggestion_page(
    context: AuthContext, limit: int, after: UUID | None, status: str | None
) -> SuggestionPage:
    scope = context.identity.scope
    query = select(BindingSuggestion).where(BindingSuggestion.tenant_id == scope.tenant_id)
    if status is not None:
        query = query.where(BindingSuggestion.status == status)
    if after is not None:
        query = query.where(BindingSuggestion.id > after)
    rows = list(context.session.scalars(query.order_by(BindingSuggestion.id).limit(limit + 1)))
    return SuggestionPage(
        items=tuple(_suggestion_view(row) for row in rows[:limit]),
        next_cursor=rows[limit - 1].id if len(rows) > limit else None,
    )


def _suggestion_view(row: BindingSuggestion) -> SuggestionView:
    return SuggestionView(
        id=row.id,
        tenant_id=row.tenant_id,
        batch_id=row.batch_id,
        device_id=row.device_id,
        capture_segment_id=row.capture_segment_id,
        mac=row.mac,
        ip=str(row.ip),
        status=cast(Any, row.status),
        binding_id=row.binding_id,
        decided_by=row.decided_by,
        decided_at=row.decided_at,
        decision_rationale=row.decision_rationale,
        created_at=row.created_at,
    )


def _pending(session: Session, scope: TenantScope, suggestion_id: UUID) -> BindingSuggestion:
    row = session.scalar(
        select(BindingSuggestion)
        .where(
            BindingSuggestion.tenant_id == scope.tenant_id, BindingSuggestion.id == suggestion_id
        )
        .with_for_update()
    )
    if row is None:
        raise ApiError(404, "suggestion_not_found", "Binding suggestion not found")
    if row.status != "pending":
        raise ApiError(409, "suggestion_decided", "This suggestion was already decided")
    return row


def approve(
    context: AuthContext, suggestion_id: UUID, payload: SuggestionDecision, request_id: UUID
) -> SuggestionView:
    session, scope = context.session, context.identity.scope
    now = context.runtime.clock()
    lock_tenant(session, scope, write=True)
    row = _pending(session, scope, suggestion_id)
    binding = create_binding(
        session,
        scope,
        context.identity.user.id,
        BindingCreate(
            device_id=row.device_id,
            capture_segment_id=row.capture_segment_id,
            mac=row.mac,
            rationale=payload.rationale,
        ),
        now,
        request_id,
    )
    row.status = "approved"
    row.binding_id = binding.id
    row.decided_by = context.identity.user.id
    row.decided_at = now
    row.decision_rationale = payload.rationale
    session.flush()
    record_change(
        session,
        scope,
        context.identity.user.id,
        request_id,
        "binding_suggestion.approved",
        "binding_suggestion",
        row.id,
    )
    return _suggestion_view(row)


def reject(
    context: AuthContext, suggestion_id: UUID, payload: SuggestionDecision, request_id: UUID
) -> SuggestionView:
    session, scope = context.session, context.identity.scope
    lock_tenant(session, scope, write=True)
    row = _pending(session, scope, suggestion_id)
    row.status = "rejected"
    row.decided_by = context.identity.user.id
    row.decided_at = context.runtime.clock()
    row.decision_rationale = payload.rationale
    session.flush()
    record_change(
        session,
        scope,
        context.identity.user.id,
        request_id,
        "binding_suggestion.rejected",
        "binding_suggestion",
        row.id,
    )
    return _suggestion_view(row)
