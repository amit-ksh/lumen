"""OIDC lab (F6; ADR-0052): provider administration and the authorization-code flow."""

import logging
from uuid import uuid4

import pytest
from mediguard_api.auth.models import BrowserSession, User
from mediguard_api.db import transaction
from mediguard_api.mfa.models import LoginChallenge
from mediguard_api.oidc.discovery import OidcRuntime
from mediguard_api.oidc.models import TenantOidcProvider, UserExternalIdentity
from mediguard_api.secretstore import SecretResolver
from mediguard_api.tenancy.service import suspend_tenant
from sqlalchemy import func, select, text, update

from tests.integration.auth_support import ORIGIN, mutation_headers, signin
from tests.integration.oidc_support import (
    ISSUER,
    SECRET,
    SECRET_ENV,
    MockIssuer,
    arm_oidc,
    begin,
    create_provider,
    error_of,
    expired_by,
    link,
    provider_body,
    sign_in_with,
)

pytestmark = pytest.mark.postgres
ME = "/api/v1/auth/me"
PROVIDERS = "/api/v1/oidc-providers"


def count(env, model, **filters) -> int:
    with transaction(env.engine) as session:
        query = select(func.count()).select_from(model)
        for key, value in filters.items():
            query = query.where(getattr(model, key) == value)
        return session.scalar(query)


def no_session(env) -> None:
    assert env.client.get(ME).status_code == 401


# -------------------------------------------------------------- administration


def test_provider_crud_is_admin_only_and_never_returns_a_secret(auth_env):
    env = auth_env
    for role in ("analyst", "viewer"):
        info = signin(env, role)
        assert env.client.get(PROVIDERS).status_code == 403
        denied = env.client.post(PROVIDERS, headers=mutation_headers(info), json=provider_body())
        assert denied.status_code == 403
        env.client.cookies.clear()
    info = signin(env)
    created = env.client.post(PROVIDERS, headers=mutation_headers(info), json=provider_body())
    assert created.status_code == 201
    body = created.json()
    assert body["client_secret_ref"] == f"env:{SECRET_ENV}" and SECRET not in created.text
    assert body["version"] == 1 and body["enabled"] is True
    assert env.client.get(PROVIDERS).json()["items"][0]["id"] == body["id"]
    detail = env.client.get(f"{PROVIDERS}/{body['id']}")
    assert detail.status_code == 200 and detail.json() == body
    patched = env.client.patch(
        f"{PROVIDERS}/{body['id']}",
        headers=mutation_headers(info),
        json={"version": 1, "name": "Renamed IdP", "enabled": False},
    )
    assert patched.status_code == 200 and patched.json()["version"] == 2
    stale = env.client.patch(
        f"{PROVIDERS}/{body['id']}",
        headers=mutation_headers(info),
        json={"version": 1, "name": "x"},
    )
    assert stale.status_code == 409 and stale.json()["error"]["code"] == "version_conflict"
    empty = env.client.patch(
        f"{PROVIDERS}/{body['id']}", headers=mutation_headers(info), json={"version": 2}
    )
    assert empty.status_code == 422
    deleted = env.client.delete(f"{PROVIDERS}/{body['id']}", headers=mutation_headers(info))
    assert deleted.status_code == 200
    assert env.client.get(f"{PROVIDERS}/{body['id']}").status_code == 404
    audit = env.client.get("/api/v1/audit-events", params={"limit": 50}).json()["items"]
    actions = {item["action"] for item in audit}
    assert {"oidc_provider.created", "oidc_provider.updated", "oidc_provider.deleted"} <= actions


@pytest.mark.parametrize(
    "overrides",
    [
        {"issuer": "https://idp.example.com"},
        {"issuer": "http://10.0.0.5/idp"},
        {"issuer": "http://127.0.0.1:9100/idp/"},
        {"issuer": "http://user:pw@127.0.0.1/idp"},  # pragma: allowlist secret
        {"issuer": "http://127.0.0.1/idp?x=1"},
        {"role_mapping": {"ops": "admin"}},
        {"role_mapping": {"ops": "owner"}},
        {"client_secret_ref": "plain-secret-value"},  # pragma: allowlist secret
        {"client_secret_ref": "file:relative/path"},  # pragma: allowlist secret
        {"allowed_domains": []},
        {"allowed_domains": ["Not A Domain"]},
        {"allowed_domains": ["lab.example", "lab.example"]},
        {"name": ""},
        {"client_id": "has space"},
    ],
)
def test_provider_validation_refuses_unsafe_configuration(auth_env, overrides):
    env = auth_env
    info = signin(env)
    response = env.client.post(
        PROVIDERS, headers=mutation_headers(info), json=provider_body(**overrides)
    )
    assert response.status_code == 422, response.text
    assert count(env, TenantOidcProvider) == 0


