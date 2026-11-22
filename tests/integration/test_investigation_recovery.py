"""Retirement coverage against real isolated PostgreSQL recovery snapshots."""

from datetime import timedelta
from hashlib import sha256
from uuid import UUID, uuid4

import pytest
from mediguard_api.db import transaction
from mediguard_api.detection.gap_models import SensorGapEpisode
from mediguard_api.detection.models import IncidentAlert, RuleEvaluation
from mediguard_api.detection.temporal_models import (
    FailureWindowSnapshot,
    FailureWindowWitness,
    WindowAdmission,
)
from mediguard_api.ingestion.models import NetworkEvent
from mediguard_api.investigations.models import (
    InvestigationHistory,
    InvestigationNote,
    InvestigationRetirement,
    ManualIncident,
    ManualIncidentAlert,
)
from mediguard_api.retention import recovery
from mediguard_api.retention.investigation_recovery import retirement_evidence
from mediguard_api.retention.recovery_record import RecoveryRecord, TenantRecord, read_record
from sqlalchemy import delete, select, text

from tests.integration import test_failure_windows as windows
from tests.integration.auth_support import mutation_headers, signin
from tests.integration.test_investigation_erasure import (
    PRIVATE_CONTENT,
    close_case,
    reviewed_request,
)
from tests.integration.test_investigation_expiry_review import set_days
from tests.integration.test_investigation_reads import ALERTS, INCIDENTS, fetch, prepare
from tests.integration.test_sensor_gaps import drain as gap_drain
from tests.integration.test_sensor_gaps import heartbeat
from tests.integration.test_source_completion import complete

pytestmark = pytest.mark.postgres


@pytest.fixture
def ready_cases(sensor_env):
    prepare(sensor_env, collide=True)
    assert heartbeat(sensor_env).status_code == 200
    assert gap_drain(sensor_env)
    env = sensor_env.auth
    headers = mutation_headers(signin(env))
    opened = env.client.post(
        INCIDENTS,
        headers=headers,
        json={"operation_id": str(uuid4()), "title": PRIVATE_CONTENT, "summary": PRIVATE_CONTENT},
    )
    assert opened.status_code == 200
    case = f"{INCIDENTS}/{opened.json()['incident_id']}"
    alert = fetch(env.client, ALERTS, kind="network")["items"][0]["id"]
    for version, suffix, contents in (
        (1, "notes", {"body": PRIVATE_CONTENT}),
        (2, "alerts", {"alert_kind": "network", "alert_id": alert, "rationale": PRIVATE_CONTENT}),
    ):
        response = env.client.post(
            f"{case}/{suffix}",
            params={"kind": "manual"},
            headers=headers,
            json={"operation_id": str(uuid4()), "expected_version": version, **contents},
        )
        assert response.status_code == 200, response.text
    items = fetch(env.client, INCIDENTS)["items"]
    cases = {row["kind"]: row["id"] for row in items}
    assert cases["sensor"] == cases["network"]
    for row in items:
        close_case(env, headers, row["kind"], row["id"], row["version"])
    assert set_days(env, headers, 0, 1).status_code == 200
    env.clock.now += timedelta(days=2)
    return env, cases, alert, mutation_headers(signin(env))


def retire_all(env, cases, headers):
    for kind, identifier in cases.items():
        post = env.client.post(
            f"{INCIDENTS}/{identifier}/retention-expiry",
            params={"kind": kind},
            headers=headers,
            json=reviewed_request(env, kind, identifier),
        )
        assert post.status_code == 200, post.text
        receipt = post.json()
        path = f"{INCIDENTS}/{identifier}/retention-expiry/operations/{receipt['operation_id']}"
        assert fetch(env.client, path, kind=kind) == receipt
        if kind in {"sensor", "network"}:
            other = "network" if kind == "sensor" else "sensor"
            assert cases[other] == identifier
            assert env.client.get(path, params={"kind": other}).status_code == 404


def version_six(record):
    return RecoveryRecord(
        version=6,
        tenants=tuple(
            TenantRecord.model_validate(
                t.model_dump(
                    exclude={
                        "investigation_retirement_count",
                        "positive_expiry_count",
                        "positive_expiry_sha256",
                        "investigation_retirement_sha256",
                    }
                )
            )
            for t in record.tenants
        ),
    )


