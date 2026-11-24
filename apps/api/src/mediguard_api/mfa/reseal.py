"""Operator command: rewrite legacy `v1.` TOTP seals as AES-256-GCM `v2.` (ADR-0053).

Local lab only (same refusal as the tenant operator plane). Output carries counts, never a
secret, a sealed value or an identifier.
"""

from sqlalchemy import select
from sqlalchemy.orm import Session

from mediguard_api.db import database_engine, transaction
from mediguard_api.mfa.models import UserMfaFactor
from mediguard_api.mfa.vault import MfaVault, VaultError
from mediguard_api.settings import Settings
from mediguard_api.tenancy.operator import OperatorError, validate_lab


def reseal_all(session: Session, vault: MfaVault) -> tuple[int, int]:
    """Returns (resealed, unreadable). An unreadable seal is left untouched."""
    resealed = unreadable = 0
    factors = session.scalars(
        select(UserMfaFactor).where(UserMfaFactor.secret_sealed.like("v1.%")).with_for_update()
    )
    for factor in factors:
        try:
            secret = vault.open(factor.secret_sealed, factor.tenant_id, factor.user_id)
        except VaultError:
            unreadable += 1
            continue
        factor.secret_sealed = vault.seal(secret, factor.tenant_id, factor.user_id)
        resealed += 1
    return resealed, unreadable


def run(settings: Settings | None = None) -> int:
    engine = None
    try:
        settings = settings or Settings()
        validate_lab(settings)
        if settings.mfa_key is None or settings.database_url is None:
            raise OperatorError("mfa_key_required")
        engine = database_engine(settings.database_url.get_secret_value())
        with transaction(engine) as session:
            resealed, unreadable = reseal_all(
                session, MfaVault(settings.mfa_key.get_secret_value())
            )
        print(f"resealed: {resealed}")
        print(f"unreadable: {unreadable}")
        return 0 if unreadable == 0 else 1
    except OperatorError as error:
        print("error:", error)
        return 1
    except Exception:
        print("error: mfa_reseal_failed")
        return 1
    finally:
        if engine is not None:
            engine.dispose()


if __name__ == "__main__":
    raise SystemExit(run())