def test_issuer_and_name_are_unique_within_a_tenant_but_not_across_tenants(auth_env):
    env = auth_env
    create_provider(env)
    info = signin(env)
    again = env.client.post(PROVIDERS, headers=mutation_headers(info), json=provider_body())
    assert again.status_code == 409
    env.client.cookies.clear()
    create_provider(env, name="foreign", tenant="lab-b")
    assert count(env, TenantOidcProvider) == 2


def test_identity_links_are_tenant_scoped_unique_and_block_provider_deletion(auth_env):
    env = auth_env
    provider = create_provider(env)
    created = link(env, provider["id"], "analyst", "subject-1")
    info = signin(env)
    duplicate = env.client.post(
        f"{PROVIDERS}/{provider['id']}/identities",
        headers=mutation_headers(info),
        json={"user_id": str(env.ids["viewer"]), "subject": "subject-1"},
    )
    assert duplicate.status_code == 409
    second_for_user = env.client.post(
        f"{PROVIDERS}/{provider['id']}/identities",
        headers=mutation_headers(info),
        json={"user_id": str(env.ids["analyst"]), "subject": "subject-2"},
    )
    assert second_for_user.status_code == 409
    foreign_user = env.client.post(
        f"{PROVIDERS}/{provider['id']}/identities",
        headers=mutation_headers(info),
        json={"user_id": str(env.ids["foreign"]), "subject": "subject-3"},
    )
    assert foreign_user.status_code == 404
    listed = env.client.get(f"{PROVIDERS}/{provider['id']}/identities").json()["items"]
    assert [item["id"] for item in listed] == [created["id"]]
    in_use = env.client.delete(f"{PROVIDERS}/{provider['id']}", headers=mutation_headers(info))
    assert in_use.status_code == 409 and in_use.json()["error"]["code"] == "provider_in_use"
    unlink = env.client.delete(
        f"{PROVIDERS}/{provider['id']}/identities/{created['id']}", headers=mutation_headers(info)
    )
    assert unlink.status_code == 200
    assert (
        env.client.delete(
            f"{PROVIDERS}/{provider['id']}", headers=mutation_headers(info)
        ).status_code
        == 200
    )


def test_foreign_tenant_cannot_see_or_change_providers(auth_env):
    env = auth_env
    provider = create_provider(env)
    signin(env, "foreign", tenant="lab-b")
    assert env.client.get(f"{PROVIDERS}/{provider['id']}").status_code == 404
    assert env.client.get(PROVIDERS).json()["items"] == []
    info = env.client.get(ME).json()
    assert (
        env.client.patch(
            f"{PROVIDERS}/{provider['id']}",
            headers=mutation_headers(info),
            json={"version": 1, "name": "taken"},
        ).status_code
        == 404
    )
    assert (
        env.client.delete(
            f"{PROVIDERS}/{provider['id']}", headers=mutation_headers(info)
        ).status_code
        == 404
    )


def test_public_provider_list_shows_only_enabled_providers_of_active_tenants(auth_env):
    env = auth_env
    arm_oidc(env)
    create_provider(env)
    listing = env.client.get("/api/v1/auth/oidc/providers", params={"tenant_slug": "lab-a"})
    assert [item["name"] for item in listing.json()["items"]] == ["Lab IdP"]
    assert set(listing.json()["items"][0]) == {"id", "name"}
    assert env.client.get(
        "/api/v1/auth/oidc/providers", params={"tenant_slug": "lab-b"}
    ).json() == {"items": []}
    assert env.client.get("/api/v1/auth/oidc/providers", params={"tenant_slug": "nope"}).json() == {
        "items": []
    }
    with transaction(env.engine) as session:
        session.execute(update(TenantOidcProvider).values(enabled=False))
    assert env.client.get(
        "/api/v1/auth/oidc/providers", params={"tenant_slug": "lab-a"}
    ).json() == {"items": []}
    with transaction(env.engine) as session:
        session.execute(update(TenantOidcProvider).values(enabled=True))
        suspend_tenant(session, "lab-a", env.clock(), uuid4())
    assert env.client.get(
        "/api/v1/auth/oidc/providers", params={"tenant_slug": "lab-a"}
    ).json() == {"items": []}


