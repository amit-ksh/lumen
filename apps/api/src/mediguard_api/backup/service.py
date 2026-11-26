"""Off-host backup and restore drill (F10; ADR-0056). Local lab only; not an agreed RPO/RTO.

Backup: a consistent snapshot (exported snapshot shared with pg_dump), exact table counts and the
index list from the same snapshot, the existing retention recovery record, all encrypted with
AES-256-GCM and written once to a separate object-lock bucket (archive first, manifest last).
Drill: download, digest, decrypt, restore into a fresh owned database, compare, run the recovery
verifier, verify each audit chain and the F9 anchors, then always drop the owned database.
"""

import json
import math
import re
import secrets
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from typing import Any

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from sqlalchemy import select, text
from sqlalchemy.engine import URL, Engine
from sqlalchemy.exc import SQLAlchemyError

from mediguard_api.anchoring.service import (
    AnchorRefused,
    AnchorVerification,
    verify_against_database,
    verify_bucket,
)
from mediguard_api.anchoring.store import AnchorStore, StoreError
from mediguard_api.backup import crypto, pg
from mediguard_api.backup.crypto import BackupError
from mediguard_api.db import MIGRATION_HEAD, database_engine, transaction
from mediguard_api.retention.recovery import (
    capture_record,
    check_record,
    snapshot,
)
from mediguard_api.retention.recovery_record import RECORD_BYTE_LIMIT, RecoveryBlocked, read_record
from mediguard_api.tenancy.models import Tenant
from mediguard_api.tenancy.repository import TenantScope

LABEL = "local lab only; not an agreed RPO/RTO"
PREFIX = "backups/"
BACKUP_ID = re.compile(r"\d{8}T\d{6}Z-[a-f0-9]{8}")
MAX_TABLES = 500
STALE_BACKUP_FINDINGS = frozenset({"chain_truncated", "anchor_unrecorded"})


ObjectStore = AnchorStore


def _archive_key(backup_id: str) -> str:
    return f"{PREFIX}{backup_id}/archive.enc"


def _manifest_key(backup_id: str) -> str:
    return f"{PREFIX}{backup_id}/manifest.json"