def test_retirement_record_exactly_covers_three_typed_cases(ready_cases):
    env, cases, _, headers = ready_cases
    with recovery.snapshot(env.engine) as before:
        previous = recovery.capture_record(before)
        retire_all(env, cases, headers)
        with recovery.snapshot(env.engine) as reference, recovery.snapshot(env.engine) as restored:
            restored.execute(text("SET LOCAL TIME ZONE 'America/New_York'"))
            trusted = recovery.capture_record(reference)
            encoded = trusted.canonical_bytes()
            assert trusted.version == 9 and PRIVATE_CONTENT.encode() not in encoded
            assert restored is not reference
            assert recovery.capture_record(restored).canonical_bytes() == encoded
            parsed = read_record(encoded, sha256(encoded).hexdigest())
            assert recovery.check_record(parsed, restored).investigation_retirement_count == 3
            assert recovery.check_coverage(reference, restored).investigation_retirement_count == 3
            for compare, source in (
                (recovery.check_coverage, reference),
                (recovery.check_record, parsed),
            ):
                with pytest.raises(
                    recovery.RecoveryBlocked, match="missing_investigation_retirement_receipt"
                ):
                    compare(source, before)
            assert (
                recovery.check_record(version_six(previous), before).investigation_retirement_count
                == 0
            )
            legacy = version_six(parsed)
            for snapshot in (before, restored):
                with pytest.raises(
                    recovery.RecoveryBlocked, match="investigation_retirement_record_required"
                ):
                    recovery.check_record(legacy, snapshot)


@pytest.mark.parametrize(
    ("change", "failure"),
    [
        ("receipt", "investigation_retirement_audit_mismatch"),
        ("restored_content", "investigation_retirement_content_mismatch"),
        ("note", "investigation_retirement_content_mismatch"),
        ("attachment", "investigation_retirement_content_mismatch"),
        ("history", "investigation_retirement_history_mismatch"),
        ("detector_membership", "investigation_retirement_detector_mismatch"),
    ],
)
def test_recovery_blocks_corruption_after_retirement(ready_cases, change, failure):
    env, cases, alert_id, headers = ready_cases
    retire_all(env, cases, headers)
    tenant = env.scope.tenant_id
    identifier = UUID(cases["manual"])
    with recovery.snapshot(env.engine) as reference:
        record = recovery.capture_record(reference)
        with transaction(env.engine) as session:
            if change == "receipt":
                marker = session.get(InvestigationRetirement, (tenant, "manual", identifier))
                marker.age_basis_at -= timedelta(microseconds=1)
            elif change == "restored_content":
                session.get(ManualIncident, identifier).summary = PRIVATE_CONTENT
            elif change == "note":
                entry = session.scalar(
                    select(InvestigationHistory).where(
                        InvestigationHistory.tenant_id == tenant,
                        InvestigationHistory.kind == "manual",
                        InvestigationHistory.incident_id == identifier,
                        InvestigationHistory.action == "noted",
                    )
                )
                session.add(
                    InvestigationNote(
                        tenant_id=tenant,
                        kind="manual",
                        incident_id=identifier,
                        actor_id=entry.actor_id,
                        actor_name="Fictional actor",
                        operation_id=entry.operation_id,
                        history_id=entry.id,
                        version=entry.version,
                        body=PRIVATE_CONTENT,
                        created_at=entry.created_at,
                    )
                )
            elif change == "attachment":
                entry = session.scalar(
                    select(InvestigationHistory).where(
                        InvestigationHistory.tenant_id == tenant,
                        InvestigationHistory.kind == "manual",
                        InvestigationHistory.incident_id == identifier,
                        InvestigationHistory.action == "attached",
                    )
                )
                session.add(
                    ManualIncidentAlert(
                        tenant_id=tenant,
                        case_id=identifier,
                        kind="network",
                        alert_id=UUID(alert_id),
                        network_id=UUID(alert_id),
                        history_id=entry.id,
                    )
                )
            elif change == "history":
                history = session.scalar(
                    select(InvestigationHistory).where(
                        InvestigationHistory.tenant_id == tenant,
                        InvestigationHistory.kind == "manual",
                        InvestigationHistory.incident_id == identifier,
                        InvestigationHistory.version == 2,
                    )
                )
                session.delete(history)
            else:
                session.execute(
                    delete(IncidentAlert).where(
                        IncidentAlert.tenant_id == tenant,
                        IncidentAlert.incident_id == UUID(cases["network"]),
                    )
                )
        with recovery.snapshot(env.engine) as candidate:
            for compare, args in (
                (recovery.capture_record, (candidate,)),
                (recovery.check_record, (record, candidate)),
                (recovery.check_coverage, (reference, candidate)),
            ):
                with pytest.raises(recovery.RecoveryBlocked, match=failure):
                    compare(*args)


