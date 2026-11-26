"""The minimal S3 client (F9; ADR-0055): request shape, bounds, redaction. No network."""

from datetime import UTC, datetime

import httpx
import pytest
from mediguard_api.anchoring.store import (
    LockRefused,
    ObjectExists,
    S3AnchorStore,
    StoreError,
)

SECRET = "synthetic-secret-key-not-real"  # pragma: allowlist secret
NOW = datetime(2026, 11, 5, 12, 0, tzinfo=UTC)


def store(handler) -> S3AnchorStore:
    return S3AnchorStore(
        "http://127.0.0.1:19000",
        "anchors-bucket",
        "synthetic-access",
        SECRET,
        transport=httpx.MockTransport(handler),
        clock=lambda: NOW,
    )


def test_put_is_write_once_locked_and_signed() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, headers={"x-amz-version-id": "ver-1"})

    version = store(handler).put_once(
        "anchors/t/00000001.json", b'{"a":1}', datetime(2026, 11, 6, 12, 0, tzinfo=UTC)
    )
    request = seen[0]
    assert version == "ver-1" and request.method == "PUT"
    assert request.headers["if-none-match"] == "*"
    assert request.headers["x-amz-object-lock-mode"] == "COMPLIANCE"
    assert request.headers["x-amz-object-lock-retain-until-date"] == "2026-11-06T12:00:00Z"
    assert request.headers["content-md5"]
    authorization = request.headers["authorization"]
    assert authorization.startswith("AWS4-HMAC-SHA256 Credential=synthetic-access/20261105/")
    assert "if-none-match" in authorization and "x-amz-object-lock-mode" in authorization
    assert SECRET not in authorization


@pytest.mark.parametrize("status", [409, 412])
def test_existing_key_is_refused(status: int) -> None:
    with pytest.raises(ObjectExists):
        store(lambda request: httpx.Response(status)).put_once("anchors/a.json", b"{}", NOW)


def test_lock_refusal_and_failures_are_distinguished() -> None:
    with pytest.raises(LockRefused):
        store(lambda request: httpx.Response(403)).delete_version("anchors/a.json", "v1")
    with pytest.raises(StoreError):
        store(lambda request: httpx.Response(500)).delete_version("anchors/a.json", "v1")
    with pytest.raises(StoreError):
        store(lambda request: httpx.Response(200)).put_once("anchors/a.json", b"{}", NOW)


def test_unreachable_store_is_a_store_error_without_detail() -> None:
    def refuse(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError(SECRET)

    with pytest.raises(StoreError) as caught:
        store(refuse).get("anchors/a.json")
    assert SECRET not in str(caught.value) and caught.value.__cause__ is None


def test_listing_parses_versions_and_delete_markers() -> None:
    body = (
        '<ListVersionsResult xmlns="http://s3.amazonaws.com/doc/2006-03-01/">'
        "<IsTruncated>false</IsTruncated>"
        "<Version><Key>anchors/t/1.json</Key><VersionId>b</VersionId><IsLatest>true</IsLatest></Version>"
        "<Version><Key>anchors/t/1.json</Key><VersionId>a</VersionId><IsLatest>false</IsLatest></Version>"
        "<DeleteMarker><Key>anchors/t/2.json</Key><VersionId>c</VersionId><IsLatest>true</IsLatest></DeleteMarker>"
        "</ListVersionsResult>"
    )
    found = store(lambda request: httpx.Response(200, content=body)).list_versions("anchors/t/")
    assert [(v.key, v.version_id, v.is_latest, v.delete_marker) for v in found] == [
        ("anchors/t/1.json", "b", True, False),
        ("anchors/t/1.json", "a", False, False),
        ("anchors/t/2.json", "c", True, True),
    ]
    with pytest.raises(StoreError):
        store(lambda request: httpx.Response(200, content=b"<not xml")).list_versions("a")


@pytest.mark.parametrize(
    "endpoint",
    [
        "http://example.com:9000",
        "http://10.0.0.5:9000",
        "http://user:pw@127.0.0.1:9000",  # pragma: allowlist secret
        "http://127.0.0.1:9000/path",
        "ftp://127.0.0.1",
    ],
)
def test_only_a_loopback_origin_is_accepted(endpoint: str) -> None:
    with pytest.raises(StoreError):
        S3AnchorStore(endpoint, "anchors-bucket", "a", SECRET)


def test_bounds_and_redaction() -> None:
    client = store(lambda request: httpx.Response(200))
    assert SECRET not in repr(client) and "synthetic-access" not in repr(client)
    with pytest.raises(StoreError):
        client.put_once("../escape", b"{}", NOW)
    with pytest.raises(StoreError):
        client.put_once("anchors/a.json", b"x" * (16 * 1024 + 1), NOW)
    with pytest.raises(StoreError):
        S3AnchorStore("http://127.0.0.1:9000", "Bad_Bucket", "a", SECRET)