def _ident(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


def table_counts(session: Any) -> dict[str, int]:
    names = list(
        session.scalars(
            text("SELECT tablename FROM pg_tables WHERE schemaname = 'public' ORDER BY tablename")
        )
    )
    if not names or len(names) > MAX_TABLES:
        raise BackupError("table_inventory_invalid")
    # Excluded tables are never dumped, so the backup records them as empty (ADR-0063).
    return {
        name: 0
        if name in pg.EXCLUDED_DATA_TABLES
        else int(session.scalar(text(f"SELECT count(*) FROM public.{_ident(name)}")) or 0)
        for name in names
    }


def session_count(engine: Engine, table: str) -> int:
    with transaction(engine) as session:
        return int(session.scalar(text(f"SELECT count(*) FROM public.{_ident(table)}")) or 0)


def index_list(session: Any) -> list[list[str]]:
    rows = session.execute(
        text(
            "SELECT tablename, indexname, indexdef FROM pg_indexes "
            "WHERE schemaname = 'public' ORDER BY tablename, indexname"
        )
    )
    return [[str(a), str(b), str(c)] for a, b, c in rows]


@dataclass
class BackupResult:
    backup_id: str
    created_at: datetime
    archive_bytes: int
    plaintext_bytes: int
    table_count: int
    row_total: int
    seconds: float


def create_backup(
    source_url: str,
    store: ObjectStore,
    secret: str,
    *,
    retention_days: int = 1,
    now: Callable[[], datetime] = lambda: datetime.now(UTC),
) -> BackupResult:
    started = time.perf_counter()
    source = pg.require_source(source_url)
    container = pg.find_container(int(source.port or 0))
    fingerprint = crypto.key_fingerprint(secret)
    engine = database_engine(source.render_as_string(hide_password=False))
    try:
        try:
            with snapshot(engine) as session:
                session.execute(text("SET LOCAL statement_timeout = '300s'"))
                snapshot_id = str(session.scalar(text("SELECT pg_export_snapshot()")))
                counts = table_counts(session)
                indexes = index_list(session)
                record = capture_record(session).canonical_bytes()
                version = str(session.scalar(text("SHOW server_version")))
                dump = pg.dump_database(container, source, snapshot_id)
        except RecoveryBlocked as blocked:
            raise BackupError(f"source_not_backup_ready_{blocked}") from None
        except SQLAlchemyError:
            raise BackupError("source_unavailable") from None
    finally:
        engine.dispose()
    if len(record) > RECORD_BYTE_LIMIT:
        raise BackupError("recovery_record_limit")
    created = now()
    backup_id = f"{created.strftime('%Y%m%dT%H%M%SZ')}-{secrets.token_hex(4)}"
    meta = {
        "format": 1,
        "backup_id": backup_id,
        "created_at": created.isoformat(),
        "schema_revision": MIGRATION_HEAD,
        "server_version": version,
        "table_counts": counts,
        "indexes": indexes,
        "record_sha256": sha256(record).hexdigest(),
    }
    plaintext = crypto.pack(meta, record, dump)
    archive = crypto.seal(secret, backup_id, plaintext)
    manifest = {
        "format": 1,
        "backup_id": backup_id,
        "created_at": created.isoformat(),
        "schema_revision": MIGRATION_HEAD,
        "archive_sha256": sha256(archive).hexdigest(),
        "archive_bytes": len(archive),
        "key_fingerprint": fingerprint,
        "table_count": len(counts),
        "row_total": sum(counts.values()),
        "label": LABEL,
    }
    retain_until = created + timedelta(days=retention_days)
    try:
        store.put_once(_archive_key(backup_id), archive, retain_until)
        store.put_once(
            _manifest_key(backup_id),
            json.dumps(manifest, sort_keys=True, separators=(",", ":")).encode(),
            retain_until,
        )
    except StoreError:
        raise BackupError("backup_store_write_failed") from None
    return BackupResult(
        backup_id,
        created,
        len(archive),
        len(plaintext),
        len(counts),
        sum(counts.values()),
        time.perf_counter() - started,
    )


def _read_original(store: ObjectStore, key: str) -> tuple[bytes, bool]:
    """The earliest locked version of a key, and whether later versions exist."""
    try:
        versions = [v for v in store.list_versions(key) if v.key == key and not v.delete_marker]
    except StoreError:
        raise BackupError("backup_store_unavailable") from None
    if not versions:
        raise BackupError("object_missing")
    original = versions[-1]
    try:
        return store.get(key, original.version_id), len(versions) > 1
    except StoreError:
        raise BackupError("object_missing") from None


def latest_backup_id(store: ObjectStore) -> str:
    try:
        listed = store.list_versions(PREFIX)
    except StoreError:
        raise BackupError("backup_store_unavailable") from None
    ids = sorted(
        {
            parts[1]
            for version in listed
            if (parts := version.key.split("/"))[-1] == "manifest.json"
            and len(parts) == 3
            and BACKUP_ID.fullmatch(parts[1])
        },
        reverse=True,
    )
    if not ids:
        raise BackupError("no_backup_found")
    return ids[0]


@dataclass
class DrillResult:
    ok: bool = False
    backup_id: str = ""
    rpo_seconds: float | None = None
    rto_seconds: float | None = None
    phases: dict[str, float] = field(default_factory=dict)
    table_count: int = 0
    row_total: int = 0
    archive_bytes: int = 0
    findings: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    anchor_status: str = "not_checked"
    cleanup: str = "not_needed"
    failure: str | None = None


def _tenant_ids(engine: Engine) -> list[Any]:
    with transaction(engine) as session:
        return list(session.scalars(select(Tenant.id).order_by(Tenant.id)))


def run_drill(
    server_url: str,
    store: ObjectStore,
    secret: str,
    *,
    backup_id: str | None = None,
    anchor_store: AnchorStore | None = None,
    anchor_keys: Mapping[str, Ed25519PublicKey] | None = None,
    now: Callable[[], datetime] = lambda: datetime.now(UTC),
) -> DrillResult:
    result = DrillResult()
    started = time.perf_counter()
    mark = started

    def phase(name: str) -> None:
        nonlocal mark
        tick = time.perf_counter()
        result.phases[name] = round(tick - mark, 4)
        mark = tick

    try:
        server = pg.require_drill_server(server_url)
        container = pg.find_container(int(server.port or 0))
        chosen = backup_id or latest_backup_id(store)
        if not BACKUP_ID.fullmatch(chosen):
            raise BackupError("backup_id_invalid")
        result.backup_id = chosen
        manifest_raw, manifest_multi = _read_original(store, _manifest_key(chosen))
        try:
            manifest = json.loads(manifest_raw)
            created = datetime.fromisoformat(str(manifest["created_at"]))
            expected_digest = str(manifest["archive_sha256"])
        except (ValueError, KeyError, TypeError):
            raise BackupError("manifest_invalid") from None
        result.rpo_seconds = round((now() - created).total_seconds(), 3)
        archive, archive_multi = _read_original(store, _archive_key(chosen))
        for flag, name in ((manifest_multi, "manifest"), (archive_multi, "archive")):
            if flag:
                result.warnings.append(f"{name}_has_later_versions")
        result.archive_bytes = len(archive)
        phase("download")
        if not secrets.compare_digest(sha256(archive).hexdigest(), expected_digest):
            raise BackupError("archive_digest_mismatch")
        bundle = crypto.unpack(crypto.open_sealed(secret, chosen, archive))
        if bundle.meta.get("backup_id") != chosen:
            raise BackupError("archive_identity_mismatch")
        phase("verify_decrypt")
        record = read_record(bundle.record, str(bundle.meta.get("record_sha256", "")))
        counts_expected = bundle.meta.get("table_counts")
        indexes_expected = bundle.meta.get("indexes")
        if not isinstance(counts_expected, dict) or not isinstance(indexes_expected, list):
            raise BackupError("archive_format_invalid")
        with pg.owned_database(server) as target:
            result.cleanup = "pending"
            try:
                _restore_and_verify(
                    result,
                    container,
                    target,
                    bundle,
                    record,
                    counts_expected,
                    indexes_expected,
                    anchor_store,
                    anchor_keys,
                    phase,
                )
            finally:
                result.rto_seconds = round(time.perf_counter() - started, 3)
        result.cleanup = "dropped"
        phase("cleanup")
        result.ok = not result.findings
    except BackupError as error:
        result.failure = error.code
        result.ok = False
    except RecoveryBlocked as blocked:
        result.failure = f"recovery_verifier_{blocked}"
    except Exception:
        result.failure = "drill_failed"
    if result.cleanup == "pending":
        result.cleanup = (
            "drop_failed"
            if result.failure == "drill_database_drop_failed"
            else "dropped_after_failure"
        )
    if result.rto_seconds is None:
        result.rto_seconds = round(time.perf_counter() - started, 3)
    return result


def _restore_and_verify(
    result: DrillResult,
    container: str,
    target: URL,
    bundle: crypto.Bundle,
    record: Any,
    counts_expected: dict[str, Any],
    indexes_expected: list[Any],
    anchor_store: AnchorStore | None,
    anchor_keys: Mapping[str, Ed25519PublicKey] | None,
    phase: Callable[[str], None],
) -> None:
    pg.restore_database(container, target, bundle.dump)
    phase("restore")
    engine = database_engine(target.render_as_string(hide_password=False))
    try:
        with snapshot(engine) as session:
            session.execute(text("SET LOCAL statement_timeout = '300s'"))
            counts = table_counts(session)
            indexes = index_list(session)
            revision = session.scalar(text("SELECT version_num FROM alembic_version"))
        for excluded in pg.EXCLUDED_DATA_TABLES:
            if session_count(engine, excluded):
                result.findings.append(f"excluded_table_not_empty:{excluded}")
        result.table_count = len(counts)
        result.row_total = sum(counts.values())
        if counts != {k: int(v) for k, v in counts_expected.items()}:
            result.findings.append("row_counts_differ")
        if indexes != indexes_expected:
            result.findings.append("indexes_differ")
        if revision != bundle.meta.get("schema_revision") or revision != MIGRATION_HEAD:
            result.findings.append("schema_revision_differs")
        phase("compare")
        with snapshot(engine) as session:
            check_record(record, session)
        phase("recovery_verifier")
        _check_audit_and_anchors(result, engine, anchor_store, anchor_keys)
        phase("audit_and_anchor")
    except RecoveryBlocked as blocked:
        result.findings.append(f"recovery_verifier_{blocked}")
    finally:
        engine.dispose()


def _check_audit_and_anchors(
    result: DrillResult,
    engine: Engine,
    anchor_store: AnchorStore | None,
    anchor_keys: Mapping[str, Ed25519PublicKey] | None,
) -> None:
    tenants = _tenant_ids(engine)
    with transaction(engine) as session:
        anchored = int(session.scalar(text("SELECT count(*) FROM audit_anchors")) or 0)
    if anchor_store is None or not anchor_keys:
        if anchored:
            result.findings.append("anchor_store_required_for_restored_anchors")
            result.anchor_status = "unchecked_store_not_configured"
        else:
            result.anchor_status = "none_recorded"
        # The chain itself is still verified below through an empty anchor list.
        anchor_store = None
    else:
        result.anchor_status = "verified"
    for tenant_id in tenants:
        verification = AnchorVerification()
        anchors: list[Any] = []
        if anchor_store is not None and anchor_keys:
            verification, anchors = verify_bucket(anchor_store, tenant_id, anchor_keys)
        with transaction(engine) as session:
            try:
                verify_against_database(session, TenantScope(tenant_id), anchors, verification)
            except AnchorRefused:
                verification.fail("anchor_verification_refused")
        for finding in verification.findings:
            if finding in STALE_BACKUP_FINDINGS:
                result.warnings.append(f"restored_behind_newest_anchor:{finding}")
                if result.anchor_status == "verified":
                    result.anchor_status = "backup_older_than_newest_anchor"
            else:
                result.findings.append(f"audit_or_anchor:{finding}")
                result.anchor_status = "failed"


def percentile(values: list[float], fraction: float) -> float:
    """Nearest-rank percentile on a small sample."""
    ordered = sorted(values)
    if not ordered:
        return 0.0
    return ordered[max(1, math.ceil(fraction * len(ordered))) - 1]
