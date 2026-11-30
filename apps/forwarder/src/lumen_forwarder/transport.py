import random
import time
from collections.abc import Callable
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from typing import TypeVar
from urllib.parse import urlsplit
from uuid import UUID

import httpx
from lumen_contracts.machine import (
    BatchReceipt,
    CompletionView,
    DnsBatchReceipt,
    DnsIngestRequest,
    HeartbeatAck,
    HeartbeatRequest,
    IdentityBatchReceipt,
    IdentityIngestRequest,
    IngestRequest,
    PcapSourceRegister,
    QnxLabTapSourceRegister,
    RegistrationResult,
    SourceComplete,
    SourceRegister,
    SourceView,
)
from pydantic import BaseModel, SecretStr

from lumen_forwarder.errors import ForwarderError, Retryable, SplitBatch
from lumen_forwarder.state import unique_json

T = TypeVar("T", bound=BaseModel)


def origin_url(value: str) -> str:
    parsed = urlsplit(value)
    if (
        parsed.scheme not in {"http", "https"}
        or not parsed.hostname
        or parsed.username is not None
        or parsed.password is not None
        or parsed.path not in {"", "/"}
        or parsed.query
        or parsed.fragment
        or (parsed.scheme == "http" and parsed.hostname not in {"localhost", "127.0.0.1", "::1"})
    ):
        raise ForwarderError("invalid_origin")
    return value.rstrip("/")


