from dataclasses import dataclass, field
from uuid import uuid4

import pytest

from tests.integration.auth_support import AuthEnvironment, mutation_headers, signin


@dataclass
class SensorEnvironment:
    auth: AuthEnvironment
    info: dict
    segment: dict
    sensor: dict
    token: str = field(repr=False)


def sensor_body(env: SensorEnvironment, **overrides: object) -> dict:
    return {
        "slug": "fixture-sensor-a",
        "name": "Fictional fixture sensor",
        "capture_segment_id": env.segment["id"],
        "capture_mode": "fixture",
        **overrides,
    }


def bearer(env: SensorEnvironment, token: str | None = None) -> dict[str, str]:
    return {"Authorization": "Bearer " + (token or env.token)}


def heartbeat_body(**overrides: object) -> dict:
    return {"heartbeat_id": str(uuid4()), **overrides}


@pytest.fixture
def sensor_env(auth_env: AuthEnvironment) -> SensorEnvironment:
    auth = auth_env
    info = signin(auth)
    segment = auth.client.post(
        "/api/v1/capture-segments",
        headers=mutation_headers(info),
        json={
            "slug": "sensor-lab-a",
            "name": "Fictional fixture segment",
            "capture_scope": "Synthetic fixture metadata only; no live capture",
        },
    )
    assert segment.status_code == 201, segment.text
    env = SensorEnvironment(auth, info, segment.json(), {}, "")
    response = auth.client.post(
        "/api/v1/sensors", headers=mutation_headers(info), json=sensor_body(env)
    )
    assert response.status_code == 201, response.text
    env.sensor = response.json()["sensor"]
    env.token = response.json()["token"]
    return env
