"""Explicit, optional OpenAI Responses adapter with strict JSON-schema output.

It never discovers credentials, sends no tools, stores nothing (``store: false``) and
treats the reply as untrusted text until ``claims.validate_candidate`` accepts it.
"""

import hashlib
import json
import re
from typing import Any, Literal

import httpx
from pydantic import BaseModel, ConfigDict, Field, SecretStr, ValidationError

from mediguard_api.ai.claims import (
    MAX_CANDIDATE_BYTES,
    Candidate,
    ClaimError,
    checked_facts,
    decode_json,
)
from mediguard_api.ai.provider import (
    MAX_REQUEST_BYTES,
    MAX_RESPONSE_BYTES,
    NETWORK_DEADLINE_SECONDS,
    POLICY,
    READ_TIMEOUT_SECONDS,
    ProviderError,
    Reply,
    post_bounded,
)
from mediguard_api.ai.schemas import BundleFacts, canonical_facts

ENDPOINT = "https://api.openai.com/v1/responses"
# Keywords outside the strict structured-output subset; local validation stays authoritative.
_DROP = {
    "title",
    "description",
    "default",
    "minLength",
    "maxLength",
    "pattern",
    "minItems",
    "maxItems",
    "minimum",
    "maximum",
    "format",
}


def strict_schema(node: Any) -> Any:
    """Reduce a pydantic schema to the strict subset: closed objects, all keys required."""
    if isinstance(node, list):
        return [strict_schema(item) for item in node]
    if not isinstance(node, dict):
        return node
    result: dict[str, Any] = {}
    for key, value in node.items():
        if key in _DROP:
            continue
        if key == "const":
            result["enum"] = [value]
        elif key in {"properties", "$defs"}:
            result[key] = {name: strict_schema(item) for name, item in value.items()}
        else:
            result[key] = strict_schema(value)
    if result.get("type") == "object" and "properties" in result:
        result["additionalProperties"] = False
        result["required"] = list(result["properties"])
    return result


class _Wire(BaseModel):
    model_config = ConfigDict(extra="ignore", strict=True, hide_input_in_errors=True)


class _Content(_Wire):
    type: str = Field(max_length=32)
    text: str | None = Field(default=None, max_length=MAX_RESPONSE_BYTES)


class _Item(_Wire):
    type: str = Field(max_length=32)
    content: tuple[_Content, ...] = Field(default=(), max_length=4)


class _Incomplete(_Wire):
    reason: str | None = Field(default=None, max_length=64)


class _Response(_Wire):
    status: Literal["completed", "incomplete", "failed", "cancelled", "queued", "in_progress"]
    model: str = Field(max_length=96)
    output: tuple[_Item, ...] = Field(default=(), max_length=8)
    error: dict[str, Any] | None = None
    incomplete_details: _Incomplete | None = None


def _reply(data: bytes, model: str) -> Reply:
    try:
        decode_json(data, MAX_RESPONSE_BYTES)
        response = _Response.model_validate_json(data, strict=True)
        if response.status == "incomplete":
            details = response.incomplete_details
            filtered = details is not None and details.reason == "content_filter"
            raise ProviderError("blocked" if filtered else "too_large")
        if response.status != "completed" or response.error is not None:
            raise ProviderError("invalid_output")
        if response.model != model and not response.model.startswith(model + "-"):
            raise ProviderError("invalid_output")
        messages = [item for item in response.output if item.type == "message"]
        if len(messages) != 1 or len(response.output) != 1:
            raise ProviderError("invalid_output")
        parts = messages[0].content
        if any(part.type == "refusal" for part in parts):
            raise ProviderError("blocked")
        if len(parts) != 1 or parts[0].type != "output_text" or not parts[0].text:
            raise ProviderError("invalid_output")
        content = parts[0].text.encode("utf-8")
        if len(content) > MAX_CANDIDATE_BYTES:
            raise ProviderError("too_large")
        return Reply(model_version=response.model, content=content)
    except (ValidationError, ClaimError, UnicodeError):
        raise ProviderError("invalid_output") from None


class OpenAIResponses:
    def __init__(
        self,
        key: SecretStr,
        model: str,
        *,
        transport: httpx.AsyncBaseTransport | None = None,
        loopback_endpoint: str | None = None,
        deadline: float | None = None,
        read_timeout: float = READ_TIMEOUT_SECONDS,
    ) -> None:
        if (
            not isinstance(key, SecretStr)
            or not 16 <= len(key.get_secret_value()) <= 512
            or re.fullmatch(r"[!-~]+", key.get_secret_value()) is None
            or type(model) is not str
            or re.fullmatch(r"gpt-[a-z0-9][a-z0-9.-]{0,80}", model) is None
        ):
            raise ProviderError("invalid_configuration")
        # Only the local mock may replace the fixed endpoint, and never through settings.
        if loopback_endpoint is not None and (
            re.fullmatch(r"http://127\.0\.0\.1:[0-9]{2,5}/v1/responses", loopback_endpoint) is None
        ):
            raise ProviderError("invalid_configuration")
        self._key = key
        self._model = model
        self._transport = transport
        self._deadline = deadline
        self._read_timeout = read_timeout
        self._endpoint = loopback_endpoint or ENDPOINT

    def __repr__(self) -> str:
        return f"OpenAIResponses(model={self._model!r}, key=<redacted>)"

    async def generate(self, evidence: BundleFacts) -> Reply:
        facts = checked_facts(evidence)
        # NET-004 taxonomy requires a separate disclosure/conformance review under MG-075.
        if any(alert.rule_id == "NET-004" for alert in facts.alerts):
            raise ProviderError("invalid_configuration")
        body = json.dumps(
            {
                "model": self._model,
                "instructions": POLICY,
                "input": json.dumps(
                    {
                        "facts_sha256": hashlib.sha256(canonical_facts(facts)).hexdigest(),
                        "evidence": facts.model_dump(mode="json"),
                    },
                    separators=(",", ":"),
                    ensure_ascii=True,
                ),
                "store": False,
                "max_output_tokens": 8192,
                "text": {
                    "format": {
                        "type": "json_schema",
                        "name": "candidate_v1",
                        "strict": True,
                        "schema": strict_schema(Candidate.model_json_schema()),
                    }
                },
            },
            separators=(",", ":"),
            ensure_ascii=True,
            allow_nan=False,
        ).encode("utf-8")
        if len(body) > MAX_REQUEST_BYTES:
            raise ProviderError("too_large")
        if self._key.get_secret_value().encode() in body:
            raise ProviderError("invalid_configuration")
        data = await post_bounded(
            self._endpoint,
            {"authorization": "Bearer " + self._key.get_secret_value()},
            body,
            self._transport,
            self._deadline if self._deadline is not None else NETWORK_DEADLINE_SECONDS,
            self._read_timeout,
        )
        return _reply(data, self._model)
