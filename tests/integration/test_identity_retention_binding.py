"""Verify exact review commitments through the owned retention API."""

from datetime import timedelta
from uuid import UUID, uuid4

import pytest
from alembic import command
from mediguard_api.db import transaction
from mediguard_api.inventory.models import MappingRevision
from mediguard_api.retention import identity_binding
from mediguard_api.sources.models import SourceCompletion
from sqlalchemy import inspect, text, update

from tests.conftest import migration_config
from tests.integration.auth_support import mutation_headers, signin
from tests.integration.test_identity_retention_policy import DEVICE, SOURCE, patch_policy
from tests.integration.test_identity_retention_review import PATH
from tests.integration.test_investigation_reads import fetch
from tests.integration.test_retention_api import RUNS
from tests.integration.test_retention_eligibility import mature_source as mature_source
from tests.integration.test_retention_storage import source_storage as source_storage

pytestmark = pytest.mark.postgres


def digest(view):
    assert view["binding"]["status"] == "bound"
    result = view["binding"]["review_sha256"]
    assert len(result) == 64
    return result


def test_device_binding_survives_clock_advance_and_changes_with_hidden_mapping_history(
    inventory_env,
    monkeypatch,
):
    auth, device = inventory_env.auth, inventory_env.device["id"]
    headers = mutation_headers(inventory_env.info)
    path = f"{PATH}/device/{device}"
    assert fetch(auth.client, path)["binding"] == {
        "status": "awaiting_timing",
        "review_sha256": None,
    }
    assert patch_policy(auth, headers, 0, **{DEVICE: 1}).status_code == 200
    archived = auth.client.post(
        f"/api/v1/devices/{device}/archive",
        headers=headers,
        json={"version": 1, "rationale": "Archive exact fictional inventory"},
    )
    assert archived.status_code == 200
    before = fetch(auth.client, path)
    assert before["timing"]["status"] == "age_not_reached"
    first = digest(before)

    auth.clock.now += timedelta(days=1)
    signin(auth)
    after = fetch(auth.client, path)
    assert after["timing"]["status"] == "age_reached"
    assert digest(after) == first

    with transaction(auth.engine) as session:
        session.execute(
            update(MappingRevision)
            .where(
                MappingRevision.tenant_id == auth.scope.tenant_id,
                MappingRevision.id == UUID(inventory_env.revision["id"]),
            )
            .values(rationale="Separate synthetic mapping history not in the summary")
        )
    changed = fetch(auth.client, path)
    assert changed["retained_dependencies"] == after["retained_dependencies"]
    assert changed["timing"] == after["timing"]
    assert digest(changed) != first
    assert "rationale" not in changed and "address" not in changed

    original_catalogue = identity_binding.approved_fixtures()
    monkeypatch.setattr(
        identity_binding, "approved_fixtures", lambda: tuple(reversed(original_catalogue))
    )
    assert digest(fetch(auth.client, path)) == digest(changed)
    modified = (
        original_catalogue[0].model_copy(update={"content_sha256": "9" * 64}),
        *original_catalogue[1:],
    )
    monkeypatch.setattr(identity_binding, "approved_fixtures", lambda: modified)
    assert digest(fetch(auth.client, path)) != digest(changed)


def test_every_hashed_column_is_pinned_or_a_default_checked_later_column(
    raw_pg_engine, monkeypatch
):
    """A migration widening a hashed table must be pinned here, or it silently changes digests."""
    seen: dict[str, tuple[tuple[str, ...] | None, dict | None]] = {}
    original = identity_binding._rows

    def record(table, tenant, condition, *, fields=None, later=None):
        seen[table.name] = (fields, later)
        return original(table, tenant, condition, fields=fields, later=later)

    monkeypatch.setattr(identity_binding, "_rows", record)
    identity_binding.device_rows(uuid4(), uuid4())
    identity_binding.source_rows(uuid4(), uuid4())
    with raw_pg_engine.begin() as connection:
        command.upgrade(migration_config(connection), "head")
        inspector = inspect(connection)
        assert len(seen) > 40
        for name, (fields, later) in sorted(seen.items()):
            columns = {column["name"] for column in inspector.get_columns(name)} - {"lease_token"}
            if name == "devices":
                # Pinned by DEVICE_REVIEW_V1_FIELDS; erasure_id (0043) is the only later column.
                assert fields is not None
                assert columns == set(fields) | {"erasure_id"}, name
                continue
            assert fields is not None, f"{name} is not pinned"
            later = later or {}
            assert not set(fields) & set(later), name
            assert columns == set(fields) | set(later), (
                f"{name}: head columns differ from the pinned and later lists; "
                f"unpinned {sorted(columns - set(fields) - set(later))}, "
                f"gone {sorted((set(fields) | set(later)) - columns)}"
            )


