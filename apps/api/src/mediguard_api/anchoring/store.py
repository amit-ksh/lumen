"""Object-lock store for audit anchors (ADR-0055): a protocol and a minimal S3 client.

The S3 client is a small SigV4 implementation over httpx (no new dependency). It is limited to
a loopback endpoint in this local lab. Credentials are held as secrets and never appear in
repr, logs or errors.
"""

import base64
import hashlib
import hmac
import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Protocol
from urllib.parse import quote, urlsplit
from xml.etree import ElementTree

import httpx

REGION = "us-east-1"
MAX_OBJECT_BYTES = 16 * 1024
BUCKET = re.compile(r"^[a-z0-9][a-z0-9.-]{1,61}[a-z0-9]$")
KEY = re.compile(r"^[A-Za-z0-9/_.=-]{1,200}$")
LOOPBACK = frozenset({"127.0.0.1", "localhost", "::1"})


class StoreError(Exception):
    """The store was unreachable or refused a request. The message is safe to log."""


class ObjectExists(StoreError):
    """A write-once key already holds a version."""


class LockRefused(StoreError):
    """The object lock refused a delete or shortening request."""


@dataclass(frozen=True)
class StoredVersion:
    key: str
    version_id: str
    is_latest: bool
    delete_marker: bool = False


class AnchorStore(Protocol):
    def put_once(self, key: str, body: bytes, retain_until: datetime) -> str:
        """Write a new locked object only if the key is empty; returns its version id."""

    def get(self, key: str, version_id: str | None = None) -> bytes: ...

    def list_versions(self, prefix: str) -> list[StoredVersion]: ...

    def delete_version(self, key: str, version_id: str) -> None: ...


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _hmac(key: bytes, message: str) -> bytes:
    return hmac.new(key, message.encode(), hashlib.sha256).digest()


