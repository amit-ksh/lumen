"""Operator commands: `audit-anchor` and `audit-verify-anchor` (F9; ADR-0055).

Local lab only. Output carries fixed codes and counts, never a key, a credential or a hash
of tenant content beyond the chain head sequence. Anchoring never runs in the request path
and an object-store outage is reported here without affecting ingestion or the application.
"""

import argparse
import sys
import time
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError

from mediguard_api.anchoring.service import (
    AnchorRefused,
    AnchorSigner,
    AnchorVerification,
    anchor_tenant,
    parse_public_keys,
    public_key_line,
    verify_against_database,
    verify_bucket,
)
from mediguard_api.anchoring.store import AnchorStore, S3AnchorStore, StoreError
from mediguard_api.db import database_engine, transaction
from mediguard_api.settings import Settings
from mediguard_api.tenancy.models import Tenant
from mediguard_api.tenancy.operator import OperatorError, validate_lab
from mediguard_api.tenancy.repository import TenantScope

EXIT_OK, EXIT_FAILED, EXIT_FINDINGS, EXIT_DEGRADED = 0, 1, 2, 3
MAX_PUBLIC_KEY_FILE = 4096


def build_store(settings: Settings) -> S3AnchorStore:
    if (
        not settings.audit_anchor_endpoint
        or settings.audit_anchor_access_key is None
        or settings.audit_anchor_secret_key is None
    ):
        raise OperatorError("anchor_store_not_configured")
    try:
        return S3AnchorStore(
            settings.audit_anchor_endpoint,
            settings.audit_anchor_bucket,
            settings.audit_anchor_access_key.get_secret_value(),
            settings.audit_anchor_secret_key.get_secret_value(),
        )
    except StoreError:
        raise OperatorError("anchor_store_not_configured") from None


def build_signer(settings: Settings) -> AnchorSigner:
    if settings.audit_anchor_signing_key is None:
        raise OperatorError("anchor_signing_key_required")
    try:
        return AnchorSigner.from_secret(settings.audit_anchor_signing_key.get_secret_value())
    except AnchorRefused:
        raise OperatorError("anchor_signing_key_invalid") from None


def tenants(engine: Engine, slug: str | None) -> list[tuple[UUID, str]]:
    with transaction(engine) as session:
        query = select(Tenant.id, Tenant.slug).order_by(Tenant.slug)
        if slug:
            query = query.where(Tenant.slug == slug)
        return [(row[0], row[1]) for row in session.execute(query)]


def run_anchor(
    engine: Engine,
    store: AnchorStore,
    signer: AnchorSigner,
    *,
    slug: str | None,
    retention_days: int,
    now: datetime | None = None,
) -> int:
    code = EXIT_OK
    selected = tenants(engine, slug)
    if slug and not selected:
        print("error: tenant_not_found")
        return EXIT_FAILED
    for tenant_id, name in selected:
        try:
            with transaction(engine) as session:
                outcome = anchor_tenant(
                    session,
                    TenantScope(tenant_id),
                    store,
                    signer,
                    now=now or datetime.now(UTC),
                    retention_days=retention_days,
                )
            print(
                f"tenant={name} status={outcome.status} "
                f"anchor_index={outcome.anchor_index} sequence={outcome.last_sequence}"
            )
        except AnchorRefused as refusal:
            print(f"tenant={name} status=refused code={refusal.code}")
            code = (
                EXIT_DEGRADED
                if refusal.code == "anchor_store_unavailable" and code != EXIT_FAILED
                else EXIT_FAILED
            )
        except SQLAlchemyError:
            print(f"tenant={name} status=failed code=database_error")
            code = EXIT_FAILED
    return code


def report(name: str, result: AnchorVerification) -> int:
    state = "ok" if result.ok else "failed"
    print(
        f"tenant={name} status={state} anchors={result.anchors_checked} "
        f"latest_sequence={result.latest_sequence} database_checked={result.db_checked}"
    )
    for finding in result.findings:
        print(f"tenant={name} finding={finding}")
    if result.ok:
        return EXIT_OK
    return EXIT_DEGRADED if result.findings == ["store_unavailable"] else EXIT_FINDINGS


