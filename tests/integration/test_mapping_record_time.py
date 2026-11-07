"""Immediate approvals use server time without bypassing historical fences."""

from datetime import timedelta
from ipaddress import ip_address
from uuid import UUID, uuid4

import pytest
from mediguard_api.audit.models import AuditEvent
from mediguard_api.audit.service import verify_chain
from mediguard_api.db import transaction
from mediguard_api.errors import ApiError
from mediguard_api.inventory.models import DeviceMapping, MappingRevision
from mediguard_api.inventory.resolver import resolve_static_identity
from mediguard_api.inventory.schemas import MappingCreate, MappingPublish
from mediguard_api.inventory.service import create_mapping, publish_mapping
from sqlalchemy import func, select

from tests.integration.auth_support import mutation_headers
from tests.integration.inventory_support import mapping_body, publication

pytestmark = pytest.mark.postgres


def counts(env):
    with transaction(env.auth.engine) as session:
        chain = verify_chain(session, env.auth.scope)
        assert chain.valid
        return tuple(
            session.scalar(
                select(func.count())
                .select_from(model)
                .where(model.tenant_id == env.auth.scope.tenant_id)
            )
            for model in (DeviceMapping, MappingRevision, AuditEvent)
        )


def target(env, resource):
    return (
        "/api/v1/device-mappings"
        if resource == "create"
        else f"/api/v1/device-mappings/{env.mapping['id']}/revisions"
    )


def resolve(env, address, at):
    with transaction(env.auth.engine) as session:
        return resolve_static_identity(
            session, env.auth.scope, UUID(env.segment["id"]), ip_address(address), at
        )


@pytest.mark.parametrize(
    "resource,state,mode",
    [
        ("create", "active", "omitted"),
        ("create", "active", "null"),
        ("publish", "active", "omitted"),
        ("publish", "active", "null"),
        ("publish", "retired", "omitted"),
        ("publish", "retired", "null"),
    ],
)
def test_default_start_is_exact_record_time_with_source_boundaries(
    inventory_env, resource, state, mode
):
    env = inventory_env
    env.auth.clock.now += timedelta(seconds=5)
    reference = env.auth.clock()
    address = "2001:db8::30"
    end = reference + timedelta(seconds=10)
    payload = mapping_body(env) if resource == "create" else publication(env, state=state)
    payload.update(address=address, identity_confidence="medium", effective_until=end.isoformat())
    if mode == "omitted":
        payload.pop("effective_from")
    else:
        payload["effective_from"] = None
    response = env.auth.client.post(
        target(env, resource), headers=mutation_headers(env.info), json=payload
    )
    assert response.status_code == 201
    value = response.json()
    mapping = value["id"] if resource == "create" else value["mapping_id"]
    history = env.auth.client.get(f"/api/v1/device-mappings/{mapping}/revisions").json()["items"]
    revision = history[-1]
    assert (
        revision["effective_from"]
        == revision["recorded_at"]
        == reference.isoformat().replace("+00:00", "Z")
    )
    assert revision["state"] == state and revision["identity_confidence"] == "medium"
    assert resolve(env, address, reference - timedelta(microseconds=1)).status == "unknown"
    selected = resolve(env, address, reference)
    assert selected.status == ("resolved" if state == "active" else "unknown")
    if state == "active":
        assert selected.mapping_revision_id == UUID(revision["id"])
        assert resolve(env, address, end - timedelta(microseconds=1)).status == "resolved"
    assert resolve(env, address, end).status == "unknown"
    if resource == "publish":
        assert history[0] == env.revision
        assert (
            resolve(env, "192.0.2.10", reference - timedelta(microseconds=1)).status == "resolved"
        )
        assert resolve(env, "192.0.2.10", reference).status == "unknown"
    counts(env)


@pytest.mark.parametrize("resource", ["create", "publish"])
@pytest.mark.parametrize("microseconds", [-1, 0])
def test_invalid_resolved_end_rolls_back_parent_version_revision_and_audit(
    inventory_env, resource, microseconds
):
    env = inventory_env
    env.auth.clock.now += timedelta(seconds=2)
    before = counts(env)
    payload = mapping_body(env) if resource == "create" else publication(env)
    payload.update(
        effective_from=None,
        effective_until=(env.auth.clock() + timedelta(microseconds=microseconds)).isoformat(),
    )
    response = env.auth.client.post(
        target(env, resource), headers=mutation_headers(env.info), json=payload
    )
    assert (
        response.status_code == 422
        and response.json()["error"]["code"] == "invalid_mapping_interval"
    )
    assert counts(env) == before
    assert env.auth.client.get(f"/api/v1/device-mappings/{env.mapping['id']}").json() == env.mapping


@pytest.mark.parametrize("resource", ["create", "publish"])
@pytest.mark.parametrize("mode", ["default", "explicit_future"])
def test_regressed_domain_clock_cannot_precede_device_or_mapping_creation(
    inventory_env, resource, mode
):
    env = inventory_env
    before = counts(env)
    reference = env.auth.clock() - timedelta(microseconds=1)
    start = None if mode == "default" else env.auth.clock() + timedelta(hours=1)
    payload = (
        mapping_body(env, effective_from=start)
        if resource == "create"
        else publication(env, effective_from=start)
    )
    with pytest.raises(ApiError) as failure:
        with transaction(env.auth.engine) as session:
            if resource == "create":
                create_mapping(
                    session,
                    env.auth.scope,
                    UUID(env.info["user"]["id"]),
                    MappingCreate.model_validate(payload),
                    reference,
                    uuid4(),
                )
            else:
                publish_mapping(
                    session,
                    env.auth.scope,
                    UUID(env.info["user"]["id"]),
                    UUID(env.mapping["id"]),
                    MappingPublish.model_validate(payload),
                    reference,
                    uuid4(),
                )
    assert (failure.value.status, failure.value.code) == (503, "clock_not_ready")
    assert counts(env) == before


def test_publication_clock_cannot_precede_a_later_recorded_revision(inventory_env):
    env = inventory_env
    original = env.auth.clock()
    env.auth.clock.now += timedelta(seconds=10)
    response = env.auth.client.post(
        target(env, "publish"),
        headers=mutation_headers(env.info),
        json=publication(env, effective_from=None),
    )
    assert response.status_code == 201
    before = counts(env)
    with pytest.raises(ApiError) as failure:
        with transaction(env.auth.engine) as session:
            publish_mapping(
                session,
                env.auth.scope,
                UUID(env.info["user"]["id"]),
                UUID(env.mapping["id"]),
                MappingPublish.model_validate(
                    publication(
                        env, version=2, effective_from=(original + timedelta(hours=1)).isoformat()
                    )
                ),
                original + timedelta(seconds=5),
                uuid4(),
            )
    assert failure.value.code == "clock_not_ready"
    assert counts(env) == before
