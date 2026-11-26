"""RFC 6238 TOTP (HMAC-SHA1, 6 digits, 30 s) with a bounded drift window and replay guard."""

import base64
import hmac
import re
import secrets
import struct
from urllib.parse import quote

PERIOD = 30
DIGITS = 6
DRIFT_STEPS = 1
SECRET_BYTES = 20
CODE_PATTERN = re.compile(r"[0-9]{6}")
RECOVERY_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # pragma: allowlist secret
RECOVERY_COUNT = 10


def new_secret() -> bytes:
    return secrets.token_bytes(SECRET_BYTES)


def encode_secret(secret: bytes) -> str:
    return base64.b32encode(secret).decode("ascii").rstrip("=")


def step_at(epoch_seconds: float) -> int:
    return int(epoch_seconds // PERIOD)


def code_for(secret: bytes, step: int) -> str:
    digest = hmac.digest(secret, struct.pack(">Q", step), "sha1")
    offset = digest[-1] & 0x0F
    value = struct.unpack(">I", digest[offset : offset + 4])[0] & 0x7FFFFFFF
    return f"{value % 10**DIGITS:0{DIGITS}d}"


def verify(secret: bytes, code: str, now_step: int, last_used_step: int | None) -> int | None:
    """Returns the matched step, or None. Only steps after last_used_step are accepted, so a
    code (or any earlier code) cannot be replayed. Every candidate step is always compared."""
    if not CODE_PATTERN.fullmatch(code):
        return None
    matched: int | None = None
    for step in range(now_step - DRIFT_STEPS, now_step + DRIFT_STEPS + 1):
        equal = hmac.compare_digest(code_for(secret, step), code)
        if equal and (last_used_step is None or step > last_used_step) and matched is None:
            matched = step
    return matched


def provisioning_uri(secret: bytes, account: str, issuer: str) -> str:
    label = quote(f"{issuer}:{account}", safe="")
    return (
        f"otpauth://totp/{label}?secret={encode_secret(secret)}"
        f"&issuer={quote(issuer, safe='')}&algorithm=SHA1&digits={DIGITS}&period={PERIOD}"
    )


def new_recovery_code() -> str:
    raw = "".join(secrets.choice(RECOVERY_ALPHABET) for _ in range(10))
    return f"{raw[:5]}-{raw[5:]}"


def normalize_recovery_code(value: str) -> str | None:
    cleaned = value.replace("-", "").replace(" ", "").upper()
    if len(cleaned) != 10 or any(character not in RECOVERY_ALPHABET for character in cleaned):
        return None
    return cleaned
