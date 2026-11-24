"""Strict ID-token validation for the OIDC lab.

Only HS256 tokens signed with the confidential client secret are accepted (OpenID Connect
Core 3.1.3.7 permits this for confidential clients). Asymmetric issuer keys (RS256 and JWKS
discovery) are not implemented: they need a vetted crypto dependency and arrive with the F7
`cryptography` addition, and customer IdP federation stays gated. `alg: none`, any other
algorithm and `crit` headers are refused.
"""

import base64
import binascii
import hmac
import json
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Any

MAX_TOKEN_BYTES = 8192
LEEWAY_SECONDS = 60


class TokenError(ValueError):
    """The ID token was refused; the code is safe to log and carries no token content."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


@dataclass(frozen=True)
class Claims:
    subject: str
    email: str | None
    email_verified: bool
    name: str | None
    groups: tuple[str, ...]


def _b64(part: str) -> bytes:
    try:
        return base64.urlsafe_b64decode(part + "=" * (-len(part) % 4))
    except (binascii.Error, ValueError):
        raise TokenError("malformed") from None


def _json(part: str) -> dict[str, Any]:
    try:
        value = json.loads(_b64(part))
    except (ValueError, UnicodeDecodeError):
        raise TokenError("malformed") from None
    if not isinstance(value, dict):
        raise TokenError("malformed")
    return value


def sign_hs256(
    claims: Mapping[str, object], key: bytes, *, header: Mapping[str, object] | None = None
) -> str:
    """Used by the in-repo mock issuer and tests."""

    def encode(value: Mapping[str, object]) -> str:
        raw = json.dumps(value, separators=(",", ":"), sort_keys=True).encode()
        return base64.urlsafe_b64encode(raw).decode().rstrip("=")

    signing_input = (
        encode({"alg": "HS256", "typ": "JWT"} if header is None else header) + "." + encode(claims)
    )
    signature = hmac.digest(key, signing_input.encode("ascii"), "sha256")
    return signing_input + "." + base64.urlsafe_b64encode(signature).decode().rstrip("=")


def _number(value: object) -> float:
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise TokenError("claim_type")
    return float(value)


def verify_id_token(
    token: str,
    key: bytes,
    *,
    issuer: str,
    client_id: str,
    nonce: str,
    now: datetime,
    groups_claim: str = "groups",
) -> Claims:
    if len(token) > MAX_TOKEN_BYTES or not token.isascii() or token.count(".") != 2:
        raise TokenError("malformed")
    encoded_header, encoded_payload, encoded_signature = token.split(".")
    header = _json(encoded_header)
    if header.get("alg") != "HS256" or "crit" in header:
        raise TokenError("algorithm")
    expected = hmac.digest(key, f"{encoded_header}.{encoded_payload}".encode("ascii"), "sha256")
    if not hmac.compare_digest(expected, _b64(encoded_signature)):
        raise TokenError("signature")
    payload = _json(encoded_payload)
    if payload.get("iss") != issuer:
        raise TokenError("issuer")
    audience = payload.get("aud")
    audiences = [audience] if isinstance(audience, str) else audience
    if not isinstance(audiences, list) or client_id not in audiences:
        raise TokenError("audience")
    if len(audiences) > 1 and payload.get("azp") != client_id:
        raise TokenError("audience")
    seconds = now.timestamp()
    if _number(payload.get("exp")) <= seconds - LEEWAY_SECONDS:
        raise TokenError("expired")
    if "nbf" in payload and _number(payload["nbf"]) > seconds + LEEWAY_SECONDS:
        raise TokenError("not_yet_valid")
    if "iat" in payload and _number(payload["iat"]) > seconds + LEEWAY_SECONDS:
        raise TokenError("not_yet_valid")
    supplied = payload.get("nonce")
    if not isinstance(supplied, str) or not hmac.compare_digest(
        supplied.encode("utf-8"), nonce.encode("utf-8")
    ):
        raise TokenError("nonce")
    subject = payload.get("sub")
    if not isinstance(subject, str) or not 1 <= len(subject) <= 255:
        raise TokenError("subject")
    email = payload.get("email")
    name = payload.get("name")
    raw_groups = payload.get(groups_claim, [])
    groups = (
        tuple(item for item in raw_groups if isinstance(item, str) and len(item) <= 128)[:50]
        if isinstance(raw_groups, list)
        else ()
    )
    return Claims(
        subject=subject,
        email=email.lower() if isinstance(email, str) and len(email) <= 254 else None,
        email_verified=payload.get("email_verified") is True,
        name=name if isinstance(name, str) and len(name) <= 200 else None,
        groups=groups,
    )