# ------------------------------------------------------------------ happy paths


def test_linked_user_signs_in_with_pkce_and_keeps_the_local_role(auth_env):
    env = auth_env
    issuer = arm_oidc(env)
    provider = create_provider(env)
    link(env, provider["id"], "analyst", "subject-analyst")
    env.client.cookies.clear()
    started = begin(env, provider["id"])
    assert started.status_code == 200
    url = started.json()["authorization_url"]
    assert url.startswith(ISSUER + "/authorize?") and "code_challenge_method=S256" in url
    assert "mediguard_oidc" in started.headers["set-cookie"]
    assert "HttpOnly" in started.headers["set-cookie"]
    code, state = issuer.authorize(url, "subject-analyst", groups=["lab-viewers"])
    done = env.client.get(
        "/api/v1/auth/oidc/callback", params={"code": code, "state": state}, follow_redirects=False
    )
    assert done.status_code == 303 and done.headers["location"] == ORIGIN + "/"
    me = env.client.get(ME)
    assert me.status_code == 200
    assert me.json()["user"]["username"] == "analyst" and me.json()["user"]["role"] == "analyst"
    assert issuer.token_calls == 1
    with transaction(env.engine) as session:
        identity = session.scalar(select(UserExternalIdentity))
        assert identity.last_login_at is not None
        challenge = session.scalar(select(LoginChallenge).where(LoginChallenge.purpose == "oidc"))
        assert challenge.consumed_at is not None


def test_just_in_time_user_gets_only_the_mapped_non_admin_role(auth_env):
    env = auth_env
    issuer = arm_oidc(env)
    provider = create_provider(env)
    done = sign_in_with(
        env,
        issuer,
        provider["id"],
        "new-subject",
        email="Fictional.Person@lab.example",
        groups=["lab-viewers", "lab-analysts", "unrelated"],
    )
    assert error_of(done) is None
    me = env.client.get(ME).json()
    assert me["user"]["role"] == "analyst"
    assert me["user"]["username"] == "fictional.person@lab.example"
    assert env.client.get("/api/v1/users").status_code == 403
    env.client.cookies.clear()
    again = sign_in_with(
        env, issuer, provider["id"], "new-subject", email="other.address@lab.example"
    )
    assert error_of(again) is None
    assert env.client.get(ME).json()["user"]["username"] == "fictional.person@lab.example"
    with transaction(env.engine) as session:
        assert session.scalar(select(func.count()).select_from(UserExternalIdentity)) == 1
        local = session.scalar(select(User).where(User.username == "fictional.person@lab.example"))
        assert local.password_hash.startswith("$argon2id$")


def test_a_stored_admin_mapping_is_never_honoured(auth_env):
    env = auth_env
    issuer = arm_oidc(env)
    provider = create_provider(env)
    with transaction(env.engine) as session:
        session.execute(update(TenantOidcProvider).values(role_mapping={"ops": "admin"}))
    done = sign_in_with(
        env, issuer, provider["id"], "boss", email="boss@lab.example", groups=["ops"]
    )
    assert error_of(done) == "role_unmapped"
    no_session(env)
    assert count(env, User, username="boss@lab.example") == 0


# --------------------------------------------------------------------- refusals


def refused(env, issuer, provider_id, code, sub="subject-x", **identity):
    before = count(env, BrowserSession)
    response = sign_in_with(env, issuer, provider_id, sub, **identity)
    assert error_of(response) == code, response.headers["location"]
    assert "mediguard_session" not in response.headers.get("set-cookie", "")
    no_session(env)
    assert count(env, BrowserSession) == before
    env.client.cookies.clear()


