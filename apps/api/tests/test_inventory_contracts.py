from datetime import UTC, datetime

import pytest
from mediguard_api.inventory.schemas import (
    DeviceCreate,
    DevicePatch,
    MappingCreate,
    MappingPublish,
    SegmentCreate,
)
from pydantic import ValidationError


@pytest.mark.parametrize(
    "changes",
    [
        {"profile": "process_monitor"},
        {"asset_tag": "bad tag"},
        {"name": "   "},
        {"name": "untrusted\nlabel"},
        {"name": "\ud800"},
        {"tenant_id": "untrusted-sentinel"},
        {"description": "x" * 501},
    ],
)
def test_inventory_device_contract_rejects_invalid_fields(changes: dict) -> None:
    payload = {
        "asset_tag": "DEV-PM-01",
        "name": "Fictional profile",
        "profile": "patient_monitor",
        **changes,
    }
    with pytest.raises(ValidationError):
        DeviceCreate.model_validate(payload)


@pytest.mark.parametrize(
    "changes",
    [
        {"version": True},
        {"version": "1"},
        {"version": 0},
        {"name": None},
        {"version": 2**31 - 1},
        {"asset_tag": "OTHER-01"},
    ],
)
def test_inventory_patch_requires_version_and_known_nonnull_fields(changes: dict) -> None:
    with pytest.raises(ValidationError):
        DevicePatch.model_validate({"version": 1, "name": "Fictional changed", **changes})


@pytest.mark.parametrize(
    "changes",
    [
        {"address": "192.0.2.10/24"},
        {"address": 1234},
        {"address": "fe80::1%eth0"},
        {"address": "hostname.test"},
        {"effective_from": "2026-11-05T12:00:00"},
        {"effective_from": 1234},
        {"effective_until": "2026-11-05T12:00:00Z"},
        {"rationale": "   short "},
        {"identity_confidence": "certain"},
        {"sensor_id": "untrusted-sentinel"},
    ],
)
def test_mapping_contract_rejects_invalid_identity_time_or_overrides(changes: dict) -> None:
    from uuid import uuid4

    with pytest.raises(ValidationError):
        MappingCreate.model_validate(
            {
                "device_id": str(uuid4()),
                "capture_segment_id": str(uuid4()),
                "address": "192.0.2.10",
                "identity_confidence": "high",
                "effective_from": "2026-11-05T12:00:00Z",
                "rationale": "Fictional lab mapping",
                **changes,
            }
        )


def test_readable_untrusted_names_remain_data_and_timestamps_normalize() -> None:
    from uuid import uuid4

    name = "<img src=x onerror=alert(1)>"
    assert (
        SegmentCreate(slug="lab-a", name=name, capture_scope="Synthetic fixtures only").name == name
    )
    mapping = MappingCreate(
        device_id=uuid4(),
        capture_segment_id=uuid4(),
        address="2001:db8::10",
        identity_confidence="low",
        effective_from="2026-11-05T17:30:00+05:30",
        rationale="Fictional IPv6 mapping",
    )
    assert mapping.effective_from == datetime(2026, 11, 5, 12, tzinfo=UTC)


@pytest.mark.parametrize("model", [MappingCreate, MappingPublish])
@pytest.mark.parametrize("start", [{}, {"effective_from": None}])
def test_mapping_immediate_start_remains_unresolved_until_domain_server_time(model, start):
    from uuid import uuid4

    payload = {
        "address": "2001:db8::10",
        "identity_confidence": "medium",
        "rationale": "Reviewed fictional immediate approval",
        **start,
    }
    if model is MappingCreate:
        payload.update(device_id=uuid4(), capture_segment_id=uuid4())
    else:
        payload.update(version=1, state="active")
    value = model.model_validate(payload)
    assert value.effective_from is None
