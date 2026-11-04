from datetime import timedelta
from ipaddress import ip_address
from uuid import UUID, uuid4

import pytest
from mediguard_api.audit.service import verify_chain
from mediguard_api.db import transaction
from mediguard_api.inventory.resolver import resolve_static_identity
from mediguard_api.inventory.schemas import MappingCreate
from mediguard_api.inventory.service import create_mapping

from tests.integration.auth_support import mutation_headers
from tests.integration.inventory_support import InventoryEnvironment, mapping_body, publication

pytestmark = pytest.mark.postgres


def resolve(env: InventoryEnvironment, at=None, address="192.0.2.10", segment=None, scope=None):
    with transaction(env.auth.engine) as session:
        return resolve_static_identity(
            session,
            scope or env.auth.scope,
            UUID(segment or env.segment["id"]),
            ip_address(address),
            at or env.auth.clock(),
        )


def publish(env: InventoryEnvironment, **overrides) -> dict:
    path = f"/api/v1/device-mappings/{env.mapping['id']}/revisions"
    response = env.auth.client.post(
        path, headers=mutation_headers(env.info), json=publication(env, **overrides)
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_FR008_time_segment_tenant_unknown_and_exact_static_evidence(
    inventory_env: InventoryEnvironment,
) -> None:
    env = inventory_env
    start = env.auth.clock()
    assert resolve(env, start - timedelta(microseconds=1)).status == "unknown"
    matched = resolve(env, start)
    assert matched.status == "resolved" and matched.device_id == UUID(env.device["id"])
    assert matched.mapping_revision_id == UUID(env.revision["id"])
    assert matched.identity_method == "static_ip" and matched.identity_confidence == "high"
    assert matched.candidate_revision_ids == (matched.mapping_revision_id,)
    assert resolve(env, address="192.0.2.99").status == "unknown"
    assert resolve(env, segment=str(uuid4())).status == "unknown"
    assert resolve(env, scope=env.auth.foreign_scope).status == "unknown"


def test_supersession_preserves_old_address_then_never_resurrects_it(
    inventory_env: InventoryEnvironment,
) -> None:
    env = inventory_env
    start = env.auth.clock()
    env.auth.clock.now += timedelta(seconds=10)
    change = env.auth.clock()
    end = change + timedelta(seconds=10)
    latest = publish(
        env, address="192.0.2.20", effective_until=end.isoformat(), identity_confidence="low"
    )
    assert resolve(env, start).mapping_revision_id == UUID(env.revision["id"])
    assert resolve(env, change - timedelta(microseconds=1)).status == "resolved"
    assert resolve(env, change).status == "unknown"
    current = resolve(env, change, address="192.0.2.20")
    assert (
        current.mapping_revision_id == UUID(latest["id"]) and current.identity_confidence == "low"
    )
    assert resolve(env, end - timedelta(microseconds=1), address="192.0.2.20").status == "resolved"
    assert resolve(env, end, address="192.0.2.20").status == "unknown"
    assert resolve(env, end).status == "unknown"
    history = env.auth.client.get(f"/api/v1/device-mappings/{env.mapping['id']}/revisions").json()[
        "items"
    ]
    assert history == [env.revision, latest]


def test_future_schedule_can_be_cancelled_without_editing_or_reviving_it(
    inventory_env: InventoryEnvironment,
) -> None:
    env = inventory_env
    start = env.auth.clock()
    future = start + timedelta(hours=1)
    scheduled = publish(env, address="192.0.2.20", effective_from=future.isoformat())
    assert resolve(env, start).mapping_revision_id == UUID(env.revision["id"])
    assert resolve(env, future, address="192.0.2.20").mapping_revision_id == UUID(scheduled["id"])
    env.auth.clock.now += timedelta(seconds=1)
    cancelled = publish(env, version=2, state="retired")
    assert resolve(env, start).status == "resolved"
    assert resolve(env).status == "unknown"
    assert resolve(env, future, address="192.0.2.20").status == "unknown"
    assert resolve(env, future).status == "unknown"
    restored = publish(env, version=3, effective_from=future.isoformat(), address="192.0.2.30")
    assert resolve(env, future, address="192.0.2.30").mapping_revision_id == UUID(restored["id"])
    history = env.auth.client.get(f"/api/v1/device-mappings/{env.mapping['id']}/revisions").json()[
        "items"
    ]
    assert history == [env.revision, scheduled, cancelled, restored]


def test_equal_start_publications_use_explicit_version_order(
    inventory_env: InventoryEnvironment,
) -> None:
    env = inventory_env
    second = publish(env, address="192.0.2.20")
    assert second["effective_from"] == env.revision["effective_from"]
    assert resolve(env).status == "unknown"
    assert resolve(env, address="192.0.2.20").mapping_revision_id == UUID(second["id"])


def test_ambiguous_matching_mappings_never_guess_even_same_device(
    inventory_env: InventoryEnvironment,
) -> None:
    env = inventory_env
    second = env.auth.client.post(
        "/api/v1/device-mappings", headers=mutation_headers(env.info), json=mapping_body(env)
    )
    assert second.status_code == 201
    result = resolve(env)
    assert (
        result.status == "ambiguous"
        and result.device_id is None
        and result.mapping_revision_id is None
    )
    assert result.identity_method == "unresolved" and result.identity_confidence == "unknown"
    assert len(result.candidate_revision_ids) == result.candidate_count_lower_bound == 2
    assert not result.candidates_truncated


def test_same_address_other_device_is_ambiguous_only_inside_its_segment(
    inventory_env: InventoryEnvironment,
) -> None:
    env = inventory_env
    headers = mutation_headers(env.info)
    other_device = env.auth.client.post(
        "/api/v1/devices",
        headers=headers,
        json={
            "asset_tag": "DEV-IP-01",
            "name": "Fictional pump",
            "profile": "infusion_pump",
        },
    )
    other_segment = env.auth.client.post(
        "/api/v1/capture-segments",
        headers=headers,
        json={
            "slug": "synthetic-b",
            "name": "Fictional segment B",
            "capture_scope": "Synthetic fixtures only",
        },
    )
    assert other_device.status_code == other_segment.status_code == 201
    for segment in [env.segment, other_segment.json()]:
        response = env.auth.client.post(
            "/api/v1/device-mappings",
            headers=headers,
            json=mapping_body(
                env, device_id=other_device.json()["id"], capture_segment_id=segment["id"]
            ),
        )
        assert response.status_code == 201
    assert resolve(env).status == "ambiguous"
    isolated = resolve(env, segment=other_segment.json()["id"])
    assert isolated.status == "resolved" and isolated.device_id == UUID(other_device.json()["id"])


def test_ambiguity_response_is_bounded_with_explicit_lower_bound(
    inventory_env: InventoryEnvironment,
) -> None:
    env = inventory_env
    # Internal provisioning builds the large synthetic ambiguity set.
    # Public mutation budgets remain enabled for all HTTP tests.
    with transaction(env.auth.engine) as session:
        for _ in range(101):
            create_mapping(
                session,
                env.auth.scope,
                env.auth.ids["admin"],
                MappingCreate.model_validate(mapping_body(env)),
                env.auth.clock(),
                uuid4(),
            )
    result = resolve(env)
    assert result.status == "ambiguous" and result.candidates_truncated
    assert len(result.candidate_revision_ids) == 100 and result.candidate_count_lower_bound == 101
    with transaction(env.auth.engine) as session:
        assert verify_chain(session, env.auth.scope).valid


def test_archive_preserves_historical_identity_and_blocks_current_future(
    inventory_env: InventoryEnvironment,
) -> None:
    env = inventory_env
    old = env.auth.clock()
    env.auth.clock.now += timedelta(seconds=10)
    archived = env.auth.clock()
    response = env.auth.client.post(
        f"/api/v1/devices/{env.device['id']}/archive",
        headers=mutation_headers(env.info),
        json={"version": 1, "rationale": "Synthetic inventory archive"},
    )
    assert response.status_code == 200
    assert resolve(env, old).mapping_revision_id == UUID(env.revision["id"])
    assert resolve(env, archived - timedelta(microseconds=1)).status == "resolved"
    assert resolve(env, archived).status == "unknown"
    assert resolve(env, archived + timedelta(days=1)).status == "unknown"


def test_backdating_is_rejected_atomically_for_create_and_publish(
    inventory_env: InventoryEnvironment,
) -> None:
    env = inventory_env
    env.auth.clock.now += timedelta(seconds=1)
    earlier = (env.auth.clock() - timedelta(microseconds=1)).isoformat()
    headers = mutation_headers(env.info)
    with transaction(env.auth.engine) as session:
        before = verify_chain(session, env.auth.scope).checked_count
    create = env.auth.client.post(
        "/api/v1/device-mappings", headers=headers, json=mapping_body(env, effective_from=earlier)
    )
    publish_response = env.auth.client.post(
        f"/api/v1/device-mappings/{env.mapping['id']}/revisions",
        headers=headers,
        json=publication(env, effective_from=earlier),
    )
    assert create.status_code == publish_response.status_code == 422
    assert (
        create.json()["error"]["code"]
        == publish_response.json()["error"]["code"]
        == "backdated_mapping"
    )
    assert env.auth.client.get("/api/v1/device-mappings").json()["items"] == [env.mapping]
    with transaction(env.auth.engine) as session:
        assert verify_chain(session, env.auth.scope).checked_count == before


def test_ipv6_normalizes_and_preserves_configured_medium_confidence(
    inventory_env: InventoryEnvironment,
) -> None:
    env = inventory_env
    response = env.auth.client.post(
        "/api/v1/device-mappings",
        headers=mutation_headers(env.info),
        json=mapping_body(env, address="2001:0db8:0:0:0:0:0:10", identity_confidence="medium"),
    )
    assert response.status_code == 201
    result = resolve(env, address="2001:db8::10")
    assert result.status == "resolved" and result.identity_confidence == "medium"


def test_internal_resolver_rejects_naive_time_and_scoped_ipv6(
    inventory_env: InventoryEnvironment,
) -> None:
    env = inventory_env
    with pytest.raises(ValueError):
        resolve(env, env.auth.clock().replace(tzinfo=None))
    with pytest.raises(ValueError):
        resolve(env, address="fe80::1%eth0")