@pytest.mark.parametrize(
    "claims",
    [
        {"iss": "http://127.0.0.1:9100/other-idp"},
        {"aud": "another-client"},
        {"aud": ["mediguard-lab-client", "another-client"]},
        {"nonce": "attacker-chosen-nonce"},
        {"exp": 1_700_000_000},
        {"nbf": 4_000_000_000},
        {"sub": ""},
        {"sub": 12345},
    ],
)
def test_token_claim_violations_are_refused(auth_env, claims):
    env = auth_env
    issuer = arm_oidc(env)
    provider = create_provider(env)
    link(env, provider["id"], "analyst", "subject-x")
    env.client.cookies.clear()
    refused(env, issuer, provider["id"], "invalid", claims=claims)


@pytest.mark.parametrize(
    "header",
    [
        {"alg": "none", "typ": "JWT"},
        {"alg": "RS256", "typ": "JWT"},
        {"alg": "HS256", "crit": ["x"]},
    ],
)
def test_unsupported_algorithms_are_refused(auth_env, header):
    env = auth_env
    issuer = arm_oidc(env)
    issuer.forged_header = header
    provider = create_provider(env)
    link(env, provider["id"], "analyst", "subject-x")
    env.client.cookies.clear()
    refused(env, issuer, provider["id"], "invalid")


def test_a_token_signed_with_another_secret_is_refused(auth_env):
    env = auth_env
    issuer = arm_oidc(env)
    provider = create_provider(env)
    link(env, provider["id"], "analyst", "subject-x")
    env.client.cookies.clear()
    issuer.signing_secret = (
        "another-secret-held-by-an-impostor-0123456789"  # pragma: allowlist secret
    )
    started = begin(env, provider["id"])
    code, state = issuer.authorize(started.json()["authorization_url"], "subject-x")
    response = env.client.get(
        "/api/v1/auth/oidc/callback", params={"code": code, "state": state}, follow_redirects=False
    )
    assert error_of(response) == "invalid"
    no_session(env)


def test_state_is_single_use_bound_to_the_browser_and_expiring(auth_env):
    env = auth_env
    issuer = arm_oidc(env)
    provider = create_provider(env)
    link(env, provider["id"], "analyst", "subject-x")
    env.client.cookies.clear()

    started = begin(env, provider["id"])
    code, state = issuer.authorize(started.json()["authorization_url"], "subject-x")
    path = "/api/v1/auth/oidc/callback"
    # Login CSRF: another browser (no binding cookie) cannot complete the victim's flow.
    attacker = env.client.__class__(env.app)
    forged = attacker.get(path, params={"code": code, "state": state}, follow_redirects=False)
    assert error_of(forged) == "invalid" and issuer.token_calls == 0
    # The consumed state cannot be retried, even by the right browser.
    retry = env.client.get(path, params={"code": code, "state": state}, follow_redirects=False)
    assert error_of(retry) == "invalid" and issuer.token_calls == 0

    # A tampered state, a state of another tenant and a malformed state.
    started = begin(env, provider["id"])
    code, state = issuer.authorize(started.json()["authorization_url"], "subject-x")
    swapped = "c1." + env.foreign_scope.tenant_id.hex + state[35:]
    for bad in (state[:-1] + ("A" if state[-1] != "A" else "B"), swapped, "garbage", ""):
        response = env.client.get(path, params={"code": code, "state": bad}, follow_redirects=False)
        assert error_of(response) == "invalid"
    # Expiry.
    expired_by(env, 601)
    response = env.client.get(path, params={"code": code, "state": state}, follow_redirects=False)
    assert error_of(response) == "invalid" and issuer.token_calls == 0
    no_session(env)


def test_an_issuer_error_or_missing_code_redirects_without_a_session(auth_env):
    env = auth_env
    arm_oidc(env)
    path = "/api/v1/auth/oidc/callback"
    for params in ({"error": "access_denied"}, {"state": "x"}, {"code": "x"}, {}):
        response = env.client.get(path, params=params, follow_redirects=False)
        assert error_of(response) == "invalid"
    no_session(env)


def test_a_rejected_token_exchange_fails_closed(auth_env):
    env = auth_env
    issuer = arm_oidc(env)
    provider = create_provider(env)
    link(env, provider["id"], "analyst", "subject-x")
    env.client.cookies.clear()
    issuer.secret = "rotated-secret-at-the-issuer-0123456789ab"  # pragma: allowlist secret
    refused(env, issuer, provider["id"], "unavailable")


