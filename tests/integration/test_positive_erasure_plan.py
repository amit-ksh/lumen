"""Verify the exact erasure target before scheduling destructive work."""

from datetime import datetime
from uuid import UUID, uuid4

import pytest
from mediguard_api.db import transaction
from mediguard_api.detection.temporal_models import FailureWindowWitness
from mediguard_api.errors import ApiError
from mediguard_api.ingestion.models import NetworkEvent
from mediguard_api.retention import positive_erasure, positive_expiry, recovery
from mediguard_api.retention.positive_expiry_recovery import expiry_evidence
from mediguard_api.retention.purge import CHUNK_LIMIT, remove_chunk
from mediguard_api.retention.recovery_record import RecoveryBlocked
from sqlalchemy import delete, func, inspect, select, text
from sqlalchemy.exc import IntegrityError

from tests.integration.auth_support import signin
from tests.integration.test_investigation_reads import fetch
from tests.integration.test_investigation_recovery import (
    retired_failure_window as retired_failure_window,
)
from tests.integration.test_positive_evidence_review import path
from tests.integration.test_positive_evidence_timing import timing_case as timing_case
from tests.integration.test_positive_expiry_approval import approve, intent
from tests.integration.test_positive_expiry_grouping import replay
from tests.integration.test_positive_expiry_storage import approval_scope as approval_scope
from tests.integration.test_retention_approval import authorized

pytestmark = pytest.mark.postgres


def test_approved_component_has_exact_leaf_first_plan(approval_scope, sensor_env):
    env, values, _, _ = approval_scope
    source = {"id": str(values["review_source_id"])}
    second = UUID(replay(sensor_env))
    timing = fetch(env.client, path(source))["timing"]
    env.clock.now = datetime.fromisoformat(timing["eligible_at"])
    signin(env)
    approval = approve(sensor_env, source, intent(fetch(env.client, path(source))["timing"]))
    with authorized(sensor_env, write=False) as context:
        plan = positive_erasure.review(context, approval.id)
    assert {identifier for identifier, _ in plan.scope.sources} == {UUID(source["id"]), second}
    counts = {phase.table: phase.rows for phase in plan.phases}
    assert list(counts) == [
        "alert_matches",
        "failure_window_witnesses",
        "failure_window_snapshots",
        "failure_window_anchors",
        "rule_evaluations",
        "rule_tasks",
        "ingest_results",
        "window_admissions",
        "event_identity_candidates",
        "evaluation_jobs",
        "ingest_batches",
        "network_events",
    ]
    assert counts["alert_matches"] > 0
    assert counts["failure_window_witnesses"] == 5 * counts["failure_window_snapshots"]
    assert counts["network_events"] == 12

    successor = UUID(replay(sensor_env))
    assert successor not in {identifier for identifier, _ in plan.scope.sources}
    with recovery.snapshot(env.engine) as snapshot:
        original = recovery.capture_record(snapshot)
    with authorized(sensor_env, write=False) as context:
        context.session.execute(text("SET LOCAL TIME ZONE 'America/New_York'"))
        assert positive_erasure.review(context, approval.id) == plan
        session = context.session
        targets = positive_erasure.targets(plan.scope)
        order = {table.name: index for index, (table, _) in enumerate(targets)}
        assert list(order) == list(counts)
        inbound = set()
        for (_, child), constraints in (
            inspect(session.connection()).get_multi_foreign_keys().items()
        ):
            for fk in constraints:
                parent = fk["referred_table"]
                if parent in order:
                    inbound.add((child, parent))
                    assert child in order and order[child] < order[parent], (child, parent)
                    assert fk["options"].get("ondelete") == "RESTRICT"
                    assert "tenant_id" in fk["constrained_columns"]
                    assert "tenant_id" in fk["referred_columns"]

        assert {
            ("alert_matches", "rule_evaluations"),
            ("failure_window_witnesses", "failure_window_snapshots"),
            ("failure_window_snapshots", "failure_window_anchors"),
        } <= inbound
        scope, tenant = plan.scope, env.scope.tenant_id
        assert scope.receipt.id == approval.id
        table, predicate = targets[-1]
        with pytest.raises(IntegrityError) as pinned, session.begin_nested():
            remove_chunk(session, table, tenant, predicate)
        assert pinned.value.orig.sqlstate == "23001"
        savepoint = session.begin_nested()
        try:
            for table, predicate in targets:
                removed = remove_chunk(session, table, tenant, predicate)
                assert removed == counts[table.name] <= CHUNK_LIMIT
                assert not session.scalar(select(select(table).where(predicate).exists()))
            successor_count = session.scalar(
                select(func.count())
                .select_from(NetworkEvent)
                .where(
                    NetworkEvent.tenant_id == tenant, NetworkEvent.source_session_id == successor
                )
            )
            assert successor_count == 6
            assert positive_expiry.receipt(context, approval.id) == approval
            with pytest.raises(RecoveryBlocked, match="positive_evidence_expiry_mismatch"):
                expiry_evidence(session, tenant)
        finally:
            savepoint.rollback()

    with recovery.snapshot(env.engine) as restored:
        assert recovery.check_record(original, restored).positive_expiry_count == 1
    with authorized(sensor_env, write=False) as context:
        assert positive_erasure.review(context, approval.id) == plan


