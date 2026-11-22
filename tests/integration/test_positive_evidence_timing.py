"""The positive retention period uses verified retained facts and exact server time."""

import re
from datetime import datetime, timedelta
from uuid import UUID, uuid4

import pytest
from mediguard_api.db import transaction
from mediguard_api.detection.models import RuleEvaluation
from mediguard_api.detection.temporal_models import FailureWindowSnapshot, FailureWindowWitness
from mediguard_api.investigations.models import InvestigationRetirement
from mediguard_contracts.fixture_catalog import reviewed_input
from sqlalchemy import delete, select, update

from tests.integration.auth_support import mutation_headers, signin
from tests.integration.test_failure_windows import accept, drain, records
from tests.integration.test_ingestion import body, send
from tests.integration.test_investigation_reads import ALERTS, fetch
from tests.integration.test_investigation_recovery import (
    retired_failure_window as retired_failure_window,
)
from tests.integration.test_positive_evidence_review import path
from tests.integration.test_retention_api import POLICY
from tests.integration.test_source_completion import complete
from tests.integration.test_source_sessions import register

pytestmark = pytest.mark.postgres


@pytest.fixture
def timing_case(retired_failure_window):
    env, alert = retired_failure_window
    evidence = fetch(env.client, f"{ALERTS}/{alert}/evidence", kind="network")
    source = {"id": evidence["items"][0]["event"]["source_session_id"]}
    review = fetch(env.client, path(source))
    assert review["timing"] == {
        "status": "policy_disabled",
        "policy_version": 1,
        "retention_days": None,
        "age_basis_at": None,
        "eligible_at": None,
        "component_sha256": None,
    }
    approved = env.client.patch(
        POLICY,
        headers=mutation_headers(signin(env)),
        json={
            "version": 1,
            "positive_evidence_days": 1,
            "rationale": "Review the verified positive evidence expiry clock",
        },
    )
    assert approved.status_code == 200, approved.text
    return env, source, alert


def test_exact_timing_counts_later_duplicate_receipts_without_arming_cleanup(
    timing_case, sensor_env
):
    env, source, _ = timing_case
    review = fetch(env.client, path(source))
    timing = review["timing"]
    assert timing["status"] == "age_not_reached"
    assert timing["retention_days"] == 1 and timing["policy_version"] == 2
    retirement_time = env.clock()
    assert datetime.fromisoformat(timing["age_basis_at"]) == retirement_time
    limit = retirement_time + timedelta(days=1)
    assert datetime.fromisoformat(timing["eligible_at"]) == limit
    env.clock.now = limit - timedelta(microseconds=1)
    signin(env)
    assert fetch(env.client, path(source))["timing"]["status"] == "age_not_reached"
    env.clock.now = limit
    assert fetch(env.client, path(source))["timing"]["status"] == "age_reached"
    assert (
        env.client.post(path(source), headers=mutation_headers(signin(env)), json={}).status_code
        == 405
    )

    full_source = fetch(env.client, path(source))
    assert full_source["source_count"] == 1
    replay = accept(sensor_env, source, records("failures"))
    assert replay["duplicate_count"] == 6 and replay["accepted_count"] == 0
    later = fetch(env.client, path(source))["timing"]
    assert later["status"] == "age_not_reached"
    assert datetime.fromisoformat(later["age_basis_at"]) == limit
    assert datetime.fromisoformat(later["eligible_at"]) == limit + timedelta(days=1)


def test_component_binding_changes_for_a_distinct_receipt_at_the_same_clock(
    timing_case, sensor_env
):
    env, source, _ = timing_case
    before = fetch(env.client, path(source))
    proof = before["timing"]["component_sha256"]
    assert re.fullmatch(r"[a-f0-9]{64}", proof)
    assert fetch(env.client, path(source)) == before

    payload = body(source, records=records("failures"))
    replay = send(sensor_env, payload)
    assert replay.status_code == 200, replay.text
    assert replay.json()["duplicate_count"] == 6 and replay.json()["accepted_count"] == 0
    after = fetch(env.client, path(source))
    acknowledgment = send(sensor_env, payload)
    assert acknowledgment.status_code == 200 and acknowledgment.json() == replay.json()
    assert fetch(env.client, path(source)) == after
    new_proof = after["timing"].pop("component_sha256")
    assert re.fullmatch(r"[a-f0-9]{64}", new_proof) and new_proof != proof
    before["timing"].pop("component_sha256")
    assert after == before

    env.clock.now = datetime.fromisoformat(after["timing"]["eligible_at"])
    signin(env)
    elapsed = fetch(env.client, path(source))["timing"]
    assert elapsed["status"] == "age_reached"
    assert elapsed["component_sha256"] == new_proof

    # A reapproval changes the review version even when the positive period is unchanged.
    status = env.client.patch(
        POLICY,
        headers=mutation_headers(signin(env)),
        json={
            "version": 2,
            "completed_source_days": 2,
            "rationale": "Approve an unrelated period in the same policy revision",
        },
    )
    assert status.status_code == 200, status.text
    current = fetch(env.client, path(source))["timing"]
    assert current["policy_version"] == 3 and current["eligible_at"] == elapsed["eligible_at"]
    assert current["component_sha256"] != new_proof