def test_unmapped_role_domain_and_unverified_email_create_no_user(auth_env):
    env = auth_env
    issuer = arm_oidc(env)
    provider = create_provider(env)
    refused(env, issuer, provider["id"], "role_unmapped", email="a@lab.example", groups=["x"])
    refused(env, issuer, provider["id"], "role_unmapped", email="a@lab.example")
    refused(env, issuer, provider["id"], "invalid", email="a@evil.example", groups=["lab-viewers"])
    refused(env, issuer, provider["id"], "invalid", groups=["lab-viewers"])
    refused(
        env,
        issuer,
        provider["id"],
        "invalid",
        email="a@lab.example",
        groups=["lab-viewers"],
        claims={"email_verified": False},
    )
    with transaction(env.engine) as session:
        session.execute(
            update(User).where(User.username == "viewer").values(username="taken@lab.example")
        )
    refused(
        env, issuer, provider["id"], "invalid", email="taken@lab.example", groups=["lab-viewers"]
    )
    assert count(env, UserExternalIdentity) == 0
    with transaction(env.engine) as session:
        assert session.scalar(select(func.count()).select_from(User)) == 4  # fixtures only


def test_an_inactive_linked_user_is_refused(auth_env):
    env = auth_env
    issuer = arm_oidc(env)
    provider = create_provider(env)
    link(env, provider["id"], "viewer", "subject-x")
    with transaction(env.engine) as session:
        session.execute(update(User).where(User.username == "viewer").values(active=False))
    refused(env, issuer, provider["id"], "invalid")


def test_the_same_subject_in_another_tenant_never_reaches_this_tenant(auth_env):
    env = auth_env
    issuer = arm_oidc(env)
    a_provider = create_provider(env)
    b_provider = create_provider(env, name="foreign", tenant="lab-b")
    link_b = signin(env, "foreign", tenant="lab-b")
    linked = env.client.post(
        f"{PROVIDERS}/{b_provider['id']}/identities",
        headers=mutation_headers(link_b),
        json={"user_id": str(env.ids["foreign"]), "subject": "shared-subject"},
    )
    assert linked.status_code == 201
    env.client.cookies.clear()
    before = count(env, BrowserSession, user_id=env.ids["foreign"])
    # Tenant A has no link for that subject: no session, and B's user is untouched.
    refused(
        env, issuer, a_provider["id"], "role_unmapped", sub="shared-subject", email="x@lab.example"
    )
    # The provider id of tenant B cannot be started under tenant A's slug.
    assert begin(env, b_provider["id"]).status_code == 404
    assert begin(env, a_provider["id"], tenant="lab-b").status_code == 404
    assert count(env, BrowserSession, user_id=env.ids["foreign"]) == before


def test_start_requires_the_web_origin_and_hides_unknown_providers(auth_env):
    env = auth_env
    arm_oidc(env)
    provider = create_provider(env)
    assert begin(env, provider["id"], headers={}).status_code == 403
    assert begin(env, provider["id"], headers={"Origin": "http://evil.example"}).status_code == 403
    assert begin(env, str(uuid4())).status_code == 404
    assert begin(env, provider["id"], tenant="nope").status_code == 404
    with transaction(env.engine) as session:
        session.execute(update(TenantOidcProvider).values(enabled=False))
    assert begin(env, provider["id"]).status_code == 404


def test_a_suspended_tenant_is_refused_at_start_and_at_the_callback(auth_env):
    env = auth_env
    issuer = arm_oidc(env)
    provider = create_provider(env)
    link(env, provider["id"], "analyst", "subject-x")
    env.client.cookies.clear()
    started = begin(env, provider["id"])
    code, state = issuer.authorize(started.json()["authorization_url"], "subject-x")
    with transaction(env.engine) as session:
        suspend_tenant(session, "lab-a", env.clock(), uuid4())
    response = env.client.get(
        "/api/v1/auth/oidc/callback", params={"code": code, "state": state}, follow_redirects=False
    )
    assert error_of(response) == "suspended" and issuer.token_calls == 0
    assert count(env, BrowserSession, user_id=env.ids["analyst"]) == 0
    assert begin(env, provider["id"]).status_code == 404


