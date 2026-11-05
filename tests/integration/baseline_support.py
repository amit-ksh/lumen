from uuid import UUID

from mediguard_api.baselines.service import effective_baseline
from mediguard_api.db import transaction

from tests.integration.auth_support import mutation_headers
from tests.integration.inventory_support import InventoryEnvironment


def body(**overrides) -> dict:
    return {
        "expected_version": 0,
        "rationale": "Reviewed fictional lab policy",
        "peers": [{"address": "198.51.100.20", "label": "Fictional collector"}],
        "services": [{"peer_address": "198.51.100.20", "transport": "tcp", "port": 443}],
        **overrides,
    }


def path(env: InventoryEnvironment, *, history: bool = False) -> str:
    suffix = "/revisions" if history else ""
    return (
        f"/api/v1/devices/{env.device['id']}/baseline{suffix}"
        f"?capture_segment_id={env.segment['id']}"
    )


def publish(env: InventoryEnvironment, **overrides) -> dict:
    result = env.auth.client.post(
        path(env, history=True), headers=mutation_headers(env.info), json=body(**overrides)
    )
    assert result.status_code == 201, result.text
    return result.json()


def resolve(env: InventoryEnvironment, at, *, segment=None, scope=None):
    with transaction(env.auth.engine) as session:
        return effective_baseline(
            session,
            scope or env.auth.scope,
            UUID(env.device["id"]),
            UUID(segment or env.segment["id"]),
            at,
        )
