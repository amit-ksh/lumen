import hashlib
import hmac

import pytest
from mediguard_api.auth.proofs import SessionProofs

KEY = "fictional-evidence-purpose-fixture-" * 2


def test_evidence_reference_uses_its_exact_separate_bounded_hmac_purpose():
    proofs = SessionProofs(KEY)
    payload = b"fictional-local-evidence-context"
    expected = hmac.digest(KEY.encode(), b"ai-evidence-ref-v1\0" + payload, hashlib.sha256).hex()
    assert proofs.evidence_reference(payload) == expected
    assert proofs.evidence_reference(payload) == proofs.evidence_reference(payload)
    assert len(expected) == 64
    assert expected not in {
        proofs.cursor_signature(payload),
        proofs.investigation_intent(payload),
        proofs.budget_key(payload.decode()),
        proofs.stored_hash(payload.decode()),
    }
    assert SessionProofs(KEY + "changed").evidence_reference(payload) != expected


@pytest.mark.parametrize("payload", [b"", b"x" * 1025, "text", None, bytearray(b"x")])
def test_evidence_reference_rejects_empty_oversized_and_mutable_or_untyped_content(payload):
    with pytest.raises(ValueError):
        SessionProofs(KEY).evidence_reference(payload)


@pytest.mark.parametrize("payload", [b"x", b"x" * 1024])
def test_exact_evidence_purpose_payload_bounds_are_supported(payload):
    assert len(SessionProofs(KEY).evidence_reference(payload)) == 64
