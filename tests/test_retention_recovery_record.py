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
    payload = valid_record().model_dump(mode="json")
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
