"""Local TOTP MFA (F6; ADR-0052): enrollment, challenge login, drift, replay, brute force."""

import logging
from uuid import uuid4

import pytest
from alembic import command
from mediguard_api.audit.service import verify_chain
from mediguard_api.auth.models import BrowserSession
from mediguard_api.db import MIGRATION_HEAD, transaction
from mediguard_api.mfa import totp
from mediguard_api.mfa.models import LoginChallenge, MfaRecoveryCode, UserMfaFactor
from mediguard_api.mfa.vault import MfaVault
from mediguard_api.tenancy.service import suspend_tenant
from sqlalchemy import func, select, text

from tests.conftest import migration_config
from tests.integration.auth_support import mutation_headers, signin
from tests.integration.mfa_support import (
    JSON_ORIGIN,
    VAULT_KEY,
    advance,
    arm,
    challenge,
    enroll,
    login_attempt,
    secret_bytes,
    step_now,
    verify,
)

pytestmark = pytest.mark.postgres
ME = "/api/v1/auth/me"


def sessions_for(env, name="admin") -> int:
    with transaction(env.engine) as session:
        return session.scalar(
            select(func.count())
            .select_from(BrowserSession)
            .where(BrowserSession.user_id == env.ids[name])
        )


# ----------------------------------------------------------------- enrollment


def test_enrollment_needs_a_configured_key(auth_env):
    info = signin(auth_env)
    response = auth_env.client.post("/api/v1/auth/mfa/enrollment", headers=mutation_headers(info))
    assert response.status_code == 503 and response.json()["error"]["code"] == "mfa_unavailable"
    status = auth_env.client.get("/api/v1/auth/mfa").json()
    assert status["available"] is False and status["enrolled"] is False


def test_enroll_confirm_and_status(auth_env):
    env = auth_env
    arm(env)
    info = signin(env)
    begun = env.client.post("/api/v1/auth/mfa/enrollment", headers=mutation_headers(info))
    body = begun.json()
    assert begun.headers["cache-control"] == "no-store"
    assert (
        body["otpauth_uri"].startswith("otpauth://totp/") and body["secret"] in body["otpauth_uri"]
    )
    rows = body["qr_rows"]
    assert 21 <= len(rows) <= 100 and all(len(row) == len(rows) for row in rows)
    assert set("".join(rows)) <= {"0", "1"}
    assert env.client.get("/api/v1/auth/mfa").json()["pending"] is True
    wrong = env.client.post(
        "/api/v1/auth/mfa/enrollment/confirm",
        headers=mutation_headers(info),
        json={
            "code": "000000"
            if totp.code_for(secret_bytes(body["secret"]), step_now(env)) != "000000"
            else "111111"
        },
    )
    assert wrong.status_code == 422
    good = env.client.post(
        "/api/v1/auth/mfa/enrollment/confirm",
        headers=mutation_headers(info),
        json={"code": totp.code_for(secret_bytes(body["secret"]), step_now(env))},
    )
    assert good.status_code == 200 and len(good.json()["recovery_codes"]) == 10
    assert good.headers["cache-control"] == "no-store"
    status = env.client.get("/api/v1/auth/mfa").json()
    assert status == {
        "available": True,
        "enrolled": True,
        "pending": False,
        "recovery_codes_remaining": 10,
        "policy_required": False,
    }
    again = env.client.post("/api/v1/auth/mfa/enrollment", headers=mutation_headers(info))
    assert again.status_code == 409
    with transaction(env.engine) as session:
        factor = session.scalar(select(UserMfaFactor))
        assert factor.secret_sealed.startswith("v2.") and body["secret"] not in factor.secret_sealed
        hashes = list(session.scalars(select(MfaRecoveryCode.code_hash)))
        assert len(hashes) == 10
        for code in good.json()["recovery_codes"]:
            assert code not in hashes and code.replace("-", "") not in hashes


def test_mutating_mfa_routes_require_csrf_and_origin(auth_env):
    env = auth_env
    arm(env)
    info = signin(env)
    for path, body in [
        ("/api/v1/auth/mfa/enrollment", None),
        ("/api/v1/auth/mfa/enrollment/confirm", {"code": "123456"}),
        ("/api/v1/auth/mfa/remove", {"password": "x", "code": "123456"}),
    ]:
        no_csrf = env.client.post(path, headers=JSON_ORIGIN, json=body)
        assert no_csrf.status_code == 403 and no_csrf.json()["error"]["code"] == "csrf_rejected"
        no_origin = env.client.post(path, headers={"X-CSRF-Token": info["csrf_token"]}, json=body)
        assert no_origin.status_code == 403
    put = env.client.put(
        "/api/v1/auth/mfa/policy", headers=JSON_ORIGIN, json={"mfa_required": False}
    )
    assert put.status_code == 403


