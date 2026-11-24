"""TOTP enrollment, second-factor verification and recovery codes (ADR-0052).

Verification failures return None (never raise) so the caller can commit attempt counters
and audit records before it answers with an error.
"""

from dataclasses import dataclass
from datetime import datetime
from typing import Any, cast
from uuid import UUID

from sqlalchemy import CursorResult, delete, func, select, update
from sqlalchemy.orm import Session

from mediguard_api.audit.service import AuditActor, AuditMetadata, append_audit
from mediguard_api.auth.models import User
from mediguard_api.auth.proofs import SessionProofs
from mediguard_api.errors import ApiError
from mediguard_api.mfa import totp
from mediguard_api.mfa.models import MfaRecoveryCode, UserMfaFactor
from mediguard_api.mfa.qr import encode as qr_encode
from mediguard_api.mfa.vault import MfaVault, VaultError
from mediguard_api.tenancy.models import Tenant
from mediguard_api.tenancy.repository import TenantScope

ISSUER = "MediGuard Lab"


@dataclass(frozen=True)
class Enrollment:
    secret: str
    otpauth_uri: str
    qr_rows: list[str]


def require_vault(vault: MfaVault | None) -> MfaVault:
    if vault is None:
        raise ApiError(503, "mfa_unavailable", "Multi-factor authentication is not configured")
    return vault


def get_factor(
    session: Session, scope: TenantScope, user_id: UUID, *, lock: bool = False
) -> UserMfaFactor | None:
    query = select(UserMfaFactor).where(
        UserMfaFactor.tenant_id == scope.tenant_id, UserMfaFactor.user_id == user_id
    )
    return session.scalar(query.with_for_update() if lock else query)


def active_factor(session: Session, scope: TenantScope, user_id: UUID) -> UserMfaFactor | None:
    factor = get_factor(session, scope, user_id)
    return factor if factor is not None and factor.status == "active" else None


def remaining_recovery_codes(session: Session, scope: TenantScope, user_id: UUID) -> int:
    return (
        session.scalar(
            select(func.count())
            .select_from(MfaRecoveryCode)
            .where(
                MfaRecoveryCode.tenant_id == scope.tenant_id,
                MfaRecoveryCode.user_id == user_id,
                MfaRecoveryCode.used_at.is_(None),
            )
        )
        or 0
    )


def begin_enrollment(
    session: Session, vault: MfaVault, scope: TenantScope, user: User, now: datetime
) -> Enrollment:
    existing = get_factor(session, scope, user.id, lock=True)
    if existing is not None and existing.status == "active":
        raise ApiError(409, "mfa_already_enrolled", "A factor is already enrolled")
    if existing is not None:
        session.delete(existing)
        session.flush()
    secret = totp.new_secret()
    session.add(
        UserMfaFactor(
            tenant_id=scope.tenant_id,
            user_id=user.id,
            kind="totp",
            status="pending",
            secret_sealed=vault.seal(secret, scope.tenant_id, user.id),
            created_at=now,
        )
    )
    session.flush()
    uri = totp.provisioning_uri(secret, user.username, ISSUER)
    return Enrollment(totp.encode_secret(secret), uri, qr_encode(uri))


def _open_secret(vault: MfaVault, factor: UserMfaFactor) -> bytes | None:
    """Opens the factor's secret; a legacy `v1.` seal is rewritten as `v2.` (ADR-0053)."""
    try:
        secret = vault.open(factor.secret_sealed, factor.tenant_id, factor.user_id)
    except VaultError:
        return None
    if vault.needs_reseal(factor.secret_sealed):
        factor.secret_sealed = vault.seal(secret, factor.tenant_id, factor.user_id)
    return secret


def confirm_enrollment(
    session: Session,
    proofs: SessionProofs,
    vault: MfaVault,
    scope: TenantScope,
    user: User,
    code: str,
    now: datetime,
    request_id: UUID,
) -> list[str] | None:
    """Returns the recovery codes (shown once), or None for a wrong code."""
    factor = get_factor(session, scope, user.id, lock=True)
    if factor is None or factor.status != "pending":
        return None
    secret = _open_secret(vault, factor)
    step = totp.verify(secret, code, totp.step_at(now.timestamp()), None) if secret else None
    if step is None:
        return None
    factor.status = "active"
    factor.confirmed_at = now
    factor.last_used_step = step
    codes = replace_recovery_codes(session, proofs, scope, user.id, now)
    append_audit(
        session,
        scope,
        actor=AuditActor(actor_type="user", user_id=user.id),
        action="mfa.enrolled",
        resource_type="mfa_factor",
        resource_id=factor.id,
        request_id=request_id,
    )
    return codes