def test_erasable_scope_requires_a_same_tenant_administrator_and_approval(
    approval_scope, sensor_env
):
    env, values, _, _ = approval_scope
    source = {"id": str(values["review_source_id"])}
    approval = approve(sensor_env, source, intent(fetch(env.client, path(source))["timing"]))

    for role, tenant, identifier, code in (
        ("viewer", "lab-a", approval.id, 403),
        ("analyst", "lab-a", approval.id, 403),
        ("foreign", "lab-b", approval.id, 404),
        ("admin", "lab-a", uuid4(), 404),
    ):
        signin(env, role, tenant=tenant)
        with authorized(sensor_env, write=False) as context, pytest.raises(ApiError) as caught:
            positive_erasure.review(context, identifier)
        assert caught.value.status == code


def test_candidate_digest_changes_when_a_target_changes_without_changing_its_count(
    approval_scope, sensor_env
):
    env, values, _, _ = approval_scope
    source = {"id": str(values["review_source_id"])}
    approval = approve(sensor_env, source, intent(fetch(env.client, path(source))["timing"]))
    with authorized(sensor_env, write=False) as context:
        initial = positive_erasure.review(context, approval.id)
    with transaction(env.engine) as session:
        event = session.scalar(
            select(NetworkEvent)
            .where(
                NetworkEvent.tenant_id == env.scope.tenant_id,
                NetworkEvent.source_session_id == UUID(source["id"]),
            )
            .order_by(NetworkEvent.id)
            .limit(1)
        )
        assert event is not None
        event.origin_bytes = (event.origin_bytes or 0) + 1

    with authorized(sensor_env, write=False) as context:
        changed = positive_erasure.review(context, approval.id)
    assert changed.scope == initial.scope
    assert changed.retained_sha256 != initial.retained_sha256
    assert changed.sha256 != initial.sha256
    assert changed.phases[:-1] == initial.phases[:-1]
    assert changed.phases[-1].rows == initial.phases[-1].rows
    assert changed.phases[-1].sha256 != initial.phases[-1].sha256


def test_erasure_review_refuses_a_damaged_retired_component(approval_scope, sensor_env):
    env, values, _, _ = approval_scope
    source = {"id": str(values["review_source_id"])}
    approval = approve(sensor_env, source, intent(fetch(env.client, path(source))["timing"]))
    with transaction(env.engine) as session:
        assert session.scalar(
            delete(FailureWindowWitness)
            .where(
                FailureWindowWitness.tenant_id == env.scope.tenant_id,
                FailureWindowWitness.source_session_id == UUID(source["id"]),
                FailureWindowWitness.position == 0,
            )
            .returning(FailureWindowWitness.snapshot_id)
        )
    with authorized(sensor_env, write=False) as context, pytest.raises(ApiError) as caught:
        positive_erasure.review(context, approval.id)
    assert caught.value.status == 503
    assert caught.value.code == "retention_erasure_unavailable"