def test_verify_and_challenge_routes_require_the_web_origin(auth_env):
    env = auth_env
    enroll(env)
    token = challenge(env)["challenge_token"]
    for path, body in [
        ("/api/v1/auth/mfa/verify", {"challenge_token": token, "code": "123456"}),
        ("/api/v1/auth/mfa/challenge/enrollment", {"challenge_token": token}),
        (
            "/api/v1/auth/mfa/challenge/enrollment/confirm",
            {"challenge_token": token, "code": "123456"},
        ),
    ]:
        response = env.client.post(path, headers={"Origin": "http://evil.example"}, json=body)
        assert response.status_code == 403 and response.json()["error"]["code"] == "origin_rejected"
        assert env.client.post(path, json=body).status_code == 403


# ---------------------------------------------------------------- challenge login


def test_login_with_a_factor_issues_no_session_until_verified(auth_env):
    env = auth_env
    secret, _, _ = enroll(env)
    before = sessions_for(env)
    body = challenge(env)
    assert body["status"] == "mfa_required" and body["challenge_token"].startswith("c1.")
    assert set(body) == {"status", "challenge_token", "expires_at"}
    assert "set-cookie" not in login_attempt(env).headers
    assert env.client.get(ME).status_code == 401
    assert sessions_for(env) == before
    ok = verify(env, body["challenge_token"], totp.code_for(secret, step_now(env) + 1))
    assert ok.status_code == 200 and ok.json()["user"]["username"] == "admin"
    assert env.client.get(ME).status_code == 200
    assert sessions_for(env) == before + 1
    with transaction(env.engine) as session:
        assert verify_chain(session, env.scope).valid


def test_users_without_a_factor_use_the_unchanged_password_path(auth_env):
    env = auth_env
    arm(env)
    response = login_attempt(env, "viewer")
    assert response.status_code == 200 and "csrf_token" in response.json()
    assert "status" not in response.json()


def test_wrong_password_never_reveals_whether_a_factor_exists(auth_env):
    env = auth_env
    enroll(env)
    env.client.cookies.clear()
    bad = env.client.post(
        "/api/v1/auth/login",
        headers=JSON_ORIGIN,
        # pragma: allowlist nextline secret
        json={"tenant_slug": "lab-a", "username": "admin", "password": "wrong-password-value"},
    )
    assert bad.status_code == 401 and bad.json()["error"]["code"] == "invalid_credentials"


@pytest.mark.parametrize("offset", [-1, 0, 1])
def test_totp_drift_of_one_step_is_accepted(auth_env, offset):
    env = auth_env
    secret, _, _ = enroll(env)
    advance(env, 90)  # enrollment consumed the earlier step; replay protection is monotonic
    token = challenge(env)["challenge_token"]
    code = totp.code_for(secret, step_now(env) + offset)
    assert verify(env, token, code).status_code == 200


@pytest.mark.parametrize("offset", [-2, 2, 40])
def test_totp_outside_the_window_is_refused(auth_env, offset):
    env = auth_env
    secret, _, _ = enroll(env)
    advance(env, 90)
    token = challenge(env)["challenge_token"]
    assert verify(env, token, totp.code_for(secret, step_now(env) + offset)).status_code == 401
    assert env.client.get(ME).status_code == 401


def test_a_used_step_cannot_be_replayed_and_earlier_steps_stay_dead(auth_env):
    env = auth_env
    secret, _, _ = enroll(env)  # enrollment consumed the current step
    step = step_now(env)
    first = challenge(env)["challenge_token"]
    assert verify(env, first, totp.code_for(secret, step)).status_code == 401
    assert verify(env, first, totp.code_for(secret, step - 1)).status_code == 401
    assert verify(env, first, totp.code_for(secret, step + 1)).status_code == 200
    env.client.cookies.clear()
    second = challenge(env)["challenge_token"]
    assert verify(env, second, totp.code_for(secret, step + 1)).status_code == 401
    assert verify(env, second, totp.code_for(secret, step)).status_code == 401


