"""Exercise separate identity retention periods through the administrator API."""

from datetime import datetime, timedelta

import pytest
from alembic import command
from mediguard_api.db import MIGRATION_HEAD
from sqlalchemy import text

from tests.conftest import migration_config
from tests.integration.auth_support import mutation_headers, signin
from tests.integration.test_detection_worker import drain
from tests.integration.test_identity_retention_review import PATH
from tests.integration.test_investigation_reads import fetch
from tests.integration.test_retention_api import POLICY
from tests.integration.test_source_completion import complete, ready

pytestmark = pytest.mark.postgres
PREVIOUS = "0040_configuration_erasure"
DEVICE = "archived_device_days"
SOURCE = "completed_source_identity_days"


def patch_policy(env, headers, version, **periods):
    return env.client.patch(
        POLICY,
        headers=headers,
        json={"version": version, "rationale": "Review fictional identity retention", **periods},
    )


def test_identity_periods_are_separate_and_protect_policy_history(auth_env):
    env = auth_env
    headers = mutation_headers(signin(env))
    before = fetch(env.client, POLICY)
    assert before[DEVICE] is None and before[SOURCE] is None
    assert patch_policy(env, {}, 0, **{DEVICE: 1, SOURCE: 2}).status_code == 403
    changed = patch_policy(env, headers, 0, completed_source_days=21)
    assert changed.status_code == 200
    preserved = text(
        "SELECT tenant_id, version, completed_source_days FROM retention_policy_revisions"
    )
    with env.engine.begin() as connection:
        original = connection.execute(preserved).all()
        command.downgrade(migration_config(connection), PREVIOUS)
        assert connection.execute(preserved).all() == original
        command.upgrade(migration_config(connection), MIGRATION_HEAD)
        command.check(migration_config(connection))
    assert fetch(env.client, POLICY) == changed.json()
    for field in (DEVICE, SOURCE):
        for invalid in (0, 3651, True, 1.5, "1"):
            assert patch_policy(env, headers, 1, **{field: invalid}).status_code == 422
    assert patch_policy(env, headers, 1, **{DEVICE: 1}).json()[SOURCE] is None
    assert patch_policy(env, headers, 1, **{SOURCE: 2}).status_code == 409
    enabled = patch_policy(env, headers, 2, **{SOURCE: 2}).json()
    assert (enabled[DEVICE], enabled[SOURCE], enabled["completed_source_days"]) == (1, 2, 21)
    disabled = patch_policy(env, headers, 3, **{DEVICE: None, SOURCE: None}).json()
    assert disabled[DEVICE] is None and disabled[SOURCE] is None
    with pytest.raises(
        RuntimeError, match="Identity retention history requires a recovery decision"
    ):
        with env.engine.begin() as connection:
            command.downgrade(migration_config(connection), PREVIOUS)
    assert fetch(env.client, POLICY) == disabled
    # Exercise the independent audit guard after removing the duration facts from test rows.
    with env.engine.begin() as connection:
        connection.execute(
            text(
                "UPDATE retention_policy_revisions SET archived_device_days=NULL, "
                "completed_source_identity_days=NULL WHERE tenant_id=:tenant"
            ),
            {"tenant": env.scope.tenant_id},
        )
    with pytest.raises(
        RuntimeError, match="Identity retention history requires a recovery decision"
    ):
        with env.engine.begin() as connection:
            command.downgrade(migration_config(connection), PREVIOUS)
    signin(env, "foreign", tenant="lab-b")
    other = fetch(env.client, POLICY)
    assert other["version"] == 0 and other[DEVICE] is None and other[SOURCE] is None


def test_archived_device_clock_uses_the_exact_server_boundary(inventory_env):
    env = inventory_env.auth
    root = inventory_env.device["id"]
    path = f"{PATH}/device/{root}"
    headers = mutation_headers(inventory_env.info)
    assert fetch(env.client, path)["timing"]["status"] == "policy_disabled"
    assert patch_policy(env, headers, 0, **{DEVICE: 1}).status_code == 200
    assert fetch(env.client, path)["timing"]["status"] == "awaiting_archive"
    archived = env.client.post(
        f"/api/v1/devices/{root}/archive",
        headers=headers,
        json={"version": 1, "rationale": "Archive fictional inventory"},
    )
    assert archived.status_code == 200
    clock = datetime.fromisoformat(archived.json()["archived_at"])
    first = fetch(env.client, path)
    assert first["timing"]["status"] == "age_not_reached"
    boundary = datetime.fromisoformat(first["timing"]["review_after"])
    assert boundary == clock + timedelta(days=1)
    env.clock.now = boundary - timedelta(microseconds=1)
    signin(env)
    assert fetch(env.client, path)["timing"]["status"] == "age_not_reached"
    env.clock.now = boundary
    at_boundary = fetch(env.client, path)
    assert at_boundary["timing"]["status"] == "age_reached"
    assert at_boundary["retained_dependencies"] == first["retained_dependencies"]
    assert "mapping_history" in at_boundary["retained_dependencies"]


def test_source_clock_waits_for_finalization_and_preserves_replay(sensor_env):
    env = sensor_env.auth
    headers = mutation_headers(signin(env))
    source = ready(sensor_env)
    path = f"{PATH}/source/{source['id']}"
    assert patch_policy(env, headers, 0, **{SOURCE: 2}).status_code == 200
    assert fetch(env.client, path)["timing"]["status"] == "awaiting_finalization"
    completion = complete(sensor_env, source)
    assert completion.status_code == 200
    assert fetch(env.client, path)["timing"]["status"] == "awaiting_finalization"
    env.clock.now += timedelta(minutes=2)
    assert drain(sensor_env)
    finalized = fetch(env.client, path)
    clock = datetime.fromisoformat(finalized["timing"]["age_basis_at"])
    assert clock >= datetime.fromisoformat(completion.json()["completed_at"])
    assert finalized["timing"]["status"] == "age_not_reached"
    env.clock.now = clock + timedelta(days=2)
    signin(env)
    review = fetch(env.client, path)
    assert review["timing"]["status"] == "age_reached"
    assert review["state"] == "completion_recorded"
    assert "event_evidence" in review["retained_dependencies"]
