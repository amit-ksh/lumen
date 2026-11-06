from uuid import uuid4

import pytest
from mediguard_api.auth.proofs import SessionProofs
from mediguard_api.investigations.workflow_schemas import AddNote, CreateManual, SetStatus
from pydantic import ValidationError


def test_notes_normalize_before_bounds_and_hashes_are_separate_from_credentials():
    operation = uuid4()
    first = AddNote(operation_id=operation, expected_version=1, body=" e\u0301 ")
    second = AddNote(operation_id=operation, expected_version=1, body="é")
    assert first.model_dump_json() == second.model_dump_json()
    proofs = SessionProofs("fictional-workflow-contract-proof-" * 2)
    raw = first.model_dump_json().encode()
    assert len(proofs.investigation_intent(raw)) == 64
    assert proofs.investigation_intent(raw) != proofs.cursor_signature(raw)
    assert proofs.locate(proofs.investigation_intent(raw)) is None
    with pytest.raises(ValueError, match="intent_bounds"):
        proofs.investigation_intent(b"x" * 65537)


@pytest.mark.parametrize("body", ["", " ", "x" * 4001, "क़" * 4000, "\0", "\ud800"])
def test_unsafe_or_oversized_note_text_is_rejected_without_echo(body):
    with pytest.raises(ValidationError) as error:
        AddNote(operation_id=uuid4(), expected_version=1, body=body)
    assert "input_value" not in str(error.value)


@pytest.mark.parametrize("value", [True, "1", 1.0, 0, 2**31 - 1])
def test_human_versions_are_strict_and_reserve_increment_space(value):
    with pytest.raises(ValidationError):
        SetStatus(
            operation_id=uuid4(),
            expected_version=value,
            status="resolved",
            rationale="Synthetic human resolution",
        )


def test_manual_creation_does_not_accept_tenant_severity_or_actor_authority():
    for field, value in [
        ("tenant_id", str(uuid4())),
        ("severity_max", "critical"),
        ("actor_id", str(uuid4())),
    ]:
        with pytest.raises(ValidationError):
            CreateManual.model_validate(
                {
                    "operation_id": str(uuid4()),
                    "title": "Synthetic case",
                    "summary": "Synthetic human investigation",
                    field: value,
                }
            )
