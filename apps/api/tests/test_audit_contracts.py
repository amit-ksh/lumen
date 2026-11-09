from datetime import UTC, datetime
from uuid import uuid4

import pytest
from mediguard_api.audit.schemas import (
    AuditEventView,
    AuditQuery,
    AuditVerification,
    VerificationQuery,
)
from pydantic import TypeAdapter, ValidationError


def result(**changes):
    return {
        "status": "verified",
        "failure_code": None,
        "tenant_id": uuid4(),
        "checked_at": datetime.now(UTC),
        "checked_count": 1,
        "max_entries": 10000,
        "head_sequence": "1",
        "head_hash": "0" * 64,
        "assurance": "local_chain_only",
        **changes,
    }


@pytest.mark.parametrize(
    "value", [True, None, -1, 0, 10001, "1.0", "1e3", "+1", " 1", "١", "9" * 6]
)
def test_verification_bounds_never_coerce_untrusted_values(value):
    with pytest.raises(ValidationError):
        VerificationQuery(max_entries=value)


def test_verification_limit_accepts_both_ends_and_is_closed():
    assert VerificationQuery(max_entries="1").max_entries == 1
    assert VerificationQuery(max_entries="10000").max_entries == 10000
    with pytest.raises(ValidationError):
        VerificationQuery(tenant_id=uuid4())
    with pytest.raises(ValidationError):
        AuditQuery(limit=True)
    with pytest.raises(ValidationError):
        AuditQuery(payload="untrusted")


@pytest.mark.parametrize(
    "changes",
    [
        {"status": "incomplete", "failure_code": None},
        {"status": "invalid", "failure_code": "verification_limit"},
        {"status": "verified", "failure_code": "hash_mismatch"},
        {"head_sequence": "2"},
        {"head_sequence": None},
        {"head_sequence": "01"},
        {"head_sequence": 1},
        {"head_sequence": str(2**63)},
        {"head_hash": None},
        {"checked_count": 10001},
        {"checked_count": 2, "max_entries": 1},
        {"assurance": "tamper_proof"},
        {"payload": "untrusted"},
    ],
)
def test_verification_variants_reject_inconsistent_assurance_or_results(changes):
    with pytest.raises(ValidationError):
        TypeAdapter(AuditVerification).validate_python(result(**changes))


def test_valid_invalid_and_limited_variants_and_empty_chain_remain_distinct():
    adapter = TypeAdapter(AuditVerification)
    assert adapter.validate_python(result()).status == "verified"
    assert adapter.validate_python(result(head_sequence="0", checked_count=0)).status == "verified"
    invalid = result(status="invalid", failure_code="hash_mismatch", checked_count=0)
    assert adapter.validate_python(invalid).status == "invalid"
    limited = result(
        status="incomplete",
        failure_code="verification_limit",
        head_sequence=str(2**63 - 1),
        checked_count=0,
    )
    assert adapter.validate_python(limited).head_sequence == str(2**63 - 1)
    with pytest.raises(ValidationError):
        adapter.validate_python({**limited, "head_sequence": "10000"})


@pytest.mark.parametrize("sequence", [0, True, "0", "01", "-1", "1e3", "١", str(2**63)])
def test_event_sequences_reject_rounded_or_noncanonical_positions(sequence):
    with pytest.raises(ValidationError):
        AuditEventView.model_validate(
            {
                "id": uuid4(),
                "tenant_id": uuid4(),
                "sequence": sequence,
                "encoding_version": 1,
                "actor_type": "system",
                "actor_id": None,
                "action": "tenant.created",
                "resource_type": "tenant",
                "resource_id": uuid4(),
                "occurred_at": datetime.now(UTC),
                "request_id": uuid4(),
                "metadata": {},
                "previous_hash": "0" * 64,
                "entry_hash": "a" * 64,
            }
        )
