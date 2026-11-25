"""Explicit, optional Gemini REST adapter; never discovers credentials or enables AI."""

import hashlib
import json
import re
from typing import Literal

import httpx
from pydantic import BaseModel, ConfigDict, Field, SecretStr, ValidationError

from mediguard_api.ai.claims import (
    MAX_CANDIDATE_BYTES,
    ClaimError,
    candidate_response_schema,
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

SEED = 20_260_101  # fixed so repeated evaluations of identical evidence are comparable


class _Wire(BaseModel):
    model_config = ConfigDict(extra="ignore", strict=True, hide_input_in_errors=True)


class _Rating(_Wire):
    blocked: bool = False


class _Feedback(_Wire):
    blockReason: str | None = Field(default=None, max_length=64)
    safetyRatings: tuple[_Rating, ...] = Field(default=(), max_length=20)


class _Part(_Wire):
    model_config = ConfigDict(extra="forbid", strict=True, hide_input_in_errors=True)
    text: str = Field(min_length=1, max_length=MAX_RESPONSE_BYTES)
    thought: bool = False
    thoughtSignature: str | None = Field(
        default=None, max_length=4096, pattern=r"^[A-Za-z0-9+/=_-]*$"
    )


class _Content(_Wire):
    role: Literal["model"]
    parts: tuple[_Part, ...] = Field(min_length=1, max_length=1)


class _Candidate(_Wire):
    finishReason: str = Field(max_length=64)
    content: _Content | None = None
    safetyRatings: tuple[_Rating, ...] = Field(default=(), max_length=20)


class _Response(_Wire):
    candidates: tuple[_Candidate, ...] = Field(default=(), max_length=1)
    modelVersion: str | None = Field(default=None, max_length=96)
    promptFeedback: _Feedback | None = None


def _reply(data: bytes, model: str) -> Reply:
    try:
        decode_json(data, MAX_RESPONSE_BYTES)
        response = _Response.model_validate_json(data, strict=True)
        feedback = response.promptFeedback
        if feedback and (
            feedback.blockReason not in {None, "BLOCK_REASON_UNSPECIFIED"}
            or any(item.blocked for item in feedback.safetyRatings)
        ):
            raise ProviderError("blocked")
        if len(response.candidates) != 1 or response.modelVersion != model:
            raise ProviderError("invalid_output")
        candidate = response.candidates[0]
        if any(item.blocked for item in candidate.safetyRatings) or candidate.finishReason in {
            "SAFETY",
            "RECITATION",
            "BLOCKLIST",
            "PROHIBITED_CONTENT",
            "SPII",
            "IMAGE_SAFETY",
        }:
            raise ProviderError("blocked")
        if candidate.finishReason != "STOP" or candidate.content is None:
            raise ProviderError("invalid_output")
        part = candidate.content.parts[0]
        if part.thought:
            raise ProviderError("invalid_output")
        content = part.text.encode("utf-8")
        if len(content) > MAX_CANDIDATE_BYTES:
            raise ProviderError("too_large")
        return Reply(model_version=model, content=content)
    except (ValidationError, ClaimError, UnicodeError):
        raise ProviderError("invalid_output") from None


class Gemini:
    def __init__(
        self,
        key: SecretStr,
        model: str,
        *,
        transport: httpx.AsyncBaseTransport | None = None,
        deadline: float | None = None,
        read_timeout: float = READ_TIMEOUT_SECONDS,
    ) -> None:
        if (
            not isinstance(key, SecretStr)
            or not 16 <= len(key.get_secret_value()) <= 512
            or re.fullmatch(r"[!-~]+", key.get_secret_value()) is None
            or type(model) is not str
            or re.fullmatch(r"gemini-[a-z0-9][a-z0-9.-]{0,80}", model) is None
        ):
            raise ProviderError("invalid_configuration")
        self._key = key
        self._model = model
        self._transport = transport
        self._deadline = deadline
        self._read_timeout = read_timeout

    async def generate(self, evidence: BundleFacts) -> Reply:
        facts = checked_facts(evidence)
        # NET-004 taxonomy requires a separate disclosure/conformance review under MG-075.
        if any(alert.rule_id == "NET-004" for alert in facts.alerts):
            raise ProviderError("invalid_configuration")
        body = json.dumps(
            {
                "systemInstruction": {"parts": [{"text": POLICY}]},
                "contents": [
                    {
                        "role": "user",
                        "parts": [
                            {
                                "text": json.dumps(
                                    {
                                        "facts_sha256": hashlib.sha256(
                                            canonical_facts(facts)
                                        ).hexdigest(),
                                        "evidence": facts.model_dump(mode="json"),
                                    },
                                    separators=(",", ":"),
                                    ensure_ascii=True,
                                )
                            }
                        ],
                    }
                ],
                "generationConfig": {
                    "candidateCount": 1,
                    # Thinking tokens share this budget; the candidate itself is far smaller.
                    "maxOutputTokens": 8192,
                    "temperature": 0,
                    "seed": SEED,
                    "thinkingConfig": {"thinkingLevel": "low"},
                    "responseMimeType": "application/json",
                    "responseJsonSchema": candidate_response_schema(facts),
                },
            },
            separators=(",", ":"),
            ensure_ascii=True,
            allow_nan=False,
        ).encode("utf-8")
        if len(body) > MAX_REQUEST_BYTES:
            raise ProviderError("too_large")
        endpoint = (
            "https://generativelanguage.googleapis.com/v1beta/models/"
            + self._model
            + ":generateContent"
        )
        if (
            self._key.get_secret_value() in endpoint
            or self._key.get_secret_value().encode() in body
        ):
            raise ProviderError("invalid_configuration")
        data = await post_bounded(
            endpoint,
            {"x-goog-api-key": self._key.get_secret_value()},
            body,
            self._transport,
            self._deadline if self._deadline is not None else NETWORK_DEADLINE_SECONDS,
            self._read_timeout,
        )
        return _reply(data, self._model)
