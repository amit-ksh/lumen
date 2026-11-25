"""Keep device identity consent blocked by retained ambiguous evidence."""

from datetime import timedelta
from uuid import uuid4

import pytest

from tests.integration.auth_support import mutation_headers, signin
from tests.integration.sensor_support import SensorEnvironment
from tests.integration.test_event_snapshots import configuration
from tests.integration.test_identity_retention_binding import digest
from tests.integration.test_identity_retention_policy import DEVICE, patch_policy
from tests.integration.test_identity_retention_review import PATH
from tests.integration.test_ingestion import body, send
from tests.integration.test_investigation_reads import fetch
from tests.integration.test_source_sessions import register

pytestmark = pytest.mark.postgres


@pytest.mark.parametrize("candidate_count", [2, 101], ids=["recorded", "omitted_by_limit"])
def test_ambiguous_event_blocks_archived_device_identity_approval(
    sensor_env: SensorEnvironment, candidate_count: int
) -> None:
    env = sensor_env.auth
    registered = register(sensor_env)
    assert registered.status_code == 200
    source = registered.json()["source"]
    devices, _ = configuration(sensor_env, source, count=candidate_count, baseline="missing")
    accepted = send(sensor_env, body(source))
    assert accepted.status_code == 200
    (result,) = accepted.json()["results"]
    assert result["outcome"] == "accepted"
    evidence = fetch(env.client, f"/api/v1/events/{result['event_id']}")
    assert evidence["identity_status"] == "ambiguous" and evidence["device_id"] is None
    assert evidence["candidate_count_lower_bound"] == candidate_count
    recorded = {candidate["device_id"] for candidate in evidence["candidates"]}
    assert len(recorded) == min(candidate_count, 100)

    if candidate_count > len(recorded):
        assert evidence["candidates_truncated"]
        (device_id,) = {str(device) for device in devices} - recorded
    else:
        assert not evidence["candidates_truncated"]
        device_id = str(devices[0])
        assert device_id in recorded

    headers = mutation_headers(signin(env))
    assert patch_policy(env, headers, 0, **{DEVICE: 1}).status_code == 200
    archived = env.client.post(
        f"/api/v1/devices/{device_id}/archive",
        headers=headers,
        json={"version": 1, "rationale": "Archive fictional device with retained ambiguity"},
    )
    assert archived.status_code == 200, archived.text
    env.clock.now += timedelta(days=1)
    headers = mutation_headers(signin(env))
    path = f"{PATH}/device/{device_id}"
    review = fetch(env.client, path)
    assert review["state"] == "archived" and review["timing"]["status"] == "age_reached"

    operation = str(uuid4())
    consent = env.client.post(
        f"{path}/approval",
        headers=headers,
        json={
            "operation_id": operation,
            "confirm_approval": True,
            "policy_version": review["timing"]["policy_version"],
            "review_sha256": digest(review),
        },
    )
    assert consent.status_code == 409, consent.text
    assert consent.json()["error"]["code"] == "identity_not_eligible"
    assert "event_evidence" in review["retained_dependencies"]
    assert env.client.get(f"/api/v1/retention-identity-approvals/{operation}").status_code == 404
