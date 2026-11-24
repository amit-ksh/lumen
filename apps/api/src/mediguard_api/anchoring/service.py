"""Anchor documents, signing, anchoring and independent verification (ADR-0055).

Local lab only. An anchor is a signed statement about one tenant's audit-chain head, written
once to an object-lock bucket. Anchors form their own chain (`previous_anchor_sha256`), so a
missing, reordered or replaced anchor is visible from the bucket alone. Verification never
needs the database for signatures and continuity.
"""

import base64
import binascii
import hashlib
import json
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from mediguard_api.anchoring.models import AuditAnchor
from mediguard_api.anchoring.store import AnchorStore, ObjectExists, StoredVersion, StoreError
from mediguard_api.audit.models import AuditEvent, AuditHead
from mediguard_api.audit.service import ZERO_HASH, verify_chain
from mediguard_api.tenancy.repository import TenantScope

KIND = "mediguard.audit-anchor"
HEX64 = frozenset("0123456789abcdef")
MAX_ANCHORS = 5000


class AnchorRefused(Exception):
    """Anchoring did not happen. The code is fixed and safe to print."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


def object_key(tenant_id: UUID, index: int) -> str:
    return f"anchors/{tenant_id}/{index:08d}.json"


def prefix_for(tenant_id: UUID) -> str:
    return f"anchors/{tenant_id}/"


def canonical(payload: Mapping[str, Any]) -> bytes:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode()


def payload_sha256(payload: Mapping[str, Any]) -> str:
    return hashlib.sha256(canonical(payload)).hexdigest()


def key_id_of(public: Ed25519PublicKey) -> str:
    raw = public.public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    return hashlib.sha256(raw).hexdigest()[:16]


class AnchorSigner:
    def __init__(self, private: Ed25519PrivateKey) -> None:
        self._private = private
        self.public = private.public_key()
        self.key_id = key_id_of(self.public)

    def __repr__(self) -> str:
        return f"AnchorSigner(key_id={self.key_id})"

    @classmethod
    def from_secret(cls, value: str) -> "AnchorSigner":
        """The secret is the base64 of the 32-byte Ed25519 seed."""
        try:
            seed = base64.b64decode(value.strip(), validate=True)
            return cls(Ed25519PrivateKey.from_private_bytes(seed))
        except (binascii.Error, ValueError):
            raise AnchorRefused("signing_key_invalid") from None

    def sign(self, payload: Mapping[str, Any]) -> bytes:
        return self._private.sign(canonical(payload))


def parse_public_keys(text_value: str) -> dict[str, Ed25519PublicKey]:
    """One base64 raw Ed25519 public key per line; `#` comments allowed."""
    keys: dict[str, Ed25519PublicKey] = {}
    for line in text_value.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        try:
            public = Ed25519PublicKey.from_public_bytes(base64.b64decode(line, validate=True))
        except (binascii.Error, ValueError):
            raise AnchorRefused("public_key_invalid") from None
        keys[key_id_of(public)] = public
    if not keys:
        raise AnchorRefused("public_key_invalid")
    return keys


def public_key_line(public: Ed25519PublicKey) -> str:
    raw = public.public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    return base64.b64encode(raw).decode()


def _stamp(value: datetime) -> str:
    return value.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def build_envelope(
    signer: AnchorSigner,
    *,
    tenant_id: UUID,
    index: int,
    last_sequence: int,
    last_hash: str,
    previous_sha256: str,
    anchored_at: datetime,
    retain_until: datetime,
) -> tuple[dict[str, Any], bytes]:
    payload: dict[str, Any] = {
        "kind": KIND,
        "v": 1,
        "tenant_id": str(tenant_id),
        "anchor_index": index,
        "last_sequence": last_sequence,
        "last_hash": last_hash,
        "previous_anchor_sha256": previous_sha256,
        "anchored_at": _stamp(anchored_at),
        "retain_until": _stamp(retain_until),
        "key_id": signer.key_id,
        "custody": "local_lab_not_independent",
    }
    envelope = {"payload": payload, "signature": base64.b64encode(signer.sign(payload)).decode()}
    return payload, json.dumps(envelope, sort_keys=True, separators=(",", ":")).encode()


# ---- anchoring ---------------------------------------------------------------------------


@dataclass(frozen=True)
class AnchorResult:
    status: str  # "anchored", "unchanged" or "adopted"
    anchor_index: int
    last_sequence: int


def anchor_tenant(
    session: Session,
    scope: TenantScope,
    store: AnchorStore,
    signer: AnchorSigner,
    *,
    now: datetime,
    retention_days: int,
) -> AnchorResult:
    """Anchor the current head after a full chain check. Never writes audit events."""
    session.execute(
        text("SELECT pg_advisory_xact_lock(hashtextextended(:name, 0))"),
        {"name": f"audit-anchor:{scope.tenant_id}"},
    )
    result = verify_chain(session, scope)
    if not result.valid:
        raise AnchorRefused(f"chain_{result.failure_code or 'invalid'}")
    head = session.scalar(select(AuditHead).where(AuditHead.tenant_id == scope.tenant_id))
    if head is None or head.last_sequence < 1:
        raise AnchorRefused("nothing_to_anchor")
    latest = session.scalar(
        select(AuditAnchor)
        .where(AuditAnchor.tenant_id == scope.tenant_id)
        .order_by(AuditAnchor.anchor_index.desc())
        .limit(1)
    )
    if latest is not None:
        if head.last_sequence < latest.last_sequence:
            raise AnchorRefused("chain_truncated_behind_anchor")
        if head.last_sequence == latest.last_sequence:
            if head.last_hash != latest.last_hash:
                raise AnchorRefused("chain_differs_from_anchor")
            return AnchorResult("unchanged", latest.anchor_index, latest.last_sequence)
    index = 1 if latest is None else latest.anchor_index + 1
    previous = ZERO_HASH if latest is None else latest.payload_sha256
    retain_until = now + timedelta(days=retention_days)
    payload, body = build_envelope(
        signer,
        tenant_id=scope.tenant_id,
        index=index,
        last_sequence=head.last_sequence,
        last_hash=head.last_hash,
        previous_sha256=previous,
        anchored_at=now,
        retain_until=retain_until,
    )
    key = object_key(scope.tenant_id, index)
    status = "anchored"
    try:
        version = store.put_once(key, body, retain_until)
    except ObjectExists:
        # An earlier run wrote the object but its row was not recorded: adopt it only if it is
        # our own signed statement about this exact head.
        try:
            existing = store.get(key)
            version = next(v.version_id for v in store.list_versions(key) if v.is_latest)
        except (StoreError, StopIteration):
            raise AnchorRefused("anchor_store_unavailable") from None
        parsed = _parse_envelope(existing, {signer.key_id: signer.public}, scope.tenant_id)
        if (
            isinstance(parsed, str)
            or parsed.index != index
            or parsed.last_sequence != head.last_sequence
            or parsed.last_hash != head.last_hash
            or parsed.previous_sha256 != previous
        ):
            raise AnchorRefused("anchor_object_conflict") from None
        payload, status = parsed.payload, "adopted"
        retain_until = parsed.retain_until
        now = parsed.anchored_at
    except StoreError:
        raise AnchorRefused("anchor_store_unavailable") from None
    session.add(
        AuditAnchor(
            tenant_id=scope.tenant_id,
            anchor_index=index,
            last_sequence=head.last_sequence,
            last_hash=head.last_hash,
            previous_anchor_sha256=previous,
            payload_sha256=payload_sha256(payload),
            object_key=key,
            object_version=version,
            retain_until=retain_until,
            anchored_at=now,
            signature_key_id=signer.key_id,
        )
    )
    session.flush()
    return AnchorResult(status, index, head.last_sequence)


# ---- verification ------------------------------------------------------------------------


@dataclass(frozen=True)
class ParsedAnchor:
    key: str
    version_id: str
    payload: dict[str, Any]
    index: int
    last_sequence: int
    last_hash: str
    previous_sha256: str
    payload_sha256: str
    key_id: str
    anchored_at: datetime
    retain_until: datetime


@dataclass
class AnchorVerification:
    ok: bool = True
    findings: list[str] = field(default_factory=list)
    anchors_checked: int = 0
    latest_sequence: int | None = None
    db_checked: bool = False

    def fail(self, code: str) -> None:
        self.ok = False
        if code not in self.findings:
            self.findings.append(code)


def _is_hash(value: object) -> bool:
    return isinstance(value, str) and len(value) == 64 and set(value) <= HEX64


def _time(value: object) -> datetime | None:
    if not isinstance(value, str) or len(value) != 20 or not value.endswith("Z"):
        return None
    try:
        return datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC)
    except ValueError:
        return None


def _parse_envelope(
    body: bytes,
    keys: Mapping[str, Ed25519PublicKey],
    tenant_id: UUID,
    *,
    key: str = "",
    version_id: str = "",
) -> ParsedAnchor | str:
    """Returns a ParsedAnchor, or a finding code."""
    try:
        envelope = json.loads(body)
        payload = envelope["payload"]
        signature = base64.b64decode(envelope["signature"], validate=True)
        if set(envelope) != {"payload", "signature"} or not isinstance(payload, dict):
            return "anchor_malformed"
        index, sequence = payload["anchor_index"], payload["last_sequence"]
        anchored, retain = _time(payload["anchored_at"]), _time(payload["retain_until"])
        if (
            payload["kind"] != KIND
            or payload["v"] != 1
            or type(index) is not int
            or type(sequence) is not int
            or index < 1
            or sequence < 1
            or not _is_hash(payload["last_hash"])
            or not _is_hash(payload["previous_anchor_sha256"])
            or anchored is None
            or retain is None
            or not isinstance(payload["key_id"], str)
            or not isinstance(payload["tenant_id"], str)
        ):
            return "anchor_malformed"
    except (ValueError, KeyError, TypeError, binascii.Error):
        return "anchor_malformed"
    public = keys.get(payload["key_id"])
    if public is None:
        return "anchor_unknown_key"
    try:
        public.verify(signature, canonical(payload))
    except InvalidSignature:
        return "anchor_signature_invalid"
    if payload["tenant_id"] != str(tenant_id):
        return "anchor_wrong_tenant"
    return ParsedAnchor(
        key,
        version_id,
        payload,
        index,
        sequence,
        payload["last_hash"],
        payload["previous_anchor_sha256"],
        payload_sha256(payload),
        payload["key_id"],
        anchored,
        retain,
    )


def check_continuity(anchors: list[ParsedAnchor], result: AnchorVerification) -> None:
    previous_hash, previous_sequence = ZERO_HASH, 0
    for expected, anchor in enumerate(anchors, start=1):
        if anchor.index != expected:
            result.fail("anchor_missing")
            return
        if anchor.previous_sha256 != previous_hash:
            result.fail("anchor_chain_broken")
            return
        if anchor.last_sequence <= previous_sequence:
            result.fail("anchor_sequence_regressed")
            return
        previous_hash, previous_sequence = anchor.payload_sha256, anchor.last_sequence


def verify_bucket(
    store: AnchorStore, tenant_id: UUID, keys: Mapping[str, Ed25519PublicKey]
) -> tuple[AnchorVerification, list[ParsedAnchor]]:
    """Signatures and continuity from the bucket alone; no database."""
    result = AnchorVerification()
    try:
        listed = store.list_versions(prefix_for(tenant_id))
    except StoreError:
        result.fail("store_unavailable")
        return result, []
    by_key: dict[str, list[StoredVersion]] = {}
    for version in listed:
        by_key.setdefault(version.key, []).append(version)
    if len(by_key) > MAX_ANCHORS:
        result.fail("too_many_anchors")
        return result, []
    parsed: list[ParsedAnchor] = []
    for key in sorted(by_key):
        versions = by_key[key]
        if len(versions) != 1 or versions[0].delete_marker:
            # A second version is an overwrite attempt; the locked original is still read below.
            result.fail("anchor_overwrite_attempt")
        locked = [v for v in versions if not v.delete_marker]
        # The earliest version is the anchor of record; the listing is newest first.
        original = locked[-1] if locked else None
        if original is None:
            result.fail("anchor_missing")
            continue
        try:
            body = store.get(key, original.version_id)
        except StoreError:
            result.fail("anchor_unreadable")
            continue
        outcome = _parse_envelope(body, keys, tenant_id, key=key, version_id=original.version_id)
        if isinstance(outcome, str):
            result.fail(outcome)
            continue
        if key != object_key(tenant_id, outcome.index):
            result.fail("anchor_key_mismatch")
            continue
        parsed.append(outcome)
    parsed.sort(key=lambda anchor: anchor.index)
    result.anchors_checked = len(parsed)
    if parsed and result.ok:
        check_continuity(parsed, result)
    if parsed:
        result.latest_sequence = parsed[-1].last_sequence
    return result, parsed


def verify_against_database(
    session: Session,
    scope: TenantScope,
    anchors: list[ParsedAnchor],
    result: AnchorVerification,
) -> None:
    """Compare the database chain and its anchor rows with what the bucket holds."""
    result.db_checked = True
    chain = verify_chain(session, scope)
    if not chain.valid and chain.failure_code != "verification_limit":
        result.fail(f"chain_{chain.failure_code or 'invalid'}")
    head = session.scalar(select(AuditHead).where(AuditHead.tenant_id == scope.tenant_id))
    rows = list(
        session.scalars(
            select(AuditAnchor)
            .where(AuditAnchor.tenant_id == scope.tenant_id)
            .order_by(AuditAnchor.anchor_index)
        )
    )
    if anchors:
        newest = anchors[-1]
        if head is None or head.last_sequence < newest.last_sequence:
            result.fail("chain_truncated")
        hashes = {
            row[0]: row[1]
            for row in session.execute(
                select(AuditEvent.sequence, AuditEvent.entry_hash).where(
                    AuditEvent.tenant_id == scope.tenant_id,
                    AuditEvent.sequence.in_([a.last_sequence for a in anchors]),
                )
            )
        }
        for anchor in anchors:
            seen = hashes.get(anchor.last_sequence)
            if seen is not None and seen != anchor.last_hash:
                result.fail("history_rewritten")
            if (
                seen is None
                and head is not None
                and head.last_sequence >= anchor.last_sequence
                and "chain_truncated" not in result.findings
            ):
                result.fail("history_rewritten")
    bucket = {anchor.index: anchor for anchor in anchors}
    for row in rows:
        recorded = bucket.get(row.anchor_index)
        if recorded is None:
            result.fail("anchor_missing")
        elif (
            recorded.payload_sha256 != row.payload_sha256
            or recorded.last_hash != row.last_hash
            or recorded.last_sequence != row.last_sequence
            or recorded.key != row.object_key
        ):
            result.fail("anchor_row_mismatch")
    if len(bucket) > len(rows):
        # Anchors in the bucket that the database never recorded are reported, not trusted.
        result.fail("anchor_unrecorded")


def anchor_rows_status(
    session: Session, scope: TenantScope, head: AuditHead | None
) -> dict[str, object]:
    """Database-only anchor status for the API; does not read the bucket."""
    rows = session.scalar(
        select(AuditAnchor)
        .where(AuditAnchor.tenant_id == scope.tenant_id)
        .order_by(AuditAnchor.anchor_index.desc())
        .limit(1)
    )
    count = (
        session.scalar(
            text("SELECT count(*) FROM audit_anchors WHERE tenant_id = :t"),
            {"t": scope.tenant_id},
        )
        or 0
    )
    if rows is None:
        return {"state": "none", "anchor_count": 0}
    state = "current"
    behind = 0
    if head is None or head.last_sequence < rows.last_sequence:
        state = "truncated"
    else:
        seen = session.scalar(
            select(AuditEvent.entry_hash).where(
                AuditEvent.tenant_id == scope.tenant_id,
                AuditEvent.sequence == rows.last_sequence,
            )
        )
        if seen != rows.last_hash:
            state = "mismatch"
        elif head.last_sequence > rows.last_sequence:
            state, behind = "behind", head.last_sequence - rows.last_sequence
    return {
        "state": state,
        "anchor_count": int(count),
        "anchored_sequence": str(rows.last_sequence),
        "anchored_at": rows.anchored_at,
        "retain_until": rows.retain_until,
        "events_since_anchor": str(behind),
    }
