"""Signed update manifest: build, sign and verify (ADR-0058). Local lab; HA/fleet gated.

The envelope is `{"payload": {...}, "key_id": "...", "signature": "<base64>"}`; the signature is
Ed25519 over the canonical JSON of `payload`. Verification is offline and needs only the public
key. Every refusal is a fixed code that never echoes manifest or key content.
"""

import base64
import binascii
import hashlib
import json
import re
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)

KIND = "mediguard.appliance-update"
SCHEMA = 1
MAX_MANIFEST_BYTES = 1024 * 1024
MAX_ARTIFACTS = 64
MAX_ARTIFACT_BYTES = 8 * 1024 * 1024 * 1024
VERSION_RE = re.compile(r"^(0|[1-9][0-9]{0,5})\.(0|[1-9][0-9]{0,5})\.(0|[1-9][0-9]{0,5})$")
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
IMAGE_RE = re.compile(r"^[a-z0-9][a-z0-9./_-]{0,200}@sha256:[0-9a-f]{64}$")
NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
HEAD_RE = re.compile(r"^[0-9a-z_]{1,128}$")
LABEL = "local lab; HA/fleet gated"


class UpdateRefused(Exception):
    """The update was refused. The code is fixed and safe to print."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


def canonical(payload: Mapping[str, Any]) -> bytes:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode()


def parse_version(value: object) -> tuple[int, int, int]:
    if not isinstance(value, str) or not VERSION_RE.match(value):
        raise UpdateRefused("version_invalid")
    major, minor, patch = value.split(".")
    return int(major), int(minor), int(patch)


def key_id_of(public: Ed25519PublicKey) -> str:
    raw = public.public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    return hashlib.sha256(raw).hexdigest()[:16]


def private_from_secret(value: str) -> Ed25519PrivateKey:
    """The secret is the base64 of the 32-byte Ed25519 seed (an F8 reference target)."""
    try:
        return Ed25519PrivateKey.from_private_bytes(base64.b64decode(value.strip(), validate=True))
    except (binascii.Error, ValueError):
        raise UpdateRefused("signing_key_invalid") from None


def public_from_line(value: str) -> Ed25519PublicKey:
    for line in value.splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            try:
                return Ed25519PublicKey.from_public_bytes(base64.b64decode(line, validate=True))
            except (binascii.Error, ValueError):
                raise UpdateRefused("public_key_invalid") from None
    raise UpdateRefused("public_key_invalid")


def public_line(public: Ed25519PublicKey) -> str:
    raw = public.public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    return base64.b64encode(raw).decode()


def sha256_file(path: Path, limit: int = MAX_ARTIFACT_BYTES) -> tuple[str, int]:
    digest = hashlib.sha256()
    size = 0
    with path.open("rb") as handle:
        while chunk := handle.read(1024 * 1024):
            size += len(chunk)
            if size > limit:
                raise UpdateRefused("artifact_too_large")
            digest.update(chunk)
    return digest.hexdigest(), size


@dataclass(frozen=True)
class Artifact:
    file: str
    sha256: str
    size: int


@dataclass(frozen=True)
class Manifest:
    version: str
    min_previous_version: str
    migration_head: str
    release_notes_sha256: str
    release_notes_file: str
    artifacts: tuple[Artifact, ...]
    images: tuple[str, ...]
    key_id: str
    raw_payload: dict[str, Any]


def safe_file_name(value: object) -> str:
    if not isinstance(value, str) or not NAME_RE.match(value) or value in {".", ".."}:
        raise UpdateRefused("artifact_name_invalid")
    return value


def build_payload(
    *,
    version: str,
    min_previous_version: str,
    migration_head: str,
    bundle_dir: Path,
    artifact_files: list[str],
    release_notes_file: str,
    images: list[str],
) -> dict[str, Any]:
    parse_version(version)
    parse_version(min_previous_version)
    if not HEAD_RE.match(migration_head):
        raise UpdateRefused("migration_head_invalid")
    artifacts = []
    for name in artifact_files:
        safe_file_name(name)
        digest, size = sha256_file(bundle_dir / name)
        artifacts.append({"file": name, "sha256": digest, "size": size})
    notes_digest, _ = sha256_file(bundle_dir / safe_file_name(release_notes_file), 1024 * 1024)
    for image in images:
        if not IMAGE_RE.match(image):
            raise UpdateRefused("image_not_pinned_by_digest")
    return {
        "kind": KIND,
        "schema": SCHEMA,
        "version": version,
        "min_previous_version": min_previous_version,
        "migration_head": migration_head,
        "release_notes_file": release_notes_file,
        "release_notes_sha256": notes_digest,
        "artifacts": artifacts,
        "images": sorted(images),
        "label": LABEL,
    }


def sign_manifest(payload: Mapping[str, Any], private: Ed25519PrivateKey) -> dict[str, Any]:
    return {
        "payload": dict(payload),
        "key_id": key_id_of(private.public_key()),
        "signature": base64.b64encode(private.sign(canonical(payload))).decode(),
    }


def load_signed(raw: bytes, public: Ed25519PublicKey) -> Manifest:
    """Parse and verify the signature first; the payload is not trusted before that."""
    if len(raw) > MAX_MANIFEST_BYTES:
        raise UpdateRefused("manifest_too_large")
    try:
        envelope = json.loads(raw)
        payload = envelope["payload"]
        signature = base64.b64decode(envelope["signature"], validate=True)
        key_id = envelope["key_id"]
    except (ValueError, KeyError, TypeError, binascii.Error):
        raise UpdateRefused("manifest_malformed") from None
    if not isinstance(payload, dict) or key_id != key_id_of(public):
        raise UpdateRefused("signing_key_mismatch")
    try:
        public.verify(signature, canonical(payload))
    except InvalidSignature:
        raise UpdateRefused("signature_invalid") from None
    return _validate(payload, key_id)


def _validate(payload: dict[str, Any], key_id: str) -> Manifest:
    if payload.get("kind") != KIND or payload.get("schema") != SCHEMA:
        raise UpdateRefused("manifest_kind_invalid")
    parse_version(payload.get("version"))
    parse_version(payload.get("min_previous_version"))
    head = payload.get("migration_head")
    notes = payload.get("release_notes_sha256")
    items = payload.get("artifacts")
    images = payload.get("images")
    if not isinstance(head, str) or not HEAD_RE.match(head):
        raise UpdateRefused("migration_head_invalid")
    if not isinstance(notes, str) or not SHA256_RE.match(notes):
        raise UpdateRefused("release_notes_digest_invalid")
    if not isinstance(items, list) or not 1 <= len(items) <= MAX_ARTIFACTS:
        raise UpdateRefused("artifact_list_invalid")
    if not isinstance(images, list) or not all(
        isinstance(i, str) and IMAGE_RE.match(i) for i in images
    ):
        raise UpdateRefused("image_not_pinned_by_digest")
    artifacts = []
    seen: set[str] = set()
    for item in items:
        if not isinstance(item, dict):
            raise UpdateRefused("artifact_list_invalid")
        name = safe_file_name(item.get("file"))
        digest, size = item.get("sha256"), item.get("size")
        if (
            name in seen
            or not isinstance(digest, str)
            or not SHA256_RE.match(digest)
            or not isinstance(size, int)
            or isinstance(size, bool)
            or not 0 <= size <= MAX_ARTIFACT_BYTES
        ):
            raise UpdateRefused("artifact_list_invalid")
        seen.add(name)
        artifacts.append(Artifact(name, digest, size))
    return Manifest(
        version=payload["version"],
        min_previous_version=payload["min_previous_version"],
        migration_head=head,
        release_notes_sha256=notes,
        release_notes_file=safe_file_name(payload.get("release_notes_file")),
        artifacts=tuple(artifacts),
        images=tuple(images),
        key_id=key_id,
        raw_payload=payload,
    )


def verify_bundle(manifest: Manifest, bundle_dir: Path) -> None:
    """Every artifact and the release notes must match the signed digests exactly."""
    for artifact in manifest.artifacts:
        path = bundle_dir / artifact.file
        if not path.is_file() or path.is_symlink():
            raise UpdateRefused("artifact_missing")
        digest, size = sha256_file(path)
        if digest != artifact.sha256 or size != artifact.size:
            raise UpdateRefused("artifact_digest_mismatch")
    notes = bundle_dir / manifest.release_notes_file
    if not notes.is_file() or notes.is_symlink():
        raise UpdateRefused("release_notes_missing")
    if sha256_file(notes, MAX_MANIFEST_BYTES)[0] != manifest.release_notes_sha256:
        raise UpdateRefused("release_notes_digest_mismatch")
