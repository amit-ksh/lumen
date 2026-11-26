"""Shared helpers for the TOTP / OIDC suites (F6; ADR-0052). Synthetic lab data only."""

import base64
from datetime import timedelta

from mediguard_api.mfa import totp
from mediguard_api.mfa.vault import MfaVault

from tests.integration.auth_support import ORIGIN, mutation_headers, signin

VAULT_KEY = "synthetic-lab-mfa-key-0123456789abcdef"  # pragma: allowlist secret
JSON_ORIGIN = {"Origin": ORIGIN}


def arm(env) -> None:
    """Gives the auth runtime an MFA key, as the configured key reference would."""
    env.app.state.auth.mfa_vault = MfaVault(VAULT_KEY)


def secret_bytes(encoded: str) -> bytes:
    return base64.b32decode(encoded + "=" * (-len(encoded) % 8))


def step_now(env) -> int:
    return totp.step_at(env.clock().timestamp())


def advance(env, seconds: int) -> None:
    env.clock.now = env.clock.now + timedelta(seconds=seconds)


def login_attempt(env, name="admin", *, tenant="lab-a", client=None):
    return (client or env.client).post(
        "/api/v1/auth/login",
        headers=JSON_ORIGIN,
        json={"tenant_slug": tenant, "username": name, "password": env.passphrase},
    )


def enroll(env, name="admin") -> tuple[bytes, list[str], dict]:
    """Signs in, enrolls and confirms a factor. Returns (secret, recovery codes, session)."""
    arm(env)
    info = signin(env, name)
    begun = env.client.post("/api/v1/auth/mfa/enrollment", headers=mutation_headers(info))
    assert begun.status_code == 200, begun.text
    secret = secret_bytes(begun.json()["secret"])
    confirmed = env.client.post(
        "/api/v1/auth/mfa/enrollment/confirm",
        headers=mutation_headers(info),
        json={"code": totp.code_for(secret, step_now(env))},
    )
    assert confirmed.status_code == 200, confirmed.text
    return secret, confirmed.json()["recovery_codes"], info


def challenge(env, name="admin", **kwargs) -> dict:
    env.client.cookies.clear()
    response = login_attempt(env, name, **kwargs)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["status"] in {"mfa_required", "mfa_enrollment_required"}, body
    return body


def verify(env, token: str, code: str, *, headers=None):
    return env.client.post(
        "/api/v1/auth/mfa/verify",
        headers=JSON_ORIGIN if headers is None else headers,
        json={"challenge_token": token, "code": code},
    )
