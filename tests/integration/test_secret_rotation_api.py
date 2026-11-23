import secrets
from datetime import UTC, datetime, timedelta

import pytest
from mediguard_api.auth.proofs import SessionProofs
from mediguard_api.sensors.proofs import SensorProofs

from tests.integration.sensor_support import SensorEnvironment, bearer, heartbeat_body

pytestmark = pytest.mark.postgres


def heartbeat(env: SensorEnvironment) -> int:
    return env.auth.client.post(
        "/api/v1/sensor/heartbeat", headers=bearer(env), json=heartbeat_body()
    ).status_code


def test_sensor_token_verifies_through_pepper_grace_and_is_refused_after_retirement(
    sensor_env: SensorEnvironment,
) -> None:
    env = sensor_env
    app = env.auth.app
    old = env.auth.settings.sensor_token_pepper.get_secret_value()
    clock = [datetime.now(UTC)]
    until = clock[0] + timedelta(hours=24)
    assert heartbeat(env) == 200
    app.state.sensor_proofs = SensorProofs(
        secrets.token_hex(32), old, until, clock=lambda: clock[0]
    )
    assert heartbeat(env) == 200  # still verifies under the previous pepper
    summary = env.auth.client.get(f"/api/v1/sensors/{env.sensor['id']}").json()
    assert summary["credential_status"] == "rotation_required"
    clock[0] = until + timedelta(seconds=1)
    assert heartbeat(env) == 401  # retired
    app.state.sensor_proofs = SensorProofs(secrets.token_hex(32))
    assert heartbeat(env) == 401


def test_session_survives_secret_grace_and_is_refused_after_retirement(
    sensor_env: SensorEnvironment,
) -> None:
    env = sensor_env
    app = env.auth.app
    old = env.auth.settings.session_secret.get_secret_value()
    clock = [datetime.now(UTC)]
    until = clock[0] + timedelta(hours=1)
    assert env.auth.client.get("/api/v1/sensors").status_code == 200
    runtime = app.state.auth
    runtime.proofs = SessionProofs(secrets.token_hex(32), old, until, clock=lambda: clock[0])
    assert env.auth.client.get("/api/v1/sensors").status_code == 200
    clock[0] = until + timedelta(seconds=1)
    assert env.auth.client.get("/api/v1/sensors").status_code == 401
