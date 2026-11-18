"""Retention requests cannot select authority, clocks or an arbitrary data scope."""

import secrets
from uuid import uuid4

import pytest
from mediguard_api.retention.schemas import RetentionPolicyPatch, RetentionRunRequest
from pydantic import ValidationError


@pytest.mark.parametrize("days", [None, 1, 3650])
def test_explicit_disabled_or_bounded_source_retention_is_supported(days):
    patch = RetentionPolicyPatch(
        version=0, completed_source_days=days, rationale="Reviewed synthetic source retention"
    )
    assert patch.completed_source_days == days and patch.version == 0


@pytest.mark.parametrize("days", [True, False, 0, -1, 3651, 1.5, "7", float("inf")])
def test_retention_duration_is_strict_and_cannot_mean_implicit_immediate_deletion(days):
    with pytest.raises(ValidationError):
        RetentionPolicyPatch(version=0, completed_source_days=days, rationale="Reviewed rationale")


@pytest.mark.parametrize("version", [True, -1, "0", 1.5, 2**31])
def test_policy_revision_is_an_exact_bounded_integer(version):
    with pytest.raises(ValidationError):
        RetentionPolicyPatch(
            version=version, completed_source_days=30, rationale="Reviewed rationale"
        )


@pytest.mark.parametrize(
    "rationale", ["short", "x" * 501, "line\nbreak", "line\u0085break", "\ud800" * 10]
)
def test_unbounded_or_unreadable_approval_text_is_rejected(rationale):
    with pytest.raises(ValidationError):
        RetentionPolicyPatch(version=0, completed_source_days=30, rationale=rationale)


@pytest.mark.parametrize(
    "field", ["tenant_id", "actor_id", "destination", "now", "table", "api_key"]
)
def test_policy_cannot_grant_authority_or_echo_rejected_values(field):
    canary = secrets.token_urlsafe(32)
    with pytest.raises(ValidationError) as error:
        RetentionPolicyPatch.model_validate(
            {
                "version": 0,
                "completed_source_days": 30,
                "rationale": "Reviewed rationale",
                field: canary,
            }
        )
    assert canary not in str(error.value)
    assert error.value.errors()[0]["type"] == "extra_forbidden"


def test_deletion_intent_requires_the_exact_policy_and_one_source_only():
    source, operation = uuid4(), uuid4()
    request = RetentionRunRequest(
        operation_id=operation, policy_version=1, source_session_id=source
    )
    assert request.source_session_id == source and request.operation_id == operation
    for changes in [
        {"policy_version": 0},
        {"policy_version": True},
        {"source_session_id": []},
        {"now": "caller clock"},
        {"cascade": True},
    ]:
        with pytest.raises(ValidationError):
            RetentionRunRequest.model_validate({**request.model_dump(), **changes})