def test_challenge_is_single_use(auth_env):
    env = auth_env
    secret, _, _ = enroll(env)
    token = challenge(env)["challenge_token"]
    code = totp.code_for(secret, step_now(env) + 1)
    assert verify(env, token, code).status_code == 200
    env.client.cookies.clear()
    again = verify(env, token, totp.code_for(secret, step_now(env)))
    assert again.status_code == 401 and again.json()["error"]["code"] == "invalid_challenge"
    assert env.client.get(ME).status_code == 401


def test_challenge_expires(auth_env):
    env = auth_env
    secret, _, _ = enroll(env)
    token = challenge(env)["challenge_token"]
    advance(env, 301)
    late = verify(env, token, totp.code_for(secret, step_now(env)))
    assert late.status_code == 401 and late.json()["error"]["code"] == "invalid_challenge"
    assert env.client.get(ME).status_code == 401


def test_challenge_dies_after_five_wrong_codes(auth_env):
    env = auth_env
    secret, _, _ = enroll(env)
    token = challenge(env)["challenge_token"]
    wrong = "000000" if totp.code_for(secret, step_now(env)) != "000000" else "111111"
    for _ in range(5):
        assert verify(env, token, wrong).status_code == 401
    right = verify(env, token, totp.code_for(secret, step_now(env) + 1))
    assert right.status_code == 401
    with transaction(env.engine) as session:
        record = session.scalar(select(LoginChallenge).where(LoginChallenge.purpose == "mfa"))
        assert record.attempts == 5 and record.consumed_at is not None
        assert sessions_for(env) == 1  # only the enrollment session


def test_brute_force_across_fresh_challenges_hits_the_user_bucket(auth_env):
    env = auth_env
    secret, _, _ = enroll(env)
    advance(env, 61)
    wrong = "000000" if totp.code_for(secret, step_now(env)) != "000000" else "111111"
    statuses = []
    for _ in range(4):
        token = challenge(env)["challenge_token"]
        for _ in range(3):
            statuses.append(verify(env, token, wrong).status_code)
    assert statuses.count(429) >= 1 and statuses.index(429) <= 10
    assert 200 not in statuses
    advance(env, 3600)
    token = challenge(env)["challenge_token"]
    assert verify(env, token, totp.code_for(secret, step_now(env) + 1)).status_code == 200


def test_malformed_and_foreign_tokens_are_refused_without_detail(auth_env):
    env = auth_env
    secret, _, _ = enroll(env)
    token = challenge(env)["challenge_token"]
    code = totp.code_for(secret, step_now(env) + 1)
    swapped = "c1." + env.foreign_scope.tenant_id.hex + token[35:]
    for candidate in (swapped, token[:-1] + ("A" if token[-1] != "A" else "B")):
        response = verify(env, candidate, code)
        assert (
            response.status_code == 401 and response.json()["error"]["code"] == "invalid_challenge"
        )
    assert verify(env, "not-a-token", code).status_code == 422
    assert verify(env, token, code).status_code == 200


def test_a_suspended_tenant_is_refused_even_after_a_correct_code(auth_env):
    env = auth_env
    secret, _, _ = enroll(env)
    token = challenge(env)["challenge_token"]
    with transaction(env.engine) as session:
        suspend_tenant(session, "lab-a", env.clock(), uuid4())
    before = sessions_for(env)
    response = verify(env, token, totp.code_for(secret, step_now(env) + 1))
    assert response.status_code == 403 and response.json()["error"]["code"] == "tenant_suspended"
    assert "set-cookie" not in response.headers and sessions_for(env) == before
    assert env.client.get(ME).status_code in {401, 403}


def test_login_of_a_suspended_tenant_still_reveals_state_only_after_the_password(auth_env):
    env = auth_env
    enroll(env)
    with transaction(env.engine) as session:
        suspend_tenant(session, "lab-a", env.clock(), uuid4())
    env.client.cookies.clear()
    response = login_attempt(env)
    assert response.status_code == 403 and response.json()["error"]["code"] == "tenant_suspended"


# --------------------------------------------------------------- recovery codes


