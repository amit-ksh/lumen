"""Bounded position proofs; every page still requires current server authorization."""

import base64
import binascii
import hashlib
import hmac
import json
import re
from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, ValidationError

from mediguard_api.auth.proofs import SessionProofs
from mediguard_api.errors import ApiError


class CursorPosition(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    binding: str = Field(pattern=r"^[a-f0-9]{64}$")


class Position(CursorPosition):
    at: AwareDatetime
    id: UUID
    kind: Literal["network", "sensor", "manual", "signal"] | None = None
    version: int | None = Field(default=None, ge=1, le=2**31 - 1)


def binding(proofs: SessionProofs, tenant: UUID, user: UUID, purpose: str, filters: str) -> str:
    digest = hashlib.sha256(filters.encode()).hexdigest()
    data = json.dumps([str(tenant), str(user), purpose, digest], separators=(",", ":")).encode()
    return proofs.cursor_signature(b"binding:" + data)


def encode(
    proofs: SessionProofs,
    context: str,
    at: datetime,
    identifier: UUID,
    *,
    kind: Literal["network", "sensor", "manual", "signal"] | None = None,
    version: int | None = None,
) -> str:
    return encode_payload(
        proofs, Position(binding=context, at=at, id=identifier, kind=kind, version=version)
    )


def encode_payload(proofs: SessionProofs, payload: CursorPosition) -> str:
    data = payload.model_dump_json(exclude_none=True).encode()
    signature = proofs.cursor_signature(b"position:" + data)
    return base64.urlsafe_b64encode(data).decode().rstrip("=") + "." + signature


def decode(proofs: SessionProofs, context: str, token: str) -> Position:
    return decode_payload(proofs, context, token, Position)


def decode_payload[T: CursorPosition](
    proofs: SessionProofs, context: str, token: str, model: type[T]
) -> T:
    try:
        if len(token) > 2048 or not re.fullmatch(r"[A-Za-z0-9_-]+\.[a-f0-9]{64}", token):
            raise ValueError("cursor_shape")
        encoded, signature = token.split(".")
        data = base64.b64decode(encoded + "=" * (-len(encoded) % 4), altchars=b"-_", validate=True)
        if not hmac.compare_digest(signature, proofs.cursor_signature(b"position:" + data)):
            raise ValueError("cursor_signature")
        item = model.model_validate_json(data)
        if not hmac.compare_digest(item.binding, context):
            raise ValueError("cursor_binding")
        return item
    except (ValueError, ValidationError, binascii.Error, UnicodeError):
        raise ApiError(422, "invalid_cursor", "Page cursor is invalid for this request") from None