@pytest.mark.parametrize("table", ["capture_segments", "retention_policy_revisions"])
def test_device_binding_fails_closed_when_a_later_column_leaves_its_default(inventory_env, table):
    """Review v1 pins the 0042/0043 columns; a widened column with real data forces re-review."""
    auth, device = inventory_env.auth, inventory_env.device["id"]
    headers = mutation_headers(inventory_env.info)
    path = f"{PATH}/device/{device}"
    assert patch_policy(auth, headers, 0, **{DEVICE: 1}).status_code == 200
    archived = auth.client.post(
        f"/api/v1/devices/{device}/archive",
        headers=headers,
        json={"version": 1, "rationale": "Archive exact fictional inventory"},
    )
    assert archived.status_code == 200
    auth.clock.now += timedelta(days=1)
    signin(auth)
    first = digest(fetch(auth.client, path))
    # Defaults add nothing to the commitment: re-reading, and a no-op write, keep it.
    assert digest(fetch(auth.client, path)) == first
    statement = {
        "capture_segments": "UPDATE capture_segments SET description = 'Later lifecycle text' "
        "WHERE tenant_id = :tenant",
        "retention_policy_revisions": "UPDATE retention_policy_revisions "
        "SET external_import_days = 30 WHERE tenant_id = :tenant "
        "AND version = (SELECT max(version) FROM retention_policy_revisions "
        "WHERE tenant_id = :tenant)",
    }[table]
    with auth.engine.begin() as connection:
        connection.execute(text(statement), {"tenant": auth.scope.tenant_id})
    assert digest(fetch(auth.client, path)) != first


def test_source_binding_changes_for_exact_receipt_and_replay_fence(mature_source):
    env, source, completion = mature_source
    auth = env.auth
    headers = mutation_headers(signin(auth))
    assert patch_policy(auth, headers, 1, **{SOURCE: 7}).status_code == 200
    path = f"{PATH}/source/{source['id']}"
    before = fetch(auth.client, path)
    first = digest(before)
    assert digest(fetch(auth.client, path)) == first
    intent = {"operation_id": str(uuid4()), "source_session_id": source["id"], "policy_version": 2}
    assert auth.client.post(RUNS, json=intent, headers=headers).status_code == 200
    fenced = fetch(auth.client, path)
    assert fenced["state"] == "replay_fenced"
    assert digest(fenced) != first

    with transaction(auth.engine) as session:
        session.execute(
            update(SourceCompletion)
            .where(
                SourceCompletion.tenant_id == auth.scope.tenant_id,
                SourceCompletion.id == UUID(completion["id"]),
            )
            .values(facts_sha256="f" * 64)
        )
    changed = fetch(auth.client, path)
    assert changed["timing"] == fenced["timing"]
    assert changed["retained_dependencies"] == fenced["retained_dependencies"]
    assert digest(changed) != digest(fenced)
    assert "facts_sha256" not in changed


def test_incomplete_binding_at_the_row_limit_keeps_the_observed_review(mature_source, monkeypatch):
    env, source, _ = mature_source
    auth = env.auth
    headers = mutation_headers(signin(auth))
    assert patch_policy(auth, headers, 1, **{SOURCE: 7}).status_code == 200
    path = f"{PATH}/source/{source['id']}"
    complete = fetch(auth.client, path)
    assert digest(complete)
    monkeypatch.setattr(identity_binding, "MAX_IDENTITY_REVIEW_ROWS", 1)
    limited = fetch(auth.client, path)
    assert limited["binding"] == {"status": "scope_too_large", "review_sha256": None}
    assert limited["timing"] == complete["timing"]
    assert limited["retained_dependencies"] == complete["retained_dependencies"]


def test_configuration_publication_binding_ignores_empty_later_fields_only():
    from mediguard_api.retention.configuration import _pinned_publication
    from pydantic import BaseModel

    class View(BaseModel):
        id: int
        approved_domains: list[str] = []

    assert _pinned_publication(View(id=1)) == {"id": 1}
    assert _pinned_publication(View(id=1, approved_domains=["a.example"])) == {
        "id": 1,
        "approved_domains": ["a.example"],
    }
