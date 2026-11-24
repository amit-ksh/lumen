"""A faithful in-memory model of an S3 object-lock COMPLIANCE bucket for anchor tests (F9).

It mirrors the behavior the anchoring code relies on: versioned keys, `If-None-Match: *`
write-once puts, listing newest first, and delete-by-version refused until retention ends.
`privileged_overwrite` is what an attacker with write credentials could still do (add a newer
version); it never removes the locked original. `tamper_original` models a storage-level
change that object lock would prevent on a real bucket and exists only to prove that
signatures catch it.
"""

from dataclasses import dataclass
from datetime import UTC, datetime
from itertools import count

from mediguard_api.anchoring.store import (
    LockRefused,
    ObjectExists,
    StoredVersion,
    StoreError,
)


@dataclass
class Version:
    version_id: str
    body: bytes
    retain_until: datetime | None
    delete_marker: bool = False


class FakeLockedBucket:
    def __init__(self, clock=lambda: datetime.now(UTC)) -> None:
        self.objects: dict[str, list[Version]] = {}  # oldest first
        self.down = False
        self._ids = count(1)
        self._clock = clock

    def _check(self) -> None:
        if self.down:
            raise StoreError("Anchor store is unreachable")

    def put_once(self, key: str, body: bytes, retain_until: datetime) -> str:
        self._check()
        if self.objects.get(key):
            raise ObjectExists("Anchor key already exists")
        return self._add(key, body, retain_until)

    def _add(self, key: str, body: bytes, retain_until: datetime | None) -> str:
        version = f"v{next(self._ids):06d}"
        self.objects.setdefault(key, []).append(Version(version, body, retain_until))
        return version

    def privileged_overwrite(self, key: str, body: bytes) -> str:
        return self._add(key, body, None)

    def tamper_original(self, key: str, body: bytes) -> None:
        self.objects[key][0].body = body

    def get(self, key: str, version_id: str | None = None) -> bytes:
        self._check()
        versions = self.objects.get(key, [])
        for version in reversed(versions):
            if version_id is None or version.version_id == version_id:
                return version.body
        raise StoreError("Anchor object is not available")

    def list_versions(self, prefix: str) -> list[StoredVersion]:
        self._check()
        found = []
        for key in sorted(self.objects):
            if not key.startswith(prefix):
                continue
            versions = self.objects[key]
            for position, version in enumerate(reversed(versions)):
                found.append(
                    StoredVersion(key, version.version_id, position == 0, version.delete_marker)
                )
        return found

    def delete_version(self, key: str, version_id: str) -> None:
        self._check()
        for version in self.objects.get(key, []):
            if version.version_id == version_id:
                if version.retain_until and version.retain_until > self._clock():
                    raise LockRefused("Object lock refused the delete")
                self.objects[key].remove(version)
                return
        raise StoreError("Anchor delete failed")

    def remove_for_test(self, key: str) -> None:
        """Simulates the object being absent (never possible while locked on a real bucket)."""
        self.objects.pop(key, None)