class S3AnchorStore:
    def __init__(
        self,
        endpoint: str,
        bucket: str,
        access_key: str,
        secret_key: str,
        *,
        transport: httpx.BaseTransport | None = None,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
        max_object_bytes: int = MAX_OBJECT_BYTES,
        timeout: float = 5.0,
    ) -> None:
        parts = urlsplit(endpoint)
        if (
            parts.scheme not in {"http", "https"}
            or parts.hostname not in LOOPBACK
            or parts.username
            or parts.password
            or parts.path not in {"", "/"}
            or parts.query
            or parts.fragment
        ):
            raise StoreError("Anchor endpoint must be a loopback origin in this lab")
        if not BUCKET.fullmatch(bucket):
            raise StoreError("Anchor bucket name is invalid")
        self._origin = f"{parts.scheme}://{parts.netloc}"
        self._host = parts.netloc
        self._bucket = bucket
        self._access = access_key
        self._secret = secret_key
        self._transport = transport
        self._clock = clock
        self._max_bytes = max_object_bytes
        self._timeout = timeout

    def __repr__(self) -> str:
        return "S3AnchorStore(<redacted>)"

    def _request(
        self,
        method: str,
        path: str,
        *,
        query: dict[str, str] | None = None,
        body: bytes = b"",
        headers: dict[str, str] | None = None,
    ) -> httpx.Response:
        now = self._clock()
        stamp, day = now.strftime("%Y%m%dT%H%M%SZ"), now.strftime("%Y%m%d")
        payload_hash = _sha256(body)
        signed = {
            "host": self._host,
            "x-amz-content-sha256": payload_hash,
            "x-amz-date": stamp,
            **{name.lower(): value.strip() for name, value in (headers or {}).items()},
        }
        names = sorted(signed)
        canonical_query = "&".join(
            f"{quote(name, safe='-_.~')}={quote(value, safe='-_.~')}"
            for name, value in sorted((query or {}).items())
        )
        canonical = "\n".join(
            [
                method,
                quote(path, safe="/-_.~"),
                canonical_query,
                "".join(f"{name}:{signed[name]}\n" for name in names),
                ";".join(names),
                payload_hash,
            ]
        )
        scope = f"{day}/{REGION}/s3/aws4_request"
        to_sign = f"AWS4-HMAC-SHA256\n{stamp}\n{scope}\n{_sha256(canonical.encode())}"
        derived = _hmac(
            _hmac(_hmac(_hmac(f"AWS4{self._secret}".encode(), day), REGION), "s3"), "aws4_request"
        )
        signature = hmac.new(derived, to_sign.encode(), hashlib.sha256).hexdigest()
        authorization = (
            f"AWS4-HMAC-SHA256 Credential={self._access}/{scope}, "
            f"SignedHeaders={';'.join(names)}, Signature={signature}"
        )
        try:
            with httpx.Client(
                transport=self._transport,
                follow_redirects=False,
                timeout=self._timeout,
                trust_env=False,
            ) as client:
                return client.request(
                    method,
                    f"{self._origin}{quote(path, safe='/-_.~')}",
                    params=query,
                    content=body,
                    headers={
                        **{k: v for k, v in signed.items() if k != "host"},
                        "Authorization": authorization,
                    },
                )
        except httpx.HTTPError:
            raise StoreError("Anchor store is unreachable") from None

    def ensure_bucket(self, retention_days: int) -> None:
        """Create the bucket with object lock (COMPLIANCE default retention) if absent."""
        path = f"/{self._bucket}"
        found = self._request("HEAD", path)
        if found.status_code == 404:
            created = self._request(
                "PUT", path, headers={"x-amz-bucket-object-lock-enabled": "true"}
            )
            if created.status_code not in {200, 409}:
                raise StoreError("Anchor bucket could not be created")
        elif found.status_code != 200:
            raise StoreError("Anchor bucket is not accessible")
        configuration = (
            '<ObjectLockConfiguration xmlns="http://s3.amazonaws.com/doc/2006-03-01/">'
            "<ObjectLockEnabled>Enabled</ObjectLockEnabled><Rule><DefaultRetention>"
            f"<Mode>COMPLIANCE</Mode><Days>{int(retention_days)}</Days>"
            "</DefaultRetention></Rule></ObjectLockConfiguration>"
        ).encode()
        applied = self._request(
            "PUT",
            path,
            query={"object-lock": ""},
            body=configuration,
            headers={
                "Content-MD5": base64.b64encode(
                    hashlib.md5(configuration, usedforsecurity=False).digest()
                ).decode()
            },
        )
        if applied.status_code != 200:
            raise StoreError("Anchor bucket object lock could not be confirmed")

    def put_once(self, key: str, body: bytes, retain_until: datetime) -> str:
        if not KEY.fullmatch(key) or len(body) > self._max_bytes:
            raise StoreError("Anchor object is outside the allowed bounds")
        response = self._request(
            "PUT",
            f"/{self._bucket}/{key}",
            body=body,
            headers={
                "Content-Type": "application/json",
                "Content-MD5": base64.b64encode(
                    hashlib.md5(body, usedforsecurity=False).digest()
                ).decode(),
                "If-None-Match": "*",
                "x-amz-object-lock-mode": "COMPLIANCE",
                "x-amz-object-lock-retain-until-date": retain_until.astimezone(UTC).strftime(
                    "%Y-%m-%dT%H:%M:%SZ"
                ),
            },
        )
        if response.status_code in {409, 412}:
            raise ObjectExists("Anchor key already exists")
        version = response.headers.get("x-amz-version-id")
        if response.status_code != 200 or not version:
            raise StoreError("Anchor write was refused")
        return str(version)

    def get(self, key: str, version_id: str | None = None) -> bytes:
        if not KEY.fullmatch(key):
            raise StoreError("Anchor key is invalid")
        response = self._request(
            "GET",
            f"/{self._bucket}/{key}",
            query={"versionId": version_id} if version_id else None,
        )
        if response.status_code != 200 or len(response.content) > self._max_bytes:
            raise StoreError("Anchor object is not available")
        return response.content

    def list_versions(self, prefix: str) -> list[StoredVersion]:
        found: list[StoredVersion] = []
        marker: dict[str, str] = {}
        for _ in range(100):
            response = self._request(
                "GET",
                f"/{self._bucket}",
                query={"versions": "", "prefix": prefix, "max-keys": "1000", **marker},
            )
            if response.status_code != 200 or len(response.content) > 4 * 1024 * 1024:
                raise StoreError("Anchor listing is not available")
            try:
                root = ElementTree.fromstring(response.content)  # noqa: S314 - bounded lab reply
            except ElementTree.ParseError:
                raise StoreError("Anchor listing is malformed") from None
            for element in root:
                tag = element.tag.rpartition("}")[2]
                if tag not in {"Version", "DeleteMarker"}:
                    continue
                values = {child.tag.rpartition("}")[2]: child.text or "" for child in element}
                found.append(
                    StoredVersion(
                        values.get("Key", ""),
                        values.get("VersionId", ""),
                        values.get("IsLatest") == "true",
                        tag == "DeleteMarker",
                    )
                )
            truncated = next(
                (c.text for c in root if c.tag.rpartition("}")[2] == "IsTruncated"), "false"
            )
            if truncated != "true":
                return found
            next_key = next(
                (c.text for c in root if c.tag.rpartition("}")[2] == "NextKeyMarker"), None
            )
            next_version = next(
                (c.text for c in root if c.tag.rpartition("}")[2] == "NextVersionIdMarker"), None
            )
            if not next_key:
                raise StoreError("Anchor listing is malformed")
            marker = {"key-marker": next_key, "version-id-marker": next_version or ""}
        raise StoreError("Anchor listing exceeded its bound")

    def delete_version(self, key: str, version_id: str) -> None:
        response = self._request(
            "DELETE", f"/{self._bucket}/{key}", query={"versionId": version_id}
        )
        if response.status_code in {200, 204}:
            return
        if response.status_code in {400, 403}:
            raise LockRefused("Object lock refused the delete")
        raise StoreError("Anchor delete failed")
