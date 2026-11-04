from dataclasses import dataclass

import pytest

from tests.integration.auth_support import AuthEnvironment, mutation_headers, signin


@dataclass
class InventoryEnvironment:
    auth: AuthEnvironment
    info: dict
    segment: dict
    device: dict
    mapping: dict
    revision: dict


def mapping_body(env: InventoryEnvironment, **overrides: object) -> dict:
    return {
        "device_id": env.device["id"],
        "capture_segment_id": env.segment["id"],
        "address": "192.0.2.10",
        "identity_confidence": "high",
        "effective_from": env.auth.clock().isoformat(),
        "rationale": "Fictional isolated lab mapping",
        **overrides,
    }


def publication(env: InventoryEnvironment, **overrides: object) -> dict:
    return {
        key: value
        for key, value in mapping_body(
            env, **{"version": 1, "state": "active", **overrides}
        ).items()
        if key not in {"device_id", "capture_segment_id"}
    }


@pytest.fixture
def inventory_env(auth_env: AuthEnvironment) -> InventoryEnvironment:
    auth = auth_env
    info = signin(auth)
    headers = mutation_headers(info)
    segment = auth.client.post(
        "/api/v1/capture-segments",
        headers=headers,
        json={
            "slug": "synthetic-a",
            "name": "Fictional segment A",
            "capture_scope": "Synthetic fixture segment only, no live coverage",
        },
    )
    assert segment.status_code == 201, segment.text
    device = auth.client.post(
        "/api/v1/devices",
        headers=headers,
        json={
            "asset_tag": "DEV-PM-01",
            "name": "Fictional monitor",
            "profile": "patient_monitor",
        },
    )
    assert device.status_code == 201, device.text
    env = InventoryEnvironment(auth, info, segment.json(), device.json(), {}, {})
    mapping = auth.client.post("/api/v1/device-mappings", headers=headers, json=mapping_body(env))
    assert mapping.status_code == 201, mapping.text
    env.mapping = mapping.json()
    history = auth.client.get(f"/api/v1/device-mappings/{env.mapping['id']}/revisions")
    assert history.status_code == 200, history.text
    env.revision = history.json()["items"][0]
    return env
