import pytest
from mediguard_api.sources.schemas import SourceRegister
from mediguard_contracts.fixture_catalog import approved_fixtures
from pydantic import ValidationError


@pytest.mark.parametrize("version", [True, 1.0, "1", 2, None])
def test_source_wire_version_is_exact_integer_one(version) -> None:
    item = approved_fixtures()[0]
    with pytest.raises(ValidationError):
        SourceRegister.model_validate(
            {
                "mode": "fixture",
                "fixture_id": item.fixture_id,
                "manifest_sha256": item.manifest_sha256,
                "content_sha256": item.content_sha256,
                "schema_version": version,
            }
        )