def replace_recovery_codes(
    session: Session, proofs: SessionProofs, scope: TenantScope, user_id: UUID, now: datetime
) -> list[str]:
    session.execute(
        delete(MfaRecoveryCode).where(
            MfaRecoveryCode.tenant_id == scope.tenant_id, MfaRecoveryCode.user_id == user_id
        )
    )
    codes: list[str] = []
    while len(codes) < totp.RECOVERY_COUNT:
        code = totp.new_recovery_code()
        if code not in codes:
            codes.append(code)
    for code in codes:
        normalized = totp.normalize_recovery_code(code)
        assert normalized is not None
        session.add(
            MfaRecoveryCode(
                tenant_id=scope.tenant_id,
                user_id=user_id,
                code_hash=proofs.recovery_code_hash(normalized),
                created_at=now,
            )
        )
    session.flush()
    return codes


def check_second_factor(
    session: Session,
    proofs: SessionProofs,
    vault: MfaVault | None,
    scope: TenantScope,
    user_id: UUID,
    code: str,
    now: datetime,
) -> bool:
    """A TOTP code (replay-guarded by the last used step) or an unused recovery code."""
    factor = get_factor(session, scope, user_id, lock=True)
    if factor is None or factor.status != "active":
        return False
    candidate = code.strip()
    if totp.CODE_PATTERN.fullmatch(candidate):
        if vault is None:
            return False
        secret = _open_secret(vault, factor)
        step = (
            totp.verify(secret, candidate, totp.step_at(now.timestamp()), factor.last_used_step)
            if secret
            else None
        )
        if step is None:
            return False
        factor.last_used_step = step
        return True
    normalized = totp.normalize_recovery_code(candidate)
    if normalized is None:
        return False
    statement = (
        update(MfaRecoveryCode)
        .where(
            MfaRecoveryCode.tenant_id == scope.tenant_id,
            MfaRecoveryCode.user_id == user_id,
            MfaRecoveryCode.used_at.is_(None),
            MfaRecoveryCode.code_hash.in_(proofs.recovery_code_hash_candidates(normalized)),
        )
        .values(used_at=now)
    )
    consumed = cast("CursorResult[Any]", session.execute(statement))
    return bool(consumed.rowcount == 1)


def remove_factor(
    session: Session, scope: TenantScope, user: User, actor: AuditActor, request_id: UUID
) -> None:
    factor = get_factor(session, scope, user.id, lock=True)
    if factor is None:
        raise ApiError(404, "not_found", "Resource not found")
    factor_id = factor.id
    session.execute(
        delete(MfaRecoveryCode).where(
            MfaRecoveryCode.tenant_id == scope.tenant_id, MfaRecoveryCode.user_id == user.id
        )
    )
    session.delete(factor)
    session.flush()
    append_audit(
        session,
        scope,
        actor=actor,
        action="mfa.removed",
        resource_type="mfa_factor",
        resource_id=factor_id,
        request_id=request_id,
        metadata=AuditMetadata(),
    )


def set_policy(
    session: Session,
    scope: TenantScope,
    admin: User,
    required: bool,
    request_id: UUID,
) -> bool:
    tenant = session.scalar(select(Tenant).where(Tenant.id == scope.tenant_id).with_for_update())
    if tenant is None:
        raise ApiError(404, "not_found", "Resource not found")
    if required and active_factor(session, scope, admin.id) is None:
        raise ApiError(
            409, "mfa_enrollment_required", "Enroll your own factor before requiring MFA"
        )
    if tenant.mfa_required != required:
        tenant.mfa_required = required
        session.flush()
        append_audit(
            session,
            scope,
            actor=AuditActor(actor_type="user", user_id=admin.id),
            action="mfa.policy_updated",
            resource_type="tenant",
            resource_id=tenant.id,
            request_id=request_id,
            metadata=AuditMetadata(fields_changed=("mfa_required",)),
        )
    return tenant.mfa_required