class Transport:
    def __init__(
        self, origin: str, token: SecretStr, *, client: httpx.Client | None = None
    ) -> None:
        self.origin = origin_url(origin)
        self._token = token
        self._client = client or httpx.Client(
            timeout=httpx.Timeout(10), trust_env=False, follow_redirects=False
        )

    def close(self) -> None:
        self._client.close()

    def request(
        self,
        path: str,
        payload: BaseModel | None,
        model: type[T],
        *,
        conflict: str | None = None,
    ) -> T:
        raw_body = payload.model_dump_json().encode() if payload is not None else None
        deadline = time.monotonic() + 30
        try:
            with self._client.stream(
                "POST" if payload is not None else "GET",
                self.origin + path,
                content=raw_body,
                follow_redirects=False,
                headers={
                    "Authorization": "Bearer " + self._token.get_secret_value(),
                    "Content-Type": "application/json",
                    "Accept": "application/json",
                },
            ) as response:
                if response.status_code in {401, 403}:
                    raise ForwarderError("authentication_halted")
                if response.status_code == 410:
                    raise ForwarderError("source_expired")
                if response.status_code == 413:
                    raise SplitBatch("body_too_large")
                if response.status_code == 404:
                    raise ForwarderError("not_found")
                if response.status_code == 409 and conflict is not None:
                    raise ForwarderError(conflict)
                if response.status_code == 429:
                    wait = response.headers.get("retry-after", "")
                    try:
                        seconds = (
                            float(wait)
                            if wait.isdigit()
                            else (parsedate_to_datetime(wait) - datetime.now(UTC)).total_seconds()
                        )
                    except (ValueError, TypeError, OverflowError):
                        seconds = 1.0
                    raise Retryable("rate_limited", max(0.0, seconds))
                if response.status_code >= 500 or response.status_code in {408, 425}:
                    raise Retryable("service_unavailable")
                if response.status_code != 200:
                    raise ForwarderError("request_halted")
                if (
                    response.headers.get("content-type", "").split(";", 1)[0].strip().lower()
                    != "application/json"
                ):
                    raise ForwarderError("invalid_response")
                data = bytearray()
                for chunk in response.iter_bytes():
                    if time.monotonic() >= deadline:
                        raise Retryable("transport_unknown")
                    if len(data) + len(chunk) > 1_048_576:
                        raise ForwarderError("response_too_large")
                    data.extend(chunk)
        except httpx.HTTPError:
            raise Retryable("transport_unknown") from None
        try:
            value = unique_json(bytes(data))
            if not isinstance(value, dict) or set(value) != set(model.model_fields):
                raise ForwarderError("invalid_response")
            for field in ("schema_version", "digest_version"):
                if field in value and (type(value[field]) is not int or value[field] != 1):
                    raise ForwarderError("invalid_response")
            if model is RegistrationResult:
                source = value.get("source")
                if not isinstance(source, dict) or set(source) != set(SourceView.model_fields):
                    raise ForwarderError("invalid_response")
            return model.model_validate_json(data, strict=True, extra="forbid")
        except ValueError:
            raise ForwarderError("invalid_response") from None

    def register(
        self, payload: SourceRegister | PcapSourceRegister | QnxLabTapSourceRegister
    ) -> SourceView:
        return self.request("/api/v1/sensor/source-sessions", payload, RegistrationResult).source

    def source(self, source_id: UUID) -> SourceView:
        return self.request(f"/api/v1/sensor/source-sessions/{source_id}", None, SourceView)

    def existing_completion(self, source_id: UUID) -> CompletionView | None:
        try:
            result = self.request(
                f"/api/v1/sensor/source-sessions/{source_id}/completion", None, CompletionView
            )
        except ForwarderError as exc:
            if exc.code == "not_found":
                return None
            raise
        if result.source_session_id != source_id:
            raise ForwarderError("invalid_receipt")
        return result

    def ingest(self, payload: IngestRequest) -> BatchReceipt:
        receipt = self.request("/api/v1/ingest/zeek/connections", payload, BatchReceipt)
        if (
            receipt.batch_id != payload.batch_id
            or receipt.source_session_id != payload.source_session_id
            or receipt.input_count != len(payload.records)
            or len(receipt.results) != len(payload.records)
            or tuple(row.index for row in receipt.results) != tuple(range(len(payload.records)))
            or any(
                (row.event_id is not None) != (row.outcome in {"accepted", "duplicate"})
                for row in receipt.results
            )
            or any(
                (row.code == "ok") != (row.outcome in {"accepted", "duplicate"})
                for row in receipt.results
            )
            or receipt.accepted_count != sum(row.outcome == "accepted" for row in receipt.results)
            or receipt.duplicate_count != sum(row.outcome == "duplicate" for row in receipt.results)
            or receipt.rejected_count != sum(row.outcome == "rejected" for row in receipt.results)
        ):
            raise ForwarderError("invalid_receipt")
        return receipt

    def ingest_dns(self, payload: DnsIngestRequest) -> DnsBatchReceipt:
        # 409 means the server refuses DNS enrichment (disabled workspace or sensor not opted in).
        receipt = self.request(
            "/api/v1/ingest/zeek/dns", payload, DnsBatchReceipt, conflict="dns_enrichment_refused"
        )
        if (
            receipt.batch_id != payload.batch_id
            or receipt.input_count != len(payload.records)
            or len(receipt.results) != len(payload.records)
            or tuple(row.index for row in receipt.results) != tuple(range(len(payload.records)))
            or any(
                (row.observation_id is not None) != (row.outcome in {"accepted", "duplicate"})
                for row in receipt.results
            )
            or receipt.accepted_count != sum(row.outcome == "accepted" for row in receipt.results)
            or receipt.duplicate_count != sum(row.outcome == "duplicate" for row in receipt.results)
            or receipt.rejected_count != sum(row.outcome == "rejected" for row in receipt.results)
        ):
            raise ForwarderError("invalid_receipt")
        return receipt

    def ingest_identity(self, payload: IdentityIngestRequest) -> IdentityBatchReceipt:
        # 409 means the server refuses passive identity (disabled workspace or sensor not opted in).
        receipt = self.request(
            "/api/v1/ingest/zeek/identity",
            payload,
            IdentityBatchReceipt,
            conflict="identity_enrichment_refused",
        )
        if (
            receipt.batch_id != payload.batch_id
            or receipt.input_count != len(payload.records)
            or len(receipt.results) != len(payload.records)
            or tuple(row.index for row in receipt.results) != tuple(range(len(payload.records)))
            or any(
                (row.observation_id is not None) != (row.outcome in {"accepted", "duplicate"})
                for row in receipt.results
            )
            or receipt.accepted_count != sum(row.outcome == "accepted" for row in receipt.results)
            or receipt.duplicate_count != sum(row.outcome == "duplicate" for row in receipt.results)
            or receipt.rejected_count != sum(row.outcome == "rejected" for row in receipt.results)
        ):
            raise ForwarderError("invalid_receipt")
        return receipt

    def complete(self, source_id: str, payload: SourceComplete) -> CompletionView:
        result = self.request(
            f"/api/v1/sensor/source-sessions/{source_id}/complete", payload, CompletionView
        )
        if (
            str(result.source_session_id) != source_id
            or result.completion_key != payload.completion_key
        ):
            raise ForwarderError("invalid_receipt")
        return result

    def heartbeat(self, payload: HeartbeatRequest) -> HeartbeatAck:
        result = self.request("/api/v1/sensor/heartbeat", payload, HeartbeatAck)
        if result.heartbeat_id != payload.heartbeat_id:
            raise ForwarderError("invalid_receipt")
        return result


def retry[T](
    operation: Callable[[], T],
    *,
    attempts: int = 5,
    sleep: Callable[[float], None] = time.sleep,
    jitter: Callable[[], float] = random.random,
    on_failure: Callable[[float], None] | None = None,
) -> T:
    for attempt in range(attempts):
        try:
            return operation()
        except Retryable as exc:
            delay = max(exc.retry_after, min(30.0, 0.5 * 2**attempt) * (0.5 + jitter() / 2))
            if on_failure is not None:
                on_failure(delay)
            if attempt + 1 == attempts or delay > 300:
                raise
            sleep(delay)
    raise ForwarderError("retry_exhausted")
