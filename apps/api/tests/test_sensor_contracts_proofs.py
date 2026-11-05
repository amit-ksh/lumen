import base64
import secrets
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from mediguard_api.sensors.models import Sensor
from mediguard_api.sensors.proofs import SensorLocator, SensorProofs
from mediguard_api.sensors.schemas import CredentialChange, HeartbeatRequest, SensorCreate
from mediguard_api.sensors.service import contact_health
from pydantic import ValidationError


def test_sensor_proofs_bind_all_locators_and_separate_key_storage_and_rate_domains() -> None:
    key = secrets.token_hex(32)
    proofs = SensorProofs(key)
    tenant, sensor, credential = uuid4(), uuid4(), uuid4()
    token = proofs.issue(tenant, sensor, credential)
    assert len(token) == 155 and proofs.locate(token) == SensorLocator(tenant, sensor, credential)
    assert proofs.issue(tenant, sensor, credential) != token
    raw = bytearray(base64.urlsafe_b64decode(token[5:] + "=="))
    for offset in [0, 16, 32, 48, 80]:
        changed = raw.copy()
        changed[offset] ^= 1
        assert (
            proofs.locate("mgs1." + base64.urlsafe_b64encode(changed).decode().rstrip("=")) is None
        )
    other = SensorProofs(secrets.token_hex(32))
    assert other.locate(token) is None
    assert proofs.key_id == SensorProofs(key).key_id and proofs.key_id != other.key_id
    assert len({proofs.key_id, proofs.stored_hash(token), proofs.budget_key(token)}) == 3
    for malformed in [
        "",
        "mgs1." + "x" * 151,
        "mgs1." + "é" * 150,
        token + "==",
        "v1." + token[5:],
    ]:
        assert proofs.locate(malformed) is None


@pytest.mark.parametrize(
    "changes",
    [
        {"tenant_id": str(uuid4())},
        {"sensor_id": str(uuid4())},
        {"received_at": "2026-01-01T00:00:00Z"},
        {"payload": "untrusted-sentinel"},
        {"capture_drops": True},
        {"capture_drops": -1},
        {"capture_drops": 2**63},
        {"pending_records": 1_000_001},
        {"forwarder_version": "<untrusted>"},
        {"zeek_version": "x" * 33},
        {"reported_capture_state": "verified_safe"},
        {"schema_version": True},
        {"schema_version": "1"},
        {"schema_version": 2},
    ],
)
def test_heartbeat_contract_rejects_authority_and_unbounded_or_ambiguous_fields(
    changes: dict,
) -> None:
    with pytest.raises(ValidationError):
        HeartbeatRequest.model_validate({"heartbeat_id": str(uuid4()), **changes})


@pytest.mark.parametrize(
    "changes",
    [
        {"slug": "bad slug"},
        {"name": "  "},
        {"capture_mode": "qnx_agent"},
        {"sensor_interface": "bad\ninterface"},
        {"tenant_id": str(uuid4())},
    ],
)
def test_registry_contract_rejects_unsupported_capture_or_authority(changes: dict) -> None:
    with pytest.raises(ValidationError):
        SensorCreate.model_validate(
            {
                "slug": "fixture-a",
                "name": "Fictional",
                "capture_segment_id": str(uuid4()),
                **changes,
            }
        )


def test_credential_change_requires_version_and_bounded_rationale() -> None:
    for payload in [
        {"version": True, "rationale": "Synthetic token rotation"},
        {"version": 1, "rationale": "short"},
        {"version": 1, "rationale": "x" * 501},
    ]:
        with pytest.raises(ValidationError):
            CredentialChange.model_validate(payload)


@pytest.mark.parametrize(
    "seen,age,state,reason",
    [
        (False, -1, "unknown", "server_clock_uncertain"),
        (False, 0, "unknown", "awaiting_first_heartbeat"),
        (False, 180, "unknown", "awaiting_first_heartbeat"),
        (False, 180.000001, "stale", "never_seen_overdue"),
        (True, -1, "unknown", "server_clock_uncertain"),
        (True, 0, "recent", "recent_contact"),
        (True, 180, "recent", "recent_contact"),
        (True, 180.000001, "stale", "heartbeat_overdue"),
    ],
)
def test_contact_health_exact_grace_stale_and_clock_boundaries(
    seen: bool, age: float, state: str, reason: str
) -> None:
    anchor = datetime(2026, 11, 5, 12, tzinfo=UTC)
    sensor = Sensor(created_at=anchor, last_seen_at=anchor if seen else None)
    result = contact_health(sensor, anchor + timedelta(seconds=age))
    assert result.state == state and result.reason == reason
    assert result.heartbeat_age_seconds == (age if seen and age >= 0 else None)
