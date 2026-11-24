"""Login challenges: unauthenticated, tenant-scoped, short-lived and single-use (ADR-0052)."""

import re
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Literal
from uuid import UUID, uuid4

from pydantic import SecretStr
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from mediguard_api.auth.proofs import SessionProofs
from mediguard_api.mfa.models import LoginChallenge
from mediguard_api.tenancy.repository import TenantScope

Purpose = Literal["mfa", "enroll", "oidc"]
TTL_SECONDS: dict[str, int] = {"mfa": 300, "enroll": 600, "oidc": 600}
MAX_ATTEMPTS = 5
PRUNE_AFTER = timedelta(hours=1)
PRUNE_LIMIT = 100
TOKEN = re.compile(r"c1\.([0-9a-f]{32})([0-9a-f]{32})\.([A-Za-z0-9_-]{43})")


@dataclass(frozen=True)
class IssuedChallenge:
    token: SecretStr
    record: LoginChallenge

    def __repr__(self) -> str:
        return "IssuedChallenge(<redacted>)"


def parse_token(raw: str) -> tuple[UUID, UUID] | None:
    match = TOKEN.fullmatch(raw)
    return (UUID(hex=match.group(1)), UUID(hex=match.group(2))) if match else None


def issue_challenge(
    session: Session,
    proofs: SessionProofs,
    scope: TenantScope,
    *,
    purpose: Purpose,
    now: datetime,
    user_id: UUID | None = None,
    provider_id: UUID | None = None,
    binding_hash: str | None = None,
    nonce: str | None = None,
) -> IssuedChallenge:
    challenge_id = uuid4()
    token = f"c1.{scope.tenant_id.hex}{challenge_id.hex}.{secrets.token_urlsafe(32)}"
    record = LoginChallenge(
        id=challenge_id,
        tenant_id=scope.tenant_id,
        user_id=user_id,
        purpose=purpose,
        token_hash=proofs.challenge_hash(token),
        provider_id=provider_id,
        binding_hash=binding_hash,
        nonce=nonce,
        attempts=0,
        created_at=now,
        expires_at=now + timedelta(seconds=TTL_SECONDS[purpose]),
    )
    expired = (
        select(LoginChallenge.id)
        .where(
            LoginChallenge.tenant_id == scope.tenant_id,
            LoginChallenge.expires_at < now - PRUNE_AFTER,
        )
        .limit(PRUNE_LIMIT)
    )
    session.execute(
        delete(LoginChallenge).where(
            LoginChallenge.tenant_id == scope.tenant_id, LoginChallenge.id.in_(expired)
        )
    )
    session.add(record)
    session.flush()
    return IssuedChallenge(SecretStr(token), record)


def load_challenge(
    session: Session,
    proofs: SessionProofs,
    raw: str,
    now: datetime,
    *,
    purposes: tuple[Purpose, ...],
) -> LoginChallenge | None:
    """The caller holds the tenant lock. Returns None for any unusable challenge."""
    parsed = parse_token(raw)
    if parsed is None:
        return None
    tenant_id, challenge_id = parsed
    record = session.scalar(
        select(LoginChallenge)
        .where(LoginChallenge.tenant_id == tenant_id, LoginChallenge.id == challenge_id)
        .with_for_update()
    )
    if (
        record is None
        or record.purpose not in purposes
        or record.consumed_at is not None
        or record.expires_at <= now
        or record.attempts >= MAX_ATTEMPTS
        or record.token_hash not in proofs.challenge_hash_candidates(raw)
    ):
        return None
    return record
