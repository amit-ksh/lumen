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


@pytest.mark.parametrize(
    "case",
    ["valid", "missing", "unsupported_legacy", "excess_erasure", "excess_receipt", "boolean"],
)
def test_version_three_requires_exact_credential_field_group(case):
    payload = json.loads(valid_record().canonical_bytes())
    payload["version"] = 3
    entry = payload["tenants"][0]
    entry.update(
        audit_hashes=DIGEST * 3,
        session_receipt_count=1,
        session_receipt_sha256=DIGEST,
        credential_receipt_count=1,
        credential_erasure_count=100,
        credential_sha256=DIGEST,
    )
    if case == "missing":
        entry.pop("credential_erasure_count")
    elif case == "unsupported_legacy":
        payload["version"] = 2
    elif case == "excess_erasure":
        entry["credential_erasure_count"] = 101
    elif case == "excess_receipt":
        entry["credential_receipt_count"] = 2
    elif case == "boolean":
        entry["credential_erasure_count"] = False
    data = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("ascii")
    digest = sha256(data).hexdigest()
    if case == "valid":
        record = read_record(data, digest)
        assert record.version == 3 and record.tenants[0].credential_erasure_count == 100
        assert record.canonical_bytes() == data
    else:
        with pytest.raises(RecoveryBlocked, match="invalid_recovery_record"):
            read_record(data, digest)


@pytest.mark.parametrize(
    "case",
    ["valid", "missing_digest", "legacy_with_heartbeat", "excess_rows", "excess_runs", "boolean"],
)
def test_v4_binds_heartbeat_receipt_counts_and_digest(case):
    payload = json.loads(valid_record().canonical_bytes())
    payload["version"] = 4
    entry = payload["tenants"][0]
    entry.update(
        audit_hashes=DIGEST * 4,
        session_receipt_count=1,
        session_receipt_sha256=DIGEST,
        credential_receipt_count=1,
        credential_erasure_count=100,
        credential_sha256=DIGEST,
        heartbeat_receipt_count=1,
        heartbeat_erasure_count=100,
        heartbeat_sha256=DIGEST,
    )
    if case == "missing_digest":
        entry.pop("heartbeat_sha256")
    elif case == "legacy_with_heartbeat":
        payload["version"] = 3
    elif case == "excess_rows":
        entry["heartbeat_erasure_count"] = 101
    elif case == "excess_runs":
        entry["heartbeat_receipt_count"] = 2
    elif case == "boolean":
        entry["heartbeat_erasure_count"] = False
    data = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("ascii")
    digest = sha256(data).hexdigest()
    if case == "valid":
        parsed = read_record(data, digest)
        assert parsed.version == 4 and parsed.tenants[0].heartbeat_erasure_count == 100
        assert parsed.canonical_bytes() == data
    else:
        with pytest.raises(RecoveryBlocked, match="invalid_recovery_record"):
            read_record(data, digest)


@pytest.mark.parametrize("case", ["valid", "missing_digest", "missing_heartbeat", "v4", "too_many"])
def test_v5_requires_exact_saved_filter_fields_and_preserves_older_versions(case):
    payload = json.loads(valid_record().canonical_bytes())
    payload["version"] = 5
    entry = payload["tenants"][0]
    entry.update(
        audit_hashes=DIGEST * 2,
        session_receipt_count=0,
        session_receipt_sha256=DIGEST,
        credential_receipt_count=0,
        credential_erasure_count=0,
        credential_sha256=DIGEST,
        heartbeat_receipt_count=0,
        heartbeat_erasure_count=0,
        heartbeat_sha256=DIGEST,
        saved_filter_receipt_count=1,
        saved_filter_erasure_count=100,
        saved_filter_sha256=DIGEST,
    )
    if case == "missing_digest":
        entry.pop("saved_filter_sha256")
    elif case == "missing_heartbeat":
        for key in ("heartbeat_receipt_count", "heartbeat_erasure_count", "heartbeat_sha256"):
            entry.pop(key)
    elif case == "v4":
        payload["version"] = 4
    elif case == "too_many":
        entry["saved_filter_erasure_count"] = 101
    data = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("ascii")
    digest = sha256(data).hexdigest()
    if case == "valid":
        parsed = read_record(data, digest)
        assert parsed.version == 5 and parsed.tenants[0].saved_filter_erasure_count == 100
        assert parsed.canonical_bytes() == data
    else:
        with pytest.raises(RecoveryBlocked, match="invalid_recovery_record"):
            read_record(data, digest)


@pytest.mark.parametrize("version", [6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16])
@pytest.mark.parametrize(
    "case", ["valid", "missing_count", "missing_digest", "old_version", "too_many", "boolean"]
)
def test_investigation_and_evidence_formats_require_bounded_coverage(version, case):
    payload = json.loads(valid_record().canonical_bytes())
    payload["version"] = version
    entry = payload["tenants"][0]
    entry.update(
        audit_hashes=DIGEST * version,
        session_receipt_count=0,
        session_receipt_sha256=DIGEST,
        credential_receipt_count=0,
        credential_erasure_count=0,
        credential_sha256=DIGEST,
        heartbeat_receipt_count=0,
        heartbeat_erasure_count=0,
        heartbeat_sha256=DIGEST,
        saved_filter_receipt_count=0,
        saved_filter_erasure_count=0,
        saved_filter_sha256=DIGEST,
        investigation_hold_count=1,
        investigation_hold_sha256=DIGEST,
    )
    field = "investigation_hold"
    if version >= 7:
        field = "investigation_retirement"
        entry.update(investigation_retirement_count=1, investigation_retirement_sha256=DIGEST)
    if version >= 9:
        field = "positive_expiry"
        entry.update(positive_expiry_count=1, positive_expiry_sha256=DIGEST)
    if version >= 10:
        field = "positive_erasure"
        entry.update(positive_erasure_count=1, positive_erasure_sha256=DIGEST)
    if version >= 11:
        field = "positive_progress"
        entry.update(positive_progress_count=1, positive_progress_sha256=DIGEST)
    if version >= 12:
        field = "configuration_approval"
        entry.update(configuration_approval_count=1, configuration_approval_sha256=DIGEST)
    if version >= 13:
        field = "configuration_erasure"
        entry.update(configuration_erasure_count=1, configuration_erasure_sha256=DIGEST)
    if version >= 14:
        field = "identity_approval"
        entry.update(identity_approval_count=1, identity_approval_sha256=DIGEST)
    if version >= 15:
        field = "device_erasure"
        entry.update(device_erasure_count=1, device_erasure_sha256=DIGEST)
    if version >= 16:
        field = "audit_epoch_seal"
        entry.update(audit_epoch_seal_count=1, audit_epoch_seal_sha256=DIGEST)
    if case == "missing_count":
        entry.pop(field + "_count")
    elif case == "missing_digest":
        entry.pop(field + "_sha256")
    elif case == "old_version":
        payload["version"] = 6 if version == 8 else version - 1
    elif case == "too_many":
        entry[field + "_count"] = 2 if version in (10, 11, 13, 15, 16) else version
    elif case == "boolean":
        entry[field + "_count"] = True
    data = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("ascii")
    digest = sha256(data).hexdigest()
    if case == "valid":
        parsed = read_record(data, digest)
        assert parsed.version == version and getattr(parsed.tenants[0], field + "_count") == 1
        assert parsed.canonical_bytes() == data
    else:
        with pytest.raises(RecoveryBlocked, match="invalid_recovery_record"):
            read_record(data, digest)
