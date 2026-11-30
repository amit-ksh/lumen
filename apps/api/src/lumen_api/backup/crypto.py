"""Authenticated encryption for the logical archive (AES-256-GCM, HKDF-SHA256).

The key material is an F8-resolved secret; the data key is derived per archive from a random
salt, and the backup id is authenticated as associated data. Nothing here logs or returns a
secret; failures carry fixed codes only.
"""

import hashlib
import json
import os
import struct
from dataclasses import dataclass
from typing import Any

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

MAGIC = b"MGBK1\x00"
SALT_BYTES, NONCE_BYTES = 16, 12
MAX_META_BYTES = 4 * 1024 * 1024
MAX_RECORD_BYTES = 16 * 1024 * 1024
MIN_SECRET_CHARS = 16


class BackupError(Exception):
    """A backup or drill step failed; `code` is fixed and safe to print."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


def _derive(secret: str, salt: bytes, info: bytes) -> bytes:
    if len(secret.strip()) < MIN_SECRET_CHARS:
        raise BackupError("backup_key_too_short")
    return HKDF(algorithm=hashes.SHA256(), length=32, salt=salt, info=info).derive(
        secret.encode("utf-8")
    )


def key_fingerprint(secret: str) -> str:
    """A short public identifier of the key; it reveals nothing usable about it."""
    return hashlib.sha256(_derive(secret, b"mediguard-key-id", b"fingerprint")).hexdigest()[:16]


@dataclass(frozen=True)
class Bundle:
    meta: dict[str, Any]
    record: bytes
    dump: bytes


def pack(meta: dict[str, Any], record: bytes, dump: bytes) -> bytes:
    encoded = json.dumps(meta, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return b"".join(
        (
            MAGIC,
            struct.pack(">I", len(encoded)),
            encoded,
            struct.pack(">I", len(record)),
            record,
            dump,
        )
    )


def unpack(data: bytes) -> Bundle:
    try:
        if not data.startswith(MAGIC):
            raise BackupError("archive_format_invalid")
        cursor = len(MAGIC)
        (meta_length,) = struct.unpack_from(">I", data, cursor)
        cursor += 4
        if meta_length > MAX_META_BYTES:
            raise BackupError("archive_format_invalid")
        meta = json.loads(data[cursor : cursor + meta_length])
        cursor += meta_length
        (record_length,) = struct.unpack_from(">I", data, cursor)
        cursor += 4
        if record_length > MAX_RECORD_BYTES or not isinstance(meta, dict):
            raise BackupError("archive_format_invalid")
        record = data[cursor : cursor + record_length]
        dump = data[cursor + record_length :]
    except (struct.error, ValueError):
        raise BackupError("archive_format_invalid") from None
    if len(record) != record_length or not dump:
        raise BackupError("archive_format_invalid")
    return Bundle(meta, record, dump)


def seal(secret: str, backup_id: str, plaintext: bytes) -> bytes:
    salt, nonce = os.urandom(SALT_BYTES), os.urandom(NONCE_BYTES)
    key = _derive(secret, salt, b"mediguard-backup-v1")
    return salt + nonce + AESGCM(key).encrypt(nonce, plaintext, backup_id.encode("ascii"))


def open_sealed(secret: str, backup_id: str, blob: bytes) -> bytes:
    if len(blob) < SALT_BYTES + NONCE_BYTES + 16:
        raise BackupError("archive_format_invalid")
    salt = blob[:SALT_BYTES]
    nonce = blob[SALT_BYTES : SALT_BYTES + NONCE_BYTES]
    key = _derive(secret, salt, b"mediguard-backup-v1")
    try:
        return AESGCM(key).decrypt(
            nonce, blob[SALT_BYTES + NONCE_BYTES :], backup_id.encode("ascii")
        )
    except InvalidTag:
        raise BackupError("decryption_refused") from None
