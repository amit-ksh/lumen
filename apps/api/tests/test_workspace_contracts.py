"""Workspace provenance cannot invent approval or expose runtime configuration."""

from datetime import UTC, datetime
from uuid import uuid4

import pytest
from mediguard_api.workspace.schemas import (
    BoundaryFacts,
    ConfiguredWorkspace,
    InheritedWorkspace,
    WorkspaceContext,
    WorkspacePatch,
    WorkspaceResult,
)
from pydantic import TypeAdapter, ValidationError


def test_inherited_registration_preserves_actual_label_without_approval():
    tenant = uuid4()
    value = InheritedWorkspace(tenant_id=tenant, display_label=" Fictional registration ")
    assert value.display_label == " Fictional registration "
    assert value.version == 0 and value.updated_at is None and value.updated_by is None
    assert TypeAdapter(WorkspaceResult).validate_python(value.model_dump()) == value
    minimal = WorkspaceContext(tenant_id=tenant, display_label=value.display_label)
    assert set(minimal.model_dump()) == {"tenant_id", "display_label", "boundaries"}


@pytest.mark.parametrize(
    "changes",
    [
        {"version": 1},
        {"updated_by": uuid4()},
        {"updated_at": datetime.now(UTC)},
        {"origin": "administrator_override"},
        {"external_ai": True},
    ],
)
def test_inherited_provenance_cannot_claim_configuration_or_approval(changes):
    with pytest.raises(ValidationError):
        InheritedWorkspace.model_validate(
            {"tenant_id": uuid4(), "display_label": "Fictional", **changes}
        )


@pytest.mark.parametrize(
    "changes",
    [
        {"version": 0},
        {"version": True},
        {"version": 2**31},
        {"updated_by": None},
        {"updated_at": None},
        {"updated_at": datetime(2026, 11, 10)},
        {"origin": "tenant_registration"},
    ],
)
def test_configured_provenance_requires_real_bounded_approval(changes):
    with pytest.raises(ValidationError):
        ConfiguredWorkspace.model_validate(
            {
                "tenant_id": uuid4(),
                "display_label": "Fictional",
                "version": 1,
                "updated_by": uuid4(),
                "updated_at": datetime.now(UTC),
                **changes,
            }
        )


def test_serialized_defaults_are_required_and_boundary_facts_are_closed():
    for model in (BoundaryFacts, InheritedWorkspace, ConfiguredWorkspace, WorkspaceContext):
        schema = model.model_json_schema(mode="serialization")
        assert set(schema["required"]) == set(schema["properties"])
        assert schema["additionalProperties"] is False
    with pytest.raises(ValidationError):
        BoundaryFacts(external_ai="enabled")
    with pytest.raises(ValidationError):
        BoundaryFacts(api_key=str(uuid4()))


def test_reviewed_label_keeps_unicode_and_treats_markup_as_plain_data():
    label = " Fictional <script>文書</script> "
    for version in (0, 2**31 - 1):
        patch = WorkspacePatch(version=version, display_label=label)
        assert patch.display_label == label.strip()
        assert patch.version == version
    configured = ConfiguredWorkspace(
        tenant_id=uuid4(),
        display_label=label.strip(),
        version=2**31 - 1,
        updated_by=uuid4(),
        updated_at=datetime.now(UTC),
    )
    assert TypeAdapter(WorkspaceResult).validate_json(configured.model_dump_json()) == configured