def test_recovery_code_works_once_and_is_case_and_dash_tolerant(auth_env):
    env = auth_env
    _, codes, _ = enroll(env)
    token = challenge(env)["challenge_token"]
    assert verify(env, token, codes[0].lower().replace("-", " ")).status_code == 200
    env.client.cookies.clear()
    again = challenge(env)["challenge_token"]
    assert verify(env, again, codes[0]).status_code == 401
    assert verify(env, again, codes[1]).status_code == 200
    env.client.cookies.clear()
    assert env.client.get("/api/v1/auth/mfa").status_code == 401
    signin_token = challenge(env)["challenge_token"]
    assert verify(env, signin_token, codes[2]).status_code == 200
    assert env.client.get("/api/v1/auth/mfa").json()["recovery_codes_remaining"] == 7


# ----------------------------------------------------------------------- removal


def test_removing_a_factor_requires_the_password_and_a_current_code(auth_env):
    env = auth_env
    secret, _, info = enroll(env)
    headers = mutation_headers(info)
    path = "/api/v1/auth/mfa/remove"
    code = totp.code_for(secret, step_now(env) + 1)
    assert (
        env.client.post(
            path,
            headers=headers,
            json={"password": "wrong-password-value", "code": code},  # pragma: allowlist secret
        ).status_code
        == 403
    )
    bad_code = env.client.post(
        path, headers=headers, json={"password": env.passphrase, "code": "000000"}
    )
    assert bad_code.status_code == 403
    assert env.client.get("/api/v1/auth/mfa").json()["enrolled"] is True
    ok = env.client.post(path, headers=headers, json={"password": env.passphrase, "code": code})
    assert ok.status_code == 200
    assert env.client.get("/api/v1/auth/mfa").json()["enrolled"] is False
    with transaction(env.engine) as session:
        assert session.scalar(select(func.count()).select_from(UserMfaFactor)) == 0
        assert session.scalar(select(func.count()).select_from(MfaRecoveryCode)) == 0
    env.client.cookies.clear()
    assert "csrf_token" in login_attempt(env).json()


# ------------------------------------------------------------------------ policy


def test_policy_needs_an_admin_with_their_own_factor_and_forces_enrollment(auth_env):
    env = auth_env
    arm(env)
    analyst = signin(env, "analyst")
    denied = env.client.put(
        "/api/v1/auth/mfa/policy", headers=mutation_headers(analyst), json={"mfa_required": True}
    )
    assert denied.status_code == 403
    assert env.client.get("/api/v1/auth/mfa/policy").status_code == 403
    env.client.cookies.clear()
    admin = signin(env)
    lockout = env.client.put(
        "/api/v1/auth/mfa/policy", headers=mutation_headers(admin), json={"mfa_required": True}
    )
    assert lockout.status_code == 409
    assert lockout.json()["error"]["code"] == "mfa_enrollment_required"
    env.client.cookies.clear()
    enroll(env)
    set_ok = env.client.put(
        "/api/v1/auth/mfa/policy",
        headers=mutation_headers(env.client.get(ME).json()),
        json={"mfa_required": True},
    )
    assert set_ok.status_code == 200 and set_ok.json() == {"mfa_required": True}
    assert env.client.get("/api/v1/auth/mfa/policy").json() == {"mfa_required": True}
    assert env.client.get("/api/v1/auth/mfa").json()["policy_required"] is True
    other = challenge(env, "viewer")
    assert other["status"] == "mfa_enrollment_required"
    assert env.client.get(ME).status_code == 401


def test_policy_enrollment_through_a_challenge_issues_the_session_once(auth_env):
    env = auth_env
    enroll(env)
    info = env.client.get(ME).json()
    assert (
        env.client.put(
            "/api/v1/auth/mfa/policy", headers=mutation_headers(info), json={"mfa_required": True}
        ).status_code
        == 200
    )
    token = challenge(env, "viewer")["challenge_token"]
    begun = env.client.post(
        "/api/v1/auth/mfa/challenge/enrollment",
        headers=JSON_ORIGIN,
        json={"challenge_token": token},
    )
    assert begun.status_code == 200, begun.text
    secret = secret_bytes(begun.json()["secret"])
    assert env.client.get(ME).status_code == 401
    # A challenge for a user who must enroll cannot pass the second-factor route.
    assert verify(env, token, totp.code_for(secret, step_now(env))).status_code == 401
    wrong = env.client.post(
        "/api/v1/auth/mfa/challenge/enrollment/confirm",
        headers=JSON_ORIGIN,
        json={"challenge_token": token, "code": "000000"},
    )
    assert wrong.status_code == 401
    done = env.client.post(
        "/api/v1/auth/mfa/challenge/enrollment/confirm",
        headers=JSON_ORIGIN,
        json={"challenge_token": token, "code": totp.code_for(secret, step_now(env))},
    )
    assert done.status_code == 200, done.text
    body = done.json()
    assert len(body["recovery_codes"]) == 10 and body["user"]["username"] == "viewer"
    assert done.headers["cache-control"] == "no-store"
    assert env.client.get(ME).status_code == 200
    reuse = env.client.post(
        "/api/v1/auth/mfa/challenge/enrollment",
        headers=JSON_ORIGIN,
        json={"challenge_token": token},
    )
    assert reuse.status_code == 401


