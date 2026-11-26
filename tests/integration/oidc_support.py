"""In-repo mock OIDC issuer for the F6 lab (ADR-0052). Synthetic identities only.

The issuer is an `httpx.MockTransport`: no socket is opened and nothing leaves the process.
It enforces PKCE (the S256 challenge from the authorization request must match the verifier
presented at the token endpoint) and the client secret, then signs an HS256 ID token.
"""

import base64
import hashlib
import json
import secrets
from dataclasses import dataclass, field
from datetime import timedelta
from urllib.parse import parse_qs, urlsplit

import httpx
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding
from mediguard_api.oidc.discovery import OidcRuntime
from mediguard_api.oidc.jwt import sign_hs256
from mediguard_api.secretstore import SecretResolver

from tests.integration.auth_support import ORIGIN, mutation_headers, signin

ISSUER = "http://127.0.0.1:9100/lab-idp"
CLIENT_ID = "mediguard-lab-client"
SECRET_ENV = "MEDIGUARD_LAB_OIDC_SECRET"  # pragma: allowlist secret
SECRET = "synthetic-oidc-client-secret-0123456789abcdef"  # pragma: allowlist secret


@dataclass
class MockIssuer:
    issuer: str = ISSUER
    client_id: str = CLIENT_ID
    secret: str = SECRET
    metadata_issuer: str | None = None
    endpoint_host: str | None = None
    pending: dict[str, dict] = field(default_factory=dict)
    token_calls: int = 0
    forged_header: dict | None = None
    signing_secret: str | None = None
    clock: object | None = None
    # RS256 mode (F7): a private key signs ID tokens and the public half is served as a JWKS.
    rsa_key: object | None = None
    kid: str = "lab-key-1"
    jwks_override: dict | None = None

    def transport(self) -> httpx.MockTransport:
        return httpx.MockTransport(self._handle)

    def _handle(self, request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        origin = self.endpoint_host or self.issuer
        if request.method == "GET" and url == self.issuer + "/.well-known/openid-configuration":
            return httpx.Response(
                200,
                json={
                    "issuer": self.metadata_issuer or self.issuer,
                    "authorization_endpoint": origin + "/authorize",
                    "token_endpoint": origin + "/token",
                    **({"jwks_uri": origin + "/jwks"} if self.rsa_key is not None else {}),
                },
            )
        if request.method == "GET" and url == self.issuer + "/jwks" and self.rsa_key:
            return httpx.Response(200, json=self.jwks_override or {"keys": [self.jwk()]})
        if request.method == "POST" and url == self.issuer + "/token":
            self.token_calls += 1
            form = {k: v[0] for k, v in parse_qs(request.content.decode()).items()}
            entry = self.pending.pop(form.get("code", ""), None)
            if entry is None or form.get("client_secret") != self.secret:
                return httpx.Response(400, json={"error": "invalid_grant"})
            digest = hashlib.sha256(form.get("code_verifier", "").encode()).digest()
            challenge = base64.urlsafe_b64encode(digest).decode().rstrip("=")
            if (
                challenge != entry["code_challenge"]
                or form.get("redirect_uri") != entry["redirect_uri"]
            ):
                return httpx.Response(400, json={"error": "invalid_grant"})
            return httpx.Response(
                200,
                json={"id_token": self.id_token(entry), "token_type": "Bearer"},
            )
        return httpx.Response(404)

    def id_token(self, entry: dict) -> str:
        now = self.clock().timestamp() if callable(self.clock) else 1_800_000_000
        claims = {
            "iss": self.issuer,
            "aud": self.client_id,
            "sub": entry["sub"],
            "nonce": entry["nonce"],
            "iat": now - 5,
            "exp": now + 300,
            "email": entry.get("email"),
            "email_verified": True,
            "name": "Fictional Lab Person",
            "groups": entry.get("groups", []),
            **entry.get("claims", {}),
        }
        claims = {key: value for key, value in claims.items() if value is not None}
        if self.rsa_key is not None:
            return self.sign_rs256(claims)
        return sign_hs256(
            claims, (self.signing_secret or self.secret).encode(), header=self.forged_header
        )

    def jwk(self) -> dict:
        numbers = self.rsa_key.public_key().public_numbers()

        def encode(value: int) -> str:
            raw = value.to_bytes((value.bit_length() + 7) // 8, "big")
            return base64.urlsafe_b64encode(raw).decode().rstrip("=")

        return {
            "kty": "RSA",
            "use": "sig",
            "alg": "RS256",
            "kid": self.kid,
            "n": encode(numbers.n),
            "e": encode(numbers.e),
        }

    def sign_rs256(self, claims: dict) -> str:
        def encode(value: dict) -> str:
            raw = json.dumps(value, separators=(",", ":"), sort_keys=True).encode()
            return base64.urlsafe_b64encode(raw).decode().rstrip("=")

        signing_input = (
            encode({"alg": "RS256", "typ": "JWT", "kid": self.kid}) + "." + encode(claims)
        )
        signature = self.rsa_key.sign(signing_input.encode(), padding.PKCS1v15(), hashes.SHA256())
        return signing_input + "." + base64.urlsafe_b64encode(signature).decode().rstrip("=")

    def authorize(self, authorization_url: str, sub: str, **identity: object) -> tuple[str, str]:
        """Plays the user's browser at the issuer. Returns (code, state)."""
        query = {k: v[0] for k, v in parse_qs(urlsplit(authorization_url).query).items()}
        assert query["response_type"] == "code" and query["code_challenge_method"] == "S256"
        assert query["client_id"] == self.client_id and "openid" in query["scope"].split()
        code = secrets.token_urlsafe(16)
        self.pending[code] = {
            "code_challenge": query["code_challenge"],
            "redirect_uri": query["redirect_uri"],
            "nonce": query["nonce"],
            "sub": sub,
            **identity,
        }
        return code, query["state"]


def arm_oidc(env, issuer: MockIssuer | None = None) -> MockIssuer:
    issuer = issuer or MockIssuer()
    issuer.clock = env.clock
    env.app.state.oidc = OidcRuntime(
        SecretResolver(environ={SECRET_ENV: issuer.secret}), transport=issuer.transport()
    )
    return issuer


def provider_body(**overrides) -> dict:
    return {
        "name": "Lab IdP",
        "issuer": ISSUER,
        "client_id": CLIENT_ID,
        "client_secret_ref": f"env:{SECRET_ENV}",
        "allowed_domains": ["lab.example"],
        "role_mapping": {"lab-analysts": "analyst", "lab-viewers": "viewer"},
        **overrides,
    }


def create_provider(env, *, name="admin", tenant="lab-a", **overrides) -> dict:
    info = signin(env, name, tenant=tenant)
    response = env.client.post(
        "/api/v1/oidc-providers", headers=mutation_headers(info), json=provider_body(**overrides)
    )
    assert response.status_code == 201, response.text
    env.client.cookies.clear()
    return response.json()


def link(env, provider_id: str, user: str, subject: str) -> dict:
    info = signin(env, "admin")
    response = env.client.post(
        f"/api/v1/oidc-providers/{provider_id}/identities",
        headers=mutation_headers(info),
        json={"user_id": str(env.ids[user]), "subject": subject},
    )
    assert response.status_code == 201, response.text
    env.client.cookies.clear()
    return response.json()


def begin(env, provider_id: str, *, tenant="lab-a", headers=None):
    return env.client.post(
        "/api/v1/auth/oidc/start",
        headers={"Origin": ORIGIN} if headers is None else headers,
        json={"tenant_slug": tenant, "provider_id": provider_id},
    )


def sign_in_with(env, issuer: MockIssuer, provider_id: str, sub: str, **identity):
    """Start, authorize at the mock issuer, and return the callback response (not followed)."""
    started = begin(env, provider_id)
    assert started.status_code == 200, started.text
    code, state = issuer.authorize(started.json()["authorization_url"], sub, **identity)
    return env.client.get(
        "/api/v1/auth/oidc/callback", params={"code": code, "state": state}, follow_redirects=False
    )


def error_of(response) -> str | None:
    assert response.status_code == 303, response.text
    query = parse_qs(urlsplit(response.headers["location"]).query)
    return query.get("oidc_error", [None])[0]


def expired_by(env, seconds: int) -> None:
    env.clock.now = env.clock.now + timedelta(seconds=seconds)


def dump(value: object) -> str:
    return json.dumps(value, default=str)
