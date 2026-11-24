"""Object-lock bucket for encrypted archives: the F9 SigV4 client with a larger bound.

The bucket is separate from the audit-anchor bucket and lives outside the database volume.
`check_posture` refuses to upload unless versioning and COMPLIANCE object lock are confirmed.
"""

from collections.abc import Callable
from datetime import UTC, datetime
from xml.etree import ElementTree

import httpx

from mediguard_api.anchoring.store import S3AnchorStore, StoreError

MAX_ARCHIVE_BYTES = 512 * 1024 * 1024


class BackupStore(S3AnchorStore):
    def __init__(
        self,
        endpoint: str,
        bucket: str,
        access_key: str,
        secret_key: str,
        *,
        transport: httpx.BaseTransport | None = None,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        super().__init__(
            endpoint,
            bucket,
            access_key,
            secret_key,
            transport=transport,
            clock=clock,
            max_object_bytes=MAX_ARCHIVE_BYTES,
            timeout=120.0,
        )

    def __repr__(self) -> str:
        return "BackupStore(<redacted>)"

    def check_posture(self) -> None:
        """Versioning enabled and COMPLIANCE default retention, or refuse."""
        path = f"/{self._bucket}"
        versioning = self._request("GET", path, query={"versioning": ""})
        lock = self._request("GET", path, query={"object-lock": ""})
        if versioning.status_code != 200 or lock.status_code != 200:
            raise StoreError("backup_bucket_posture_unconfirmed")
        try:
            status = _text(versioning.content, "Status")
            enabled = _text(lock.content, "ObjectLockEnabled")
            mode = _text(lock.content, "Mode")
        except ElementTree.ParseError:
            raise StoreError("backup_bucket_posture_unconfirmed") from None
        if status != "Enabled" or enabled != "Enabled" or mode != "COMPLIANCE":
            raise StoreError("backup_bucket_posture_insufficient")


def _text(content: bytes, name: str) -> str | None:
    root = ElementTree.fromstring(content)  # noqa: S314 - bounded loopback lab reply
    for element in root.iter():
        if element.tag.rpartition("}")[2] == name:
            return (element.text or "").strip()
    return None
