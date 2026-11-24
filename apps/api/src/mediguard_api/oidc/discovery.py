"""Loopback-only OIDC discovery and token exchange (lab scope; ADR-0052).

Issuers, and every endpoint they advertise, must be exact loopback origins. This keeps the lab
from becoming a server-side request forgery primitive and keeps customer IdPs gated.
"""

from dataclasses import dataclass
from typing import Any
from urllib.parse import urlencode, urlsplit

import httpx
from pydantic import SecretStr

from mediguard_api.secretstore import SecretResolver
from mediguard_api.secretstore.sources import LOOPBACK_HOSTS

MAX_BODY = 64 * 1024
TIMEOUT_SECONDS = 3.0


class DiscoveryError(Exception):
    """An issuer interaction failed; the message is fixed and safe to log."""


@dataclass
class OidcRuntime:
    resolver: SecretResolver
    transport: httpx.BaseTransport | None = None

    def __repr__(self) -> str:
        return "OidcRuntime(<redacted>)"


@dataclass(frozen=True)
class Endpoints:
    authorization: str
    token: str
    jwks: str | None = None


def check_issuer(issuer: str) -> str:
    parts = urlsplit(issuer)
    if (
        parts.scheme not in {"http", "https"}
        or parts.hostname not in LOOPBACK_HOSTS
        or parts.username
        or parts.password
        or parts.query
        or parts.fragment
        or len(issuer) > 512
        or issuer.endswith("/")
    ):
        raise ValueError("Issuer must be a loopback origin URL without a trailing slash")
    try:
        parts.port  # noqa: B018 - validates the port
    except ValueError:
        raise ValueError("Issuer port is invalid") from None
    return issuer


def _same_origin(issuer: str, endpoint: object) -> str:
    if not isinstance(endpoint, str):
        raise DiscoveryError("Issuer metadata is invalid")
    a, b = urlsplit(issuer), urlsplit(endpoint)
    if (a.scheme, a.netloc) != (b.scheme, b.netloc) or b.query or b.fragment:
        raise DiscoveryError("Issuer endpoint is not on the issuer origin")
    return endpoint


def _client(runtime: OidcRuntime) -> httpx.Client:
    return httpx.Client(
        transport=runtime.transport,
        follow_redirects=False,
        timeout=TIMEOUT_SECONDS,
        trust_env=False,
    )


def _json(response: httpx.Response) -> dict[str, Any]:
    if response.status_code != 200 or len(response.content) > MAX_BODY:
        raise DiscoveryError("Issuer request failed")
    try:
        value = response.json()
    except ValueError:
        raise DiscoveryError("Issuer response is invalid") from None
    if not isinstance(value, dict):
        raise DiscoveryError("Issuer response is invalid")
    return value


def discover(runtime: OidcRuntime, issuer: str) -> Endpoints:
    check_issuer(issuer)
    try:
        with _client(runtime) as client:
            metadata = _json(client.get(issuer + "/.well-known/openid-configuration"))
    except httpx.HTTPError:
        raise DiscoveryError("Issuer request failed") from None
    if metadata.get("issuer") != issuer:
        raise DiscoveryError("Issuer metadata names a different issuer")
    return Endpoints(
        authorization=_same_origin(issuer, metadata.get("authorization_endpoint")),
        token=_same_origin(issuer, metadata.get("token_endpoint")),
        jwks=_same_origin(issuer, metadata["jwks_uri"]) if "jwks_uri" in metadata else None,
    )


MAX_KEYS = 10


def fetch_jwks(runtime: OidcRuntime, endpoints: Endpoints) -> list[dict[str, Any]]:
    """The issuer's signing keys (loopback only, bounded); nothing is cached."""
    if endpoints.jwks is None:
        raise DiscoveryError("Issuer publishes no signing keys")
    try:
        with _client(runtime) as client:
            body = _json(client.get(endpoints.jwks))
    except httpx.HTTPError:
        raise DiscoveryError("Issuer request failed") from None
    keys = body.get("keys")
    if not isinstance(keys, list) or not 1 <= len(keys) <= MAX_KEYS:
        raise DiscoveryError("Issuer response is invalid")
    return [item for item in keys if isinstance(item, dict)]


def authorization_url(
    endpoints: Endpoints,
    *,
    client_id: str,
    redirect_uri: str,
    state: str,
    nonce: str,
    challenge: str,
) -> str:
    query = urlencode(
        {
            "response_type": "code",
            "client_id": client_id,
            "redirect_uri": redirect_uri,
            "scope": "openid email profile",
            "state": state,
            "nonce": nonce,
            "code_challenge": challenge,
            "code_challenge_method": "S256",
        }
    )
    return f"{endpoints.authorization}?{query}"


def exchange_code(
    runtime: OidcRuntime,
    endpoints: Endpoints,
    *,
    client_id: str,
    client_secret: SecretStr,
    code: str,
    redirect_uri: str,
    verifier: str,
) -> str:
    try:
        with _client(runtime) as client:
            body = _json(
                client.post(
                    endpoints.token,
                    data={
                        "grant_type": "authorization_code",
                        "code": code,
                        "redirect_uri": redirect_uri,
                        "client_id": client_id,
                        "client_secret": client_secret.get_secret_value(),
                        "code_verifier": verifier,
                    },
                )
            )
    except httpx.HTTPError:
        raise DiscoveryError("Issuer request failed") from None
    token = body.get("id_token")
    if not isinstance(token, str):
        raise DiscoveryError("Issuer response is invalid")
    return token