def test_discovery_must_match_the_issuer_and_stay_on_its_origin(auth_env):
    env = auth_env
    provider = create_provider(env)
    mismatched = MockIssuer(metadata_issuer="http://127.0.0.1:9100/impostor")
    arm_oidc(env, mismatched)
    assert begin(env, provider["id"]).status_code == 503
    elsewhere = MockIssuer(endpoint_host="http://127.0.0.1:9999/lab-idp")
    arm_oidc(env, elsewhere)
    assert begin(env, provider["id"]).status_code == 503
    external = MockIssuer(endpoint_host="https://idp.example.com/lab-idp")
    arm_oidc(env, external)
    assert begin(env, provider["id"]).status_code == 503


# ------------------------------------------------------------ secrets hygiene


def test_the_client_secret_never_reaches_logs_repr_openapi_or_health(auth_env, caplog):
    env = auth_env
    caplog.set_level(logging.DEBUG)
    issuer = arm_oidc(env)
    provider = create_provider(env)
    link(env, provider["id"], "analyst", "subject-x")
    env.client.cookies.clear()
    done = sign_in_with(env, issuer, provider["id"], "subject-x")
    assert error_of(done) is None
    started = begin(env, provider["id"])
    state = started.json()["authorization_url"].split("state=")[1].split("&")[0]
    logged = "\n".join(record.getMessage() + str(record.args) for record in caplog.records)
    for value in (SECRET, state):
        assert value not in logged
    for text_value in (
        repr(env.app.state.oidc),
        repr(OidcRuntime(SecretResolver(environ={SECRET_ENV: SECRET}))),
        env.client.get("/openapi.json").text,
        env.client.get("/health/ready").text,
        repr(env.settings),
    ):
        assert SECRET not in text_value
    with transaction(env.engine) as session:
        stored = "".join(
            session.execute(
                text(
                    "SELECT concat(client_secret_ref, client_id, issuer) FROM tenant_oidc_providers"
                )
            ).scalars()
        )
        assert SECRET not in stored
        audit = "".join(session.execute(text("SELECT metadata::text FROM audit_events")).scalars())
        assert SECRET not in audit and state not in audit


def rs256_issuer(env, **fields):
    from cryptography.hazmat.primitives.asymmetric import rsa

    return arm_oidc(env, MockIssuer(rsa_key=rsa.generate_private_key(65537, 2048), **fields))


def test_rs256_id_token_verified_against_the_issuer_jwks(auth_env):
    env = auth_env
    issuer = rs256_issuer(env)
    provider = create_provider(env)
    link(env, provider["id"], "analyst", "subject-rs")
    env.client.cookies.clear()
    done = sign_in_with(env, issuer, provider["id"], "subject-rs")
    assert done.status_code == 303 and done.headers["location"] == ORIGIN + "/"
    assert env.client.get(ME).json()["user"]["username"] == "analyst"


def test_rs256_token_refused_for_wrong_key_unknown_kid_or_missing_jwks(auth_env):
    from cryptography.hazmat.primitives.asymmetric import rsa

    env = auth_env
    provider = create_provider(env)
    link(env, provider["id"], "analyst", "subject-rs")
    other = MockIssuer(rsa_key=rsa.generate_private_key(65537, 2048))
    cases = [
        ({"jwks_override": {"keys": [other.jwk()]}}, "invalid"),
        ({"jwks_override": {"keys": [{**other.jwk(), "kid": "someone-else"}]}}, "invalid"),
        ({"jwks_override": {"keys": []}}, "unavailable"),
    ]
    for fields, expected in cases:
        issuer = rs256_issuer(env, **fields)
        env.client.cookies.clear()
        refused(env, issuer, provider["id"], expected, sub="subject-rs")


def test_a_small_rsa_issuer_key_is_refused(auth_env):
    from cryptography.hazmat.primitives.asymmetric import rsa

    env = auth_env
    issuer = arm_oidc(env, MockIssuer(rsa_key=rsa.generate_private_key(65537, 1024)))
    provider = create_provider(env)
    link(env, provider["id"], "analyst", "subject-rs")
    env.client.cookies.clear()
    refused(env, issuer, provider["id"], "invalid", sub="subject-rs")