def test_trusted_record_detects_loss_of_sensor_episode_recovery(ready_cases):
    env, cases, _, headers = ready_cases
    retire_all(env, cases, headers)
    with recovery.snapshot(env.engine) as reference:
        record = recovery.capture_record(reference)
        with transaction(env.engine) as session:
            episode = session.scalar(
                select(SensorGapEpisode).where(SensorGapEpisode.tenant_id == env.scope.tenant_id)
            )
            assert episode is not None and episode.recovery_at is not None
            episode.recovery_heartbeat_id = episode.recovery_sequence = episode.recovery_at = None
        with recovery.snapshot(env.engine) as candidate:
            assert recovery.capture_record(candidate).canonical_bytes() != record.canonical_bytes()
            for verify, trusted in (
                (recovery.check_record, record),
                (recovery.check_coverage, reference),
            ):
                with pytest.raises(
                    recovery.RecoveryBlocked, match="investigation_retirement_receipt_mismatch"
                ):
                    verify(trusted, candidate)


@pytest.mark.parametrize("changed", ["responder_port", "reason", "observed_at"])
def test_unreadable_original_network_match_blocks_retirement_recovery(ready_cases, changed):
    env, cases, alert_id, headers = ready_cases
    retire_all(env, cases, headers)
    path = f"{ALERTS}/{alert_id}/evidence"
    original = fetch(env.client, path, kind="network")
    match = original["items"][0]
    with recovery.snapshot(env.engine) as reference:
        record = recovery.capture_record(reference)
        with transaction(env.engine) as session:
            event = session.scalar(
                select(NetworkEvent).where(
                    NetworkEvent.tenant_id == env.scope.tenant_id,
                    NetworkEvent.id == UUID(match["event"]["id"]),
                )
            )
            assert event is not None
            if changed == "responder_port":
                event.responder_port = (event.responder_port + 1) % 65536
            elif changed == "observed_at":
                event.observed_at += timedelta(hours=1)
            else:
                evaluation = session.scalar(
                    select(RuleEvaluation).where(
                        RuleEvaluation.tenant_id == env.scope.tenant_id,
                        RuleEvaluation.id == UUID(match["evaluation_id"]),
                    )
                )
                assert evaluation is not None and evaluation.reason != "failure_threshold"
                evaluation.reason = "failure_threshold"
        unavailable = env.client.get(path, params={"kind": "network"})
        assert (
            unavailable.status_code == 503
            and unavailable.json()["error"]["code"] == "evidence_unavailable"
        )
        with recovery.snapshot(env.engine) as candidate:
            for compare, args in (
                (recovery.capture_record, (candidate,)),
                (recovery.check_record, (record, candidate)),
                (recovery.check_coverage, (reference, candidate)),
            ):
                with pytest.raises(
                    recovery.RecoveryBlocked, match="investigation_retirement_detector_mismatch"
                ):
                    compare(*args)


@pytest.fixture
def retired_failure_window(sensor_env):
    source = windows.prepare(sensor_env)
    inputs = windows.records("failures")
    windows.accept(sensor_env, source, inputs[1:])
    windows.drain(sensor_env)
    windows.accept(sensor_env, source, inputs[:1])
    assert complete(sensor_env, source).status_code == 200
    windows.drain(sensor_env)
    env = sensor_env.auth
    headers = mutation_headers(signin(env))
    case = fetch(env.client, INCIDENTS, kind="network")["items"][0]
    close_case(env, headers, "network", case["id"], case["version"])
    assert set_days(env, headers, 0, 1).status_code == 200
    env.clock.now += timedelta(days=2)
    headers = mutation_headers(signin(env))
    approved = env.client.post(
        f"{INCIDENTS}/{case['id']}/retention-expiry",
        params={"kind": "network"},
        headers=headers,
        json=reviewed_request(env, "network", case["id"]),
    )
    assert approved.status_code == 200
    alert = fetch(env.client, ALERTS, kind="network", rule_id="NET-003")["items"][0]
    return env, alert["id"]


def test_retired_failure_window_requires_original_match_admission(retired_failure_window):
    env, alert_id = retired_failure_window
    path = f"{ALERTS}/{alert_id}/evidence"
    original = fetch(env.client, path, kind="network")["items"][0]["event"]
    with recovery.snapshot(env.engine) as reference:
        record = recovery.capture_record(reference)
        with transaction(env.engine) as session:
            admission = session.scalar(
                select(WindowAdmission).where(
                    WindowAdmission.tenant_id == env.scope.tenant_id,
                    WindowAdmission.event_id == UUID(original["id"]),
                    WindowAdmission.source_session_id == UUID(original["source_session_id"]),
                )
            )
            assert admission is not None
            admission.status = "late_excluded"
        response = env.client.get(path, params={"kind": "network"})
        assert response.status_code == 503
        assert response.json()["error"]["code"] == "evidence_unavailable"
        with recovery.snapshot(env.engine) as candidate:
            for compare, args in (
                (recovery.capture_record, (candidate,)),
                (recovery.check_record, (record, candidate)),
                (recovery.check_coverage, (reference, candidate)),
            ):
                with pytest.raises(
                    recovery.RecoveryBlocked, match="investigation_retirement_detector_mismatch"
                ):
                    compare(*args)


