"""Operator plane (ADR-0051): CLI-only tenant onboarding, suspension and resume.

There is no cross-tenant browser role and no HTTP surface for these commands. Every command
refuses to run unless the configuration is the local lab (development, loopback developer
database). Output never contains a secret; the one-time admin credential bundle goes to an
ignored private file (ADR-0015 mechanism) and is never printed.
"""

import argparse
import json
import re
import secrets
import subprocess
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Final
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field, SecretStr
from sqlalchemy import select, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from mediguard_api.audit.service import AuditActor, AuditMetadata, append_audit
from mediguard_api.auth.models import Role, User
from mediguard_api.auth.passwords import Passwords
from mediguard_api.auth.service import provision_user
from mediguard_api.db import MIGRATION_HEAD, database_engine, transaction
from mediguard_api.demo.private_files import (
    PrivateFileError,
    _no_link,
    ensure_private_directory,
    read_private,
    write_private_once,
)
from mediguard_api.settings import Settings
from mediguard_api.tenancy.models import Tenant
from mediguard_api.tenancy.repository import TenantScope, create_tenant
from mediguard_api.tenancy.service import record_event, resume_tenant, suspend_tenant

# Same developer ports as the demo seed: 5432 and the per-worktree ranges
# 55440-55449 and 56440-56449.
DEVELOPER_PORTS: Final = frozenset({5432, *range(55440, 55450), *range(56440, 56450)})
SLUG_PATTERN: Final = re.compile(r"^[a-z][a-z0-9-]{1,62}$")
USERNAME_PATTERN: Final = re.compile(r"^[a-z0-9][a-z0-9_.@+-]{0,253}$")
ONBOARD_LOCK_KEY: Final = 7215839104502


class OperatorError(Exception):
    """Carries a fixed, value-free reason code."""


def validate_lab(settings: Settings) -> None:
    """Refuse anything but the local lab: development, AI off, loopback developer database."""
    if (
        settings.app_env != "development"
        or settings.ai_enabled
        or settings.database_url is None
        or settings.session_secret is None
    ):
        raise OperatorError("lab_configuration_required")
    try:
        target = make_url(settings.database_url.get_secret_value())
    except Exception:
        raise OperatorError("lab_configuration_required") from None
    if (
        target.drivername != "postgresql+psycopg"
        or target.host not in {"127.0.0.1", "localhost"}
        or (target.port or 5432) not in DEVELOPER_PORTS
        or target.database != "mediguard_dev"
        or target.username != "mediguard"
        or target.query
    ):
        raise OperatorError("lab_configuration_required")


