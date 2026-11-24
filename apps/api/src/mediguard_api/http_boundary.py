"""Bounded API request handling and value-free error/log boundaries."""

import asyncio
import json
import logging
from decimal import Decimal, DecimalException
from urllib.parse import urlsplit
from uuid import uuid4

from starlette.datastructures import Headers
from starlette.requests import Request
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from mediguard_api.errors import ApiError, error_response
from mediguard_api.settings import Settings

logger = logging.getLogger("mediguard.http")


def _unique_keys(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate key")
        result[key] = value
    return result


def _finite(value: str) -> None:
    raise ValueError("nonfinite JSON")


class ApiBoundary:
    def __init__(self, app: ASGIApp, settings: Settings) -> None:
        self.app = app
        self.settings = settings

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        scope.setdefault("state", {})["request_id"] = str(uuid4())
        request = Request(scope)
        headers = Headers(scope=scope)
        if len(scope.get("raw_path", b"")) + len(scope.get("query_string", b"")) > 8192:
            await error_response(request, ApiError(414, "uri_too_long", "Request URI is too long"))(
                scope, receive, send
            )
            return
        sensitive = {
            b"host",
            b"origin",
            b"content-length",
            b"content-type",
            b"cookie",
            b"authorization",
            b"x-csrf-token",
        }
        seen: set[bytes] = set()
        for name, _ in scope["headers"]:
            if name in sensitive and name in seen:
                await error_response(
                    request, ApiError(400, "ambiguous_headers", "Invalid request headers")
                )(scope, receive, send)
                return
            seen.add(name)
        if sum(len(key) + len(value) for key, value in scope["headers"]) > 16_384:
            await error_response(
                request, ApiError(431, "headers_too_large", "Request headers are too large")
            )(scope, receive, send)
            return
        # The host list is configuration, never derived from Origin/forwarded headers.
        try:
            raw_host = headers.get("host", "")
            parsed = urlsplit("http://" + raw_host)
            host = parsed.hostname
            if (
                parsed.username
                or parsed.password
                or parsed.path
                or parsed.query
                or parsed.fragment
                or raw_host.endswith(":")
            ):
                host = None
            _ = parsed.port  # Validate port syntax/range without trusting it as configuration.
        except ValueError:
            host = None
        if host not in self.settings.api_allowed_hosts:
            await error_response(request, ApiError(400, "invalid_host", "Invalid request host"))(
                scope, receive, send
            )
            return
        session_name = (
            "__Host-mediguard_session"
            if self.settings.session_cookie_secure
            else "mediguard_session"
        )
        cookie_names = [
            part.strip().split("=", 1)[0] for part in headers.get("cookie", "").split(";")
        ]
        if cookie_names.count(session_name) > 1:
            await error_response(
                request, ApiError(400, "ambiguous_cookie", "Invalid session cookie")
            )(scope, receive, send)
            return
        if (
            scope["path"].startswith("/api/")
            and self.settings.app_env in {"demo", "production"}
            and scope["scheme"] != "https"
        ):
            await error_response(request, ApiError(400, "https_required", "HTTPS is required"))(
                scope, receive, send
            )
            return
        body = b""
        if scope["path"].startswith("/api/"):
            limit = (
                262_144
                if scope["path"].startswith("/api/v1/devices/")
                and scope["path"].endswith("/baseline/revisions")
                else 262_144
                if scope["path"].rstrip("/") == "/api/v1/imports"
                else 4096
                if scope["path"].startswith(
                    (
                        "/api/v1/imports/",
                        "/api/v1/binding-suggestions",
                        "/api/v1/auth",
                        "/api/v1/users",
                        "/api/v1/settings",
                        "/api/v1/retention-",
                        "/api/v1/devices",
                        "/api/v1/capture-segments",
                        "/api/v1/device-mappings",
                        "/api/v1/sensors",
                        "/api/v1/sensor/heartbeat",
                        "/api/v1/sensor/source-",
                    )
                )
                else 1_048_576
            )
            if scope["path"].startswith("/api/v1/sensors/") and scope["path"].rstrip("/").endswith(
                "/certificates"
            ):
                limit = 8192  # one bounded CSR; the schema caps the PEM itself
            if scope["path"].rstrip("/") == "/api/v1/saved-filters" or scope["path"].startswith(
                "/api/v1/saved-filters/"
            ):
                limit = 8192
            if scope["path"].rstrip("/") == "/api/v1/exports":
                limit = 16_384
            if scope["path"] == "/api/v1/incidents" or scope["path"].startswith(
                "/api/v1/incidents/"
            ):
                limit = 65_536 if scope["path"].endswith("/notes") else 4096
            try:
                length = headers.get("content-length")
                if length is not None and (not length.isdecimal() or len(length) > 10):
                    raise ApiError(400, "invalid_length", "Invalid request length")
                if length is not None and int(length) > limit:
                    raise ApiError(413, "body_too_large", "Request body is too large")
                buffer = bytearray()
                async with asyncio.timeout(10):
                    while True:
                        message = await receive()
                        if message["type"] == "http.disconnect":
                            return
                        buffer.extend(message.get("body", b""))
                        if len(buffer) > limit:
                            raise ApiError(413, "body_too_large", "Request body is too large")
                        if not message.get("more_body", False):
                            break
                body = bytes(buffer)
                if body:
                    if (
                        headers.get("content-type", "").split(";", 1)[0].strip().lower()
                        != "application/json"
                    ):
                        raise ApiError(415, "json_required", "Use application/json")
                    json.loads(
                        body,
                        object_pairs_hook=_unique_keys,
                        parse_constant=_finite,
                        parse_float=Decimal,
                    )
            except ApiError as error:
                await error_response(request, error)(scope, receive, send)
                return
            except TimeoutError:
                await error_response(request, ApiError(408, "body_timeout", "Request timed out"))(
                    scope, receive, send
                )
                return
            except (ValueError, UnicodeError, RecursionError, DecimalException):
                await error_response(
                    request, ApiError(400, "invalid_json", "Invalid JSON request")
                )(scope, receive, send)
                return
        replayed = False
        started = False

        async def replay_receive() -> Message:
            nonlocal replayed
            if not replayed and scope["path"].startswith("/api/"):
                replayed = True
                return {"type": "http.request", "body": body, "more_body": False}
            return await receive()

        async def safe_send(message: Message) -> None:
            nonlocal started
            if message["type"] == "http.response.start":
                started = True
                method = (
                    scope["method"]
                    if scope["method"] in {"GET", "POST", "PATCH", "DELETE", "HEAD", "OPTIONS"}
                    else "OTHER"
                )
                logger.info(
                    "api_response",
                    extra={
                        "request_id": scope["state"]["request_id"],
                        "method": method,
                        "status_code": message["status"],
                    },
                )
                additions = [
                    (b"x-request-id", scope["state"]["request_id"].encode()),
                    (b"x-content-type-options", b"nosniff"),
                    (b"x-frame-options", b"DENY"),
                ]
                if scope["path"].startswith("/api/"):
                    additions += [(b"cache-control", b"no-store"), (b"pragma", b"no-cache")]
                existing = [
                    (key, value)
                    for key, value in message["headers"]
                    if key not in {item[0] for item in additions}
                ]
                message = {**message, "headers": existing + additions}
            await send(message)

        try:
            await self.app(scope, replay_receive, safe_send)
        except Exception:
            # Never log exception strings, SQL values, request headers or bodies.
            logger.error("api_request_failed", extra={"request_id": scope["state"]["request_id"]})
            if started:
                raise
            await error_response(
                request, ApiError(500, "internal_error", "Request could not be completed")
            )(scope, replay_receive, safe_send)