def test_retired_failure_window_recovery_rejects_missing_snapshot_witness(retired_failure_window):
    env, alert_id = retired_failure_window
    path = f"{ALERTS}/{alert_id}/failure-snapshots"
    original = fetch(env.client, path, kind="network")["items"][0]
    assert len(original["witnesses"]) == 5
    with recovery.snapshot(env.engine) as reference:
        record = recovery.capture_record(reference)
        with transaction(env.engine) as session:
            session.execute(
                delete(FailureWindowWitness).where(
                    FailureWindowWitness.tenant_id == env.scope.tenant_id,
                    FailureWindowWitness.snapshot_id == UUID(original["id"]),
                    FailureWindowWitness.position == 0,
                )
            )
        response = env.client.get(path, params={"kind": "network"})
        assert response.status_code == 503
        assert response.json()["error"]["code"] == "evidence_unavailable"
        with recovery.snapshot(env.engine) as candidate:
            for compare, args in (
                (recovery.capture_record, (candidate,)),
                (recovery.check_record, (record, candidate)),
                (recovery.check_coverage, (reference, candidate)),
            ):
                with pytest.raises(
                    recovery.RecoveryBlocked, match="investigation_retirement_detector_mismatch"
                ):
                    compare(*args)


@pytest.mark.parametrize("change", ["witness_time", "earlier_snapshot"])
def test_format_eight_binds_every_original_window_snapshot(retired_failure_window, change):
    env, alert_id = retired_failure_window
    path = f"{ALERTS}/{alert_id}/failure-snapshots"
    originals = fetch(env.client, path, kind="network")["items"]
    latest = next(item for item in originals if item["qualifying_count"] == 6)
    earlier = next(
        item
        for item in originals
        if item["evaluation_id"] == latest["evaluation_id"] and item["qualifying_count"] == 5
    )
    tenant = env.scope.tenant_id
    with recovery.snapshot(env.engine) as reference:
        reference.execute(text("SET LOCAL TIME ZONE 'America/New_York'"))
        trusted = recovery.capture_record(reference)
        legacy = RecoveryRecord(
            version=7,
            tenants=tuple(
                TenantRecord.model_validate(
                    entry.model_dump(
                        exclude={
                            "positive_expiry_count",
                            "positive_expiry_sha256",
                            "investigation_retirement_sha256",
                        }
                    )
                    | {
                        "investigation_retirement_sha256": recovery._binding_digest(
                            retirement_evidence(
                                reference, entry.tenant_id, bind_failure_history=False
                            )
                        )
                    }
                )
                for entry in trusted.tenants
            ),
        )
        with recovery.snapshot(env.engine) as matching:
            encoded = trusted.canonical_bytes()
            assert recovery.capture_record(matching).canonical_bytes() == encoded
            assert recovery.check_record(
                read_record(encoded, sha256(encoded).hexdigest()), matching
            )
            assert recovery.check_record(legacy, matching).investigation_retirement_count == 1
        with transaction(env.engine) as session:
            if change == "witness_time":
                witness = session.get(NetworkEvent, UUID(latest["witnesses"][0]["id"]))
                assert witness is not None and witness.tenant_id == tenant
                witness.observed_at += timedelta(microseconds=1)
            else:
                session.execute(
                    delete(FailureWindowWitness).where(
                        FailureWindowWitness.tenant_id == tenant,
                        FailureWindowWitness.snapshot_id == UUID(earlier["id"]),
                    )
                )
                session.execute(
                    delete(FailureWindowSnapshot).where(
                        FailureWindowSnapshot.tenant_id == tenant,
                        FailureWindowSnapshot.id == UUID(earlier["id"]),
                    )
                )
        assert fetch(env.client, path, kind="network")["items"] != originals
        with recovery.snapshot(env.engine) as candidate:
            # The older record still compares the original format 7 scope.
            assert recovery.check_record(legacy, candidate).investigation_retirement_count == 1
            for compare, baseline in (
                (recovery.check_record, trusted),
                (recovery.check_coverage, reference),
            ):
                with pytest.raises(
                    recovery.RecoveryBlocked, match="investigation_retirement_receipt_mismatch"
                ):
                    compare(baseline, candidate)
