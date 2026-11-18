import json
from hashlib import sha256
from uuid import UUID

import pytest
from mediguard_api.retention.recovery_record import (
    RECORD_BYTE_LIMIT,
    RecoveryBlocked,
    RecoveryRecord,
    TenantRecord,
    read_record,
)

TENANT = UUID(int=1)
DIGEST = "a" * 64


def valid_record():
    return RecoveryRecord(
        version=1,
        tenants=(
            TenantRecord(
                tenant_id=TENANT,
                audit_hashes=DIGEST,
                fence_count=1,
                binding_sha256=DIGEST,
            ),
        ),
    )


def test_record_roundtrip_binds_exact_bytes_to_supplied_fingerprint():
    record = valid_record()
    data = record.canonical_bytes()
    digest = sha256(data).hexdigest()
    assert read_record(data, digest) == record
    with pytest.raises(RecoveryBlocked, match="recovery_record_digest_mismatch"):
        read_record(data + b" ", digest)
    with pytest.raises(RecoveryBlocked, match="trusted_recovery_digest_required"):
        read_record(data, "untrusted")
    with pytest.raises(RecoveryBlocked, match="recovery_record_limit"):
        read_record(b"x" * (RECORD_BYTE_LIMIT + 1), digest)


@pytest.mark.parametrize("case", ["duplicate", "unknown", "partial_hash", "unordered", "version"])
def test_record_rejects_noncanonical_or_invalid_scope_even_with_matching_digest(case):
    payload = json.loads(valid_record().canonical_bytes())
    if case == "duplicate":
        data = valid_record().canonical_bytes().replace(b'"version":1', b'"version":1,"version":1')
    else:
        if case == "unknown":
            payload["extra"] = True
        elif case == "partial_hash":
            payload["tenants"][0]["audit_hashes"] = DIGEST + "b"
        elif case == "unordered":
            prior = {**payload["tenants"][0], "tenant_id": str(UUID(int=2))}
            payload["tenants"].insert(0, prior)
        else:
            payload["version"] = 2
        data = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("ascii")
    with pytest.raises(RecoveryBlocked, match="invalid_recovery_record"):
        read_record(data, sha256(data).hexdigest())


def test_version_two_round_trip_requires_bounded_receipts_for_every_tenant():
    payload = json.loads(valid_record().canonical_bytes())
    payload["version"] = 2
    tenant = payload["tenants"][0]
    tenant.update(audit_hashes=DIGEST * 2, session_receipt_count=1, session_receipt_sha256=DIGEST)
    record = RecoveryRecord.model_validate_json(json.dumps(payload))
    data = record.canonical_bytes()
    assert read_record(data, sha256(data).hexdigest()) == record
    assert record.tenants[0].session_receipt_count == 1


@pytest.mark.parametrize(
    "case",
    ["missing_digest", "legacy_with_bindings", "excess_count", "boolean_count", "null_count"],
)
def test_receipt_fields_cannot_understate_or_downgrade_the_record(case):
    payload = json.loads(valid_record().canonical_bytes())
    payload["version"] = 2
    tenant = payload["tenants"][0]
    tenant.update(audit_hashes=DIGEST * 2, session_receipt_count=1, session_receipt_sha256=DIGEST)
    if case == "missing_digest":
        tenant.pop("session_receipt_sha256")
    elif case == "legacy_with_bindings":
        payload["version"] = 1
    elif case == "excess_count":
        tenant["session_receipt_count"] = 2
    elif case == "boolean_count":
        tenant["session_receipt_count"] = True
    else:
        tenant["session_receipt_count"] = None
    data = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("ascii")
    with pytest.raises(RecoveryBlocked, match="invalid_recovery_record"):
        read_record(data, sha256(data).hexdigest())