def test_enrollment_challenge_is_unavailable_without_a_key(auth_env):
    env = auth_env
    enroll(env)
    info = env.client.get(ME).json()
    env.client.put(
        "/api/v1/auth/mfa/policy", headers=mutation_headers(info), json={"mfa_required": True}
    )
    token = challenge(env, "viewer")["challenge_token"]
    env.app.state.auth.mfa_vault = None
    response = env.client.post(
        "/api/v1/auth/mfa/challenge/enrollment",
        headers=JSON_ORIGIN,
        json={"challenge_token": token},
    )
    assert response.status_code == 503 and response.json()["error"]["code"] == "mfa_unavailable"


# ---------------------------------------------------------- tenant isolation


def test_factors_are_tenant_scoped(auth_env):
    env = auth_env
    enroll(env)
    env.client.cookies.clear()
    foreign = signin(env, "foreign", tenant="lab-b")
    status = env.client.get("/api/v1/auth/mfa").json()
    assert status["enrolled"] is False and status["recovery_codes_remaining"] == 0
    assert foreign["user"]["tenant_id"] == str(env.foreign_scope.tenant_id)
    with transaction(env.engine) as session:
        rows = list(session.scalars(select(UserMfaFactor.tenant_id)))
        assert rows == [env.scope.tenant_id]


# ------------------------------------------------------------ secrets hygiene


def test_secrets_never_reach_logs_repr_openapi_or_health(auth_env, caplog):
    env = auth_env
    caplog.set_level(logging.DEBUG)
    secret, codes, _ = enroll(env)
    token = challenge(env)["challenge_token"]
    code = totp.code_for(secret, step_now(env) + 1)
    assert verify(env, token, code).status_code == 200
    forbidden = [
        VAULT_KEY,
        totp.encode_secret(secret),
        code,
        token,
        token.rsplit(".", 1)[1],
        *codes,
        *(c.replace("-", "") for c in codes),
    ]
    logged = "\n".join(record.getMessage() + str(record.args) for record in caplog.records)
    for value in forbidden:
        assert value not in logged
    for text_value in (
        repr(MfaVault(VAULT_KEY)),
        str(MfaVault(VAULT_KEY)),
        repr(env.app.state.auth.mfa_vault),
        env.client.get("/openapi.json").text,
        env.client.get("/health/ready").text,
        repr(env.settings),
    ):
        assert VAULT_KEY not in text_value
    with transaction(env.engine) as session:
        record = session.scalar(select(LoginChallenge).where(LoginChallenge.purpose == "mfa"))
        assert token not in repr(record) and token.rsplit(".", 1)[1] not in record.token_hash
        audit = "".join(
            str(row)
            for row in session.execute(text("SELECT metadata::text FROM audit_events")).scalars()
        )
        for value in forbidden:
            assert value not in audit


# --------------------------------------------------------------------- migration


def test_migration_roundtrip_and_downgrade_refuses_configuration(auth_env):
    env = auth_env
    with env.engine.begin() as connection:
        command.downgrade(migration_config(connection), "0051_tenant_lifecycle")
        for table in ("user_mfa_factors", "tenant_oidc_providers", "login_challenges"):
            assert connection.scalar(text("SELECT to_regclass(:name)"), {"name": table}) is None
        command.upgrade(migration_config(connection), "head")
        command.check(migration_config(connection))
    with env.engine.begin() as connection:
        assert connection.scalar(text("SELECT version_num FROM alembic_version")) == MIGRATION_HEAD
    enroll(env)
    with pytest.raises(RuntimeError, match="downgrade refused"):
        with env.engine.begin() as connection:
            command.downgrade(migration_config(connection), "0051_tenant_lifecycle")
    with env.engine.begin() as connection:
        assert connection.scalar(text("SELECT version_num FROM alembic_version")) == MIGRATION_HEAD