def run_verify(
    store: AnchorStore,
    keys_text: str,
    tenant_list: list[tuple[UUID, str]],
    engine: Engine | None,
) -> int:
    try:
        keys = parse_public_keys(keys_text)
    except AnchorRefused:
        print("error: public_key_invalid")
        return EXIT_FAILED
    code = EXIT_OK
    for tenant_id, name in tenant_list:
        result, anchors = verify_bucket(store, tenant_id, keys)
        if engine is not None and result.findings != ["store_unavailable"]:
            try:
                with transaction(engine) as session:
                    verify_against_database(session, TenantScope(tenant_id), anchors, result)
            except SQLAlchemyError:
                print(f"tenant={name} note=database_unavailable_bucket_only")
        code = max(code, report(name, result))
    return code


def public_keys_text(path: str | None, settings: Settings | None) -> str:
    if path:
        file = Path(path)
        if not file.is_file() or file.stat().st_size > MAX_PUBLIC_KEY_FILE:
            raise OperatorError("public_key_file_invalid")
        return file.read_text(encoding="utf-8")
    if settings is not None and settings.audit_anchor_signing_key is not None:
        return public_key_line(build_signer(settings).public)
    raise OperatorError("public_key_required")


def discover_tenants(store: AnchorStore) -> list[tuple[UUID, str]]:
    found: set[UUID] = set()
    for version in store.list_versions("anchors/"):
        parts = version.key.split("/")
        if len(parts) == 3:
            try:
                found.add(UUID(parts[1]))
            except ValueError:
                continue
    return [(tenant, str(tenant)) for tenant in sorted(found, key=str)]


def verify_command(settings: Settings, args: argparse.Namespace) -> int:
    """Signatures and continuity come from the bucket; the database is optional."""
    store = build_store(settings)
    keys = public_keys_text(args.public_key_file, settings)
    engine: Engine | None = None
    selected: list[tuple[UUID, str]] | None = None
    if args.tenant_id:
        try:
            selected = [(UUID(args.tenant_id), args.tenant_id)]
        except ValueError:
            raise OperatorError("tenant_id_invalid") from None
    try:
        if not args.no_db:
            try:
                validate_lab(settings)
                if settings.database_url is None:
                    raise OperatorError("lab_configuration_required")
                engine = database_engine(settings.database_url.get_secret_value())
                if selected is None:
                    selected = tenants(engine, args.tenant_slug)
            except (OperatorError, SQLAlchemyError):
                print("note: database_unavailable_bucket_only")
                if engine is not None:
                    engine.dispose()
                engine = None
        if selected is None:
            selected = discover_tenants(store)
        return run_verify(store, keys, selected, engine)
    finally:
        if engine is not None:
            engine.dispose()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="audit-anchor")
    parser.add_argument("command", choices=("anchor", "verify", "public-key"))
    parser.add_argument("--tenant-slug")
    parser.add_argument("--public-key-file")
    parser.add_argument("--tenant-id", help="verify with the bucket alone for this tenant id")
    parser.add_argument("--no-db", action="store_true")
    parser.add_argument("--init-bucket", action="store_true")
    parser.add_argument("--loop-seconds", type=int, default=0)
    args = parser.parse_args(argv)
    engine: Engine | None = None
    try:
        settings = Settings()
        if args.command == "verify":
            return verify_command(settings, args)
        if args.command == "public-key":
            print(public_key_line(build_signer(settings).public))
            return EXIT_OK
        validate_lab(settings)
        if settings.database_url is None:
            raise OperatorError("lab_configuration_required")
        engine = database_engine(settings.database_url.get_secret_value())
        store = build_store(settings)
        if args.command == "anchor":
            signer = build_signer(settings)
            if args.init_bucket and isinstance(store, S3AnchorStore):
                store.ensure_bucket(settings.audit_anchor_retention_days)
            while True:
                code = run_anchor(
                    engine,
                    store,
                    signer,
                    slug=args.tenant_slug,
                    retention_days=settings.audit_anchor_retention_days,
                )
                if args.loop_seconds <= 0:
                    return code
                time.sleep(max(30, args.loop_seconds))
        return EXIT_FAILED
    except OperatorError as error:
        print("error:", error)
        return EXIT_FAILED
    except StoreError:
        print("error: anchor_store_unavailable")
        return EXIT_DEGRADED
    except SQLAlchemyError:
        print("error: database_unavailable")
        return EXIT_FAILED
    except Exception:
        print("error: audit_anchor_failed")
        return EXIT_FAILED
    finally:
        if engine is not None:
            engine.dispose()


if __name__ == "__main__":
    sys.exit(main())