class TenantBundle(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, hide_input_in_errors=True)
    schema_version: int = Field(default=1, ge=1, le=1)
    tenant_slug: str = Field(pattern=r"^[a-z][a-z0-9-]{1,62}$")
    admin_username: str = Field(min_length=1, max_length=254)
    admin_password: SecretStr = Field(min_length=12, max_length=512)

    def delivery_bytes(self) -> bytes:
        """Only the exclusive private-file sink calls this; repr and dumps stay redacted."""
        return json.dumps(
            {
                "schema_version": 1,
                "tenant_slug": self.tenant_slug,
                "admin_username": self.admin_username,
                "admin_password": self.admin_password.get_secret_value(),
            },
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")


@dataclass(frozen=True)
class OnboardResult:
    status: str  # "created" or "already_onboarded"
    tenant_id: UUID


def check_inputs(slug: str, display_name: str, admin_username: str) -> None:
    if (
        not SLUG_PATTERN.fullmatch(slug)
        or not USERNAME_PATTERN.fullmatch(admin_username)
        or not 1 <= len(display_name.strip()) <= 100
        or any(ord(character) < 32 for character in display_name)
    ):
        raise OperatorError("invalid_input")


def onboard_tenant(
    session: Session,
    path: Path,
    *,
    slug: str,
    display_name: str,
    admin_username: str,
    passwords: Passwords,
    now: datetime,
) -> OnboardResult:
    """Create the tenant, its audit head, a lifecycle event and the first administrator.

    The private bundle is written (and fsynced) before the domain commit; a failed commit leaves
    the same bundle for a safe retry. An existing slug with no matching bundle is a conflict.
    """
    if not session.in_transaction():
        raise OperatorError("transaction_required")
    check_inputs(slug, display_name, admin_username)
    session.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": ONBOARD_LOCK_KEY})
    if list(session.execute(text("SELECT version_num FROM alembic_version")).scalars()) != [
        MIGRATION_HEAD
    ]:
        raise OperatorError("schema_not_ready")
    existing = session.scalar(select(Tenant.id).where(Tenant.slug == slug))
    bundle: TenantBundle | None = None
    if path.exists():
        try:
            bundle = TenantBundle.model_validate_json(read_private(path, durable=True))
        except (PrivateFileError, ValueError):
            raise OperatorError("bundle_invalid") from None
        if bundle.tenant_slug != slug or bundle.admin_username != admin_username:
            raise OperatorError("bundle_conflict")
    if existing is not None:
        if bundle is None:
            raise OperatorError("slug_conflict")
        admin = session.scalar(
            select(User).where(
                User.tenant_id == existing,
                User.username == admin_username,
                User.role == Role.ADMIN,
            )
        )
        if admin is None or not passwords.verify(
            bundle.admin_password.get_secret_value(), admin.password_hash
        ):
            raise OperatorError("bundle_conflict")
        return OnboardResult("already_onboarded", existing)
    if bundle is None:
        bundle = TenantBundle(
            tenant_slug=slug,
            admin_username=admin_username,
            admin_password=SecretStr(secrets.token_urlsafe(32)),
        )
        try:
            write_private_once(path, bundle.delivery_bytes())
        except (PrivateFileError, OSError):
            raise OperatorError("bundle_write_failed") from None
    tenant_id = uuid4()
    scope = TenantScope(tenant_id)
    system = AuditActor(actor_type="system")
    create_tenant(session, tenant_id=tenant_id, slug=slug, display_name=display_name.strip())
    record_event(
        session,
        tenant_id,
        event_type="onboarded",
        from_state=None,
        to_state="active",
        reason_code="operator_request",
        now=now,
    )
    append_audit(
        session,
        scope,
        actor=system,
        action="tenant.created",
        resource_type="tenant",
        resource_id=tenant_id,
        request_id=uuid4(),
        metadata=AuditMetadata(reason_code="operator_request"),
    )
    provision_user(
        session,
        scope,
        actor=system,
        user_id=uuid4(),
        username=admin_username,
        display_name="Tenant administrator",
        password_hash=passwords.hash(bundle.admin_password.get_secret_value()),
        role=Role.ADMIN,
        request_id=uuid4(),
    )
    return OnboardResult("created", tenant_id)


def delivery_path(root: Path, slug: str) -> Path:
    if not SLUG_PATTERN.fullmatch(slug):
        raise OperatorError("invalid_input")
    if not (root / "AGENTS.md").is_file() or not (root / "uv.lock").is_file():
        raise OperatorError("repository_root_required")
    generated = root / "data" / "generated"
    path = generated / "tenants" / slug / "credentials.json"
    for candidate in (root / "data", generated, generated / "tenants", path.parent, path):
        if candidate.exists():
            _no_link(candidate)
        if candidate.is_symlink() or not candidate.resolve().is_relative_to(root):
            raise OperatorError("unsafe_delivery_path")
    ignored = subprocess.run(
        ["git", "check-ignore", "--quiet", "--", str(path)],
        cwd=root,
        capture_output=True,
        check=False,
    )
    if ignored.returncode != 0:
        raise OperatorError("ignored_delivery_required")
    generated.mkdir(parents=True, exist_ok=True)
    try:
        ensure_private_directory(generated / "tenants")
        ensure_private_directory(path.parent)
    except (PrivateFileError, OSError):
        raise OperatorError("unsafe_delivery_path") from None
    return path


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="mg tenant", description="Local-lab operator commands.")
    parser.add_argument("command", choices=("onboard", "suspend", "resume"))
    parser.add_argument("--slug", required=True)
    parser.add_argument("--name", default=None, help="onboard only: display name")
    parser.add_argument("--admin-username", default="admin", help="onboard only")
    return parser


def run(argv: list[str], settings: Settings | None = None, root: Path | None = None) -> int:
    engine = None
    try:
        args = build_parser().parse_args(argv)
        settings = settings or Settings()
        validate_lab(settings)
        assert settings.database_url is not None
        if args.command == "onboard" and not args.name:
            raise OperatorError("invalid_input")
        if not SLUG_PATTERN.fullmatch(args.slug):
            raise OperatorError("invalid_input")
        engine = database_engine(settings.database_url.get_secret_value())
        now = datetime.now(UTC)
        with transaction(engine) as session:
            if args.command == "onboard":
                path = delivery_path((root or Path.cwd()).resolve(), args.slug)
                onboarded = onboard_tenant(
                    session,
                    path,
                    slug=args.slug,
                    display_name=args.name,
                    admin_username=args.admin_username,
                    passwords=Passwords(),
                    now=now,
                )
                print("tenant_status:", onboarded.status)
                print("credentials_file:", path)
                print("synthetic_only: true; one-time bundle, never printed")
            else:
                from mediguard_api.errors import ApiError

                try:
                    action = suspend_tenant if args.command == "suspend" else resume_tenant
                    outcome = action(session, args.slug, now, uuid4())
                except ApiError:
                    raise OperatorError("tenant_not_found") from None
                print("tenant_status:", outcome)
        return 0
    except OperatorError as error:
        print("error:", error)
        return 1
    except SystemExit:
        raise
    except Exception:
        # Never echo DSNs, bundles, validation input or raw exception text.
        print("error: tenant_command_failed")
        return 1
    finally:
        if engine is not None:
            engine.dispose()