def test_missing_negative_work_blocks_positive_timing_after_finalization(timing_case):
    env, source, _ = timing_case
    tenant = env.scope.tenant_id
    with transaction(env.engine) as session:
        one = session.scalar(
            select(RuleEvaluation.id)
            .where(RuleEvaluation.tenant_id == tenant, RuleEvaluation.rule_id == "NET-001")
            .limit(1)
        )
        assert one is not None
        session.execute(
            delete(RuleEvaluation).where(
                RuleEvaluation.tenant_id == tenant, RuleEvaluation.id == one
            )
        )
    review = fetch(env.client, path(source))
    assert review["unfinalized_source_count"] == 1
    assert review["timing"]["status"] == "source_work_incomplete"
    assert review["timing"]["age_basis_at"] is None and review["timing"]["eligible_at"] is None


@pytest.mark.parametrize("damage", ["witness", "retirement"])
def test_timing_refuses_damaged_original_evidence(timing_case, damage):
    env, source, alert = timing_case
    tenant = env.scope.tenant_id
    originals = fetch(env.client, f"{ALERTS}/{alert}/failure-snapshots", kind="network")
    with transaction(env.engine) as session:
        if damage == "witness":
            session.execute(
                delete(FailureWindowWitness).where(
                    FailureWindowWitness.tenant_id == tenant,
                    FailureWindowWitness.snapshot_id == UUID(originals["items"][0]["id"]),
                    FailureWindowWitness.position == 0,
                )
            )
        else:
            row = session.scalar(
                select(InvestigationRetirement).where(InvestigationRetirement.tenant_id == tenant)
            )
            assert row is not None
            row.age_basis_at -= timedelta(microseconds=1)
    response = env.client.get(path(source))
    assert response.status_code == 503, response.text
    assert response.json()["error"]["code"] == "retention_evidence_unavailable"


def test_later_source_in_retired_group_restarts_component_age(timing_case, sensor_env):
    env, source, _ = timing_case
    elapsed = env.clock() + timedelta(days=1)
    env.clock.now = elapsed
    signin(env)
    assert fetch(env.client, path(source))["timing"]["status"] == "age_reached"

    descriptor, _ = reviewed_input("metadata-v1-failures")
    registered = register(
        sensor_env,
        fixture_id=descriptor.fixture_id,
        manifest_sha256=descriptor.manifest_sha256,
        content_sha256=descriptor.content_sha256,
        simulation_run_id=str(uuid4()),
    )
    assert registered.status_code == 200, registered.text
    later = registered.json()["source"]
    accept(sensor_env, later, records("failures"))
    assert drain(sensor_env)
    incomplete = fetch(env.client, path(source))
    assert incomplete["source_count"] == 2
    assert incomplete["timing"]["status"] == "source_work_incomplete"
    assert complete(sensor_env, later).status_code == 200
    assert drain(sensor_env)
    review = fetch(env.client, path(source))
    assert review["unretired_network_count"] == 0 and review["unfinalized_source_count"] == 0
    assert review["timing"]["status"] == "age_not_reached"
    assert datetime.fromisoformat(review["timing"]["age_basis_at"]) == elapsed
    assert fetch(env.client, path(later)) == {**review, "source_session_id": later["id"]}


def test_future_snapshot_timestamp_refuses_timing_instead_of_guessing(timing_case):
    env, source, _ = timing_case
    with transaction(env.engine) as session:
        session.execute(
            update(FailureWindowSnapshot)
            .where(
                FailureWindowSnapshot.tenant_id == env.scope.tenant_id,
                FailureWindowSnapshot.source_session_id == UUID(source["id"]),
            )
            .values(recorded_at=env.clock() + timedelta(microseconds=1))
        )
    response = env.client.get(path(source))
    assert response.status_code == 503, response.text
    assert response.json()["error"]["code"] == "clock_not_ready"
