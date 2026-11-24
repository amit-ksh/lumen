"""NET-004 through reviewed ingestion, durable workers and investigator reads."""

from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from pathlib import Path
from threading import Barrier
from uuid import UUID, uuid4

import pytest
from alembic import command
from mediguard_api.audit.service import verify_chain
from mediguard_api.baselines.models import Baseline
from mediguard_api.baselines.schemas import BaselinePublish
from mediguard_api.baselines.service import publish_baseline
from mediguard_api.db import transaction
from mediguard_api.detection import worker
from mediguard_api.detection.models import AlertMatch, RuleDefinition, RuleEvaluation, RuleTask
from mediguard_api.detection.rules import CATALOG, spec_digest
from mediguard_api.ingestion import service as ingest_service
from mediguard_api.ingestion.models import NetworkEvent
from mediguard_api.retention import recovery
from mediguard_api.retention.eligibility import source_eligibility
from mediguard_api.retention.models import RetentionPolicyRevision
from mediguard_contracts.fixture_catalog import approved_fixtures, reviewed_input
from sqlalchemy import func, select, update

from tests.conftest import migration_config
from tests.integration.auth_support import mutation_headers, signin
from tests.integration.test_event_snapshots import configuration
from tests.integration.test_failure_windows import drain
from tests.integration.test_ingestion import body, row, send, source_time
from tests.integration.test_investigation_erasure import close_case, reviewed_request
from tests.integration.test_investigation_expiry_review import set_days
from tests.integration.test_investigation_reads import INCIDENTS, fetch
from tests.integration.test_retention_storage import policy_values
from tests.integration.test_source_completion import complete
from tests.integration.test_source_sessions import register

pytestmark = pytest.mark.postgres


def prepare(env, *, limit="500", fixture_id="metadata-v1-volume"):
    fixture = next(item for item in approved_fixtures() if item.fixture_id == fixture_id)
    response = register(
        env,
        fixture_id=fixture.fixture_id,
        manifest_sha256=fixture.manifest_sha256,
        content_sha256=fixture.content_sha256,
    )
    assert response.status_code == 200, response.text
    source = response.json()["source"]
    devices, _ = configuration(env, source)
    with transaction(env.auth.engine) as session:
        policy = publish_baseline(
            session,
            env.auth.scope,
            env.auth.ids["admin"],
            devices[0],
            UUID(env.segment["id"]),
            BaselinePublish(
                expected_version=1,
                peers=[{"address": "198.51.100.20"}],
                services=[{"transport": "tcp", "port": 443}],
                connection_byte_limit=limit,
                rationale="Approved fictional per-connection recorded byte limit",
            ),
            source_time(source) - timedelta(seconds=9),
            uuid4(),
        )
    _, records = reviewed_input(fixture_id)
    raw = Path("data/fixtures/metadata-v1/" + fixture_id.removeprefix("metadata-v1-") + ".jsonl")
    payload = body(
        source,
        records=[
            row(line, key)
            for (key, _), line in zip(
                records, raw.read_text(encoding="utf-8").splitlines(), strict=True
            )
        ],
    )
    return source, policy, payload


def volume_alert(env):
    response = env.auth.client.get("/api/v1/alerts", params={"rule_id": "NET-004"})
    assert response.status_code == 200, response.text
    alerts = response.json()["items"]
    assert len(alerts) == 1
    return alerts[0]


def evidence(env, identifier):
    return env.auth.client.get(
        "/api/v1/alerts/" + identifier + "/evidence", params={"kind": "network"}
    )


def test_original_limit_drives_exact_worker_results_and_replay(sensor_env):
    env = sensor_env
    source, policy, payload = prepare(env)
    assert send(env, payload).status_code == 200
    # A newer approved limit must not replace the revision already captured by ingestion.
    with transaction(env.auth.engine) as session:
        publish_baseline(
            session,
            env.auth.scope,
            env.auth.ids["admin"],
            session.scalar(
                select(Baseline.device_id).where(
                    Baseline.tenant_id == env.auth.scope.tenant_id,
                    Baseline.id == policy.baseline_id,
                )
            ),
            UUID(env.segment["id"]),
            BaselinePublish(
                expected_version=2,
                peers=[],
                services=[],
                connection_byte_limit=str(2**63 - 1),
                rationale="Later approval must not rewrite original detector evidence",
            ),
            env.auth.clock(),
            uuid4(),
        )
    assert drain(env)
    with transaction(env.auth.engine) as session:
        results = session.execute(
            select(NetworkEvent.stable_record_key, RuleEvaluation.outcome, RuleEvaluation.reason)
            .join(
                RuleEvaluation,
                (RuleEvaluation.tenant_id == NetworkEvent.tenant_id)
                & (RuleEvaluation.event_id == NetworkEvent.id),
            )
            .where(
                NetworkEvent.tenant_id == env.auth.scope.tenant_id,
                RuleEvaluation.rule_id == "NET-004",
            )
        ).all()
        assert {key: (outcome, reason) for key, outcome, reason in results} == {
            "volume-001": ("not_matched", "within_connection_byte_limit"),
            "volume-002": ("not_matched", "within_connection_byte_limit"),
            "volume-003": ("not_matched", "within_connection_byte_limit"),
            "volume-004": ("matched", "connection_byte_limit_exceeded"),
            "volume-005": ("not_applicable", "connection_counters_unavailable"),
            "volume-006": ("matched", "connection_byte_limit_exceeded"),
        }
        assert session.scalar(select(func.count()).select_from(RuleTask)) == 27
        assert session.scalar(select(func.count()).select_from(AlertMatch)) == 2
    alert = volume_alert(env)
    assert alert["title"] == "Recorded connection volume exceeded approved limit"
    assert alert["severity"] == "medium" and alert["identity_confidence"] == "high"
    assert alert["evidence_confidence"] == "high" and alert["match_count"] == 2
    response = evidence(env, alert["id"])
    assert response.status_code == 200, response.text
    facts = response.json()["items"]
    assert {item["event"]["baseline_revision_id"] for item in facts} == {str(policy.id)}
    assert {tuple(item["volume"].values()) for item in facts} == {
        ("200", "301", "500"),
        (str(2**63 - 1), str(2**63 - 1), "500"),
    }
    assert send(env, payload).json()["accepted_count"] == 7
    assert send(env, {**payload, "batch_id": str(uuid4())}).json()["duplicate_count"] == 7
    assert drain(env) == []
    assert evidence(env, alert["id"]).json() == response.json()


@pytest.mark.parametrize("role", ["admin", "analyst", "viewer", "foreign"])
def test_volume_evidence_respects_original_role_and_tenant_boundary(sensor_env, role):
    env = sensor_env
    _, _, payload = prepare(env)
    assert send(env, payload).status_code == 200
    drain(env)
    alert = volume_alert(env)
    signin(env.auth, role, **({"tenant": "lab-b"} if role == "foreign" else {}))
    response = evidence(env, alert["id"])
    if role == "foreign":
        assert response.status_code == 404
    else:
        assert response.status_code == 200, response.text
        for item in response.json()["items"]:
            assert (item["volume"] is None) == (role == "viewer")
            assert "origin_bytes" not in item["event"]
        if role == "viewer":
            assert "origin_bytes" not in response.text
            assert env.auth.client.get("/api/v1/events").status_code == 403


@pytest.mark.parametrize("counter", [None, 0, 300])
def test_positive_volume_read_refuses_missing_or_nonmatching_counter(sensor_env, counter):
    env = sensor_env
    _, _, payload = prepare(env)
    assert send(env, payload).status_code == 200
    drain(env)
    alert = volume_alert(env)
    with transaction(env.auth.engine) as session:
        session.execute(
            update(NetworkEvent)
            .where(
                NetworkEvent.tenant_id == env.auth.scope.tenant_id,
                NetworkEvent.stable_record_key == "volume-004",
            )
            .values(response_bytes=counter)
        )
    response = evidence(env, alert["id"])
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "evidence_unavailable"


@pytest.mark.parametrize("limit,task_count", [(None, 4), ("500", 5)])
def test_completed_source_keeps_its_original_policy_task_contract(sensor_env, limit, task_count):
    env = sensor_env
    source, _, payload = prepare(env, limit=limit, fixture_id="metadata-v1-normal")
    assert send(env, payload).status_code == 200
    assert complete(env, source).status_code == 200
    drain(env)
    with transaction(env.auth.engine) as session:
        assert session.scalar(select(func.count()).select_from(RuleTask)) == task_count
        session.add(RetentionPolicyRevision(**policy_values(env.auth)))
    env.auth.clock.now += timedelta(days=31)
    with transaction(env.auth.engine) as session:
        result = source_eligibility(session, env.auth.scope, UUID(source["id"]), env.auth.clock())
        assert result.reason == "eligible"


def test_unused_catalog_rolls_back_but_recorded_volume_task_refuses(sensor_env):
    env = sensor_env
    with env.auth.engine.begin() as connection:
        command.downgrade(migration_config(connection), "0031_baseline_connection_limit")
        command.upgrade(migration_config(connection), "head")
        command.check(migration_config(connection))
    _, _, payload = prepare(env)
    assert send(env, payload).status_code == 200
    drain(env)
    with pytest.raises(RuntimeError, match="Recorded volume detection"):
        with env.auth.engine.begin() as connection:
            command.downgrade(migration_config(connection), "0031_baseline_connection_limit")
    with transaction(env.auth.engine) as session:
        assert (
            session.scalar(
                select(func.count()).select_from(RuleTask).where(RuleTask.rule_id == "NET-004")
            )
            == 6
        )


def test_catalog_is_frozen_and_legacy_sources_ignore_unused_volume_definition(sensor_env):
    env = sensor_env
    source, _, payload = prepare(env, limit=None, fixture_id="metadata-v1-normal")
    with transaction(env.auth.engine) as session:
        assert {
            item.rule_id: item.spec_sha256 for item in session.scalars(select(RuleDefinition))
        } == {str(spec["rule_id"]): spec_digest(spec) for spec in CATALOG}
        # A missing optional definition must not block an old-policy source.
        session.execute(
            update(RuleDefinition).where(RuleDefinition.rule_id == "NET-004").values(spec_json="{}")
        )
    assert send(env, payload).status_code == 200
    assert complete(env, source).status_code == 200
    drain(env)
    with transaction(env.auth.engine) as session:
        session.add(RetentionPolicyRevision(**policy_values(env.auth)))
    env.auth.clock.now += timedelta(days=31)
    with transaction(env.auth.engine) as session:
        assert (
            source_eligibility(session, env.auth.scope, UUID(source["id"]), env.auth.clock()).reason
            == "eligible"
        )


def test_concurrent_workers_and_expired_lease_create_one_volume_consequence(sensor_env):
    env = sensor_env
    _, _, payload = prepare(env)
    assert send(env, payload).status_code == 200
    # Finish dispatch first so the race selects distinct volume matches in one alert bucket.
    for _ in range(7):
        lease = worker.claim(env.auth.engine, env.auth.scope, "dispatch", env.auth.clock())
        assert lease is not None and worker.complete(env.auth.engine, lease, env.auth.clock)
    with transaction(env.auth.engine) as session:
        positives = select(NetworkEvent.id).where(
            NetworkEvent.tenant_id == env.auth.scope.tenant_id,
            NetworkEvent.stable_record_key.in_(("volume-004", "volume-006")),
        )
        session.execute(
            update(RuleTask)
            .where(
                RuleTask.tenant_id == env.auth.scope.tenant_id,
            )
            .values(available_at=env.auth.clock() + timedelta(days=1))
        )
        session.execute(
            update(RuleTask)
            .where(
                RuleTask.tenant_id == env.auth.scope.tenant_id,
                RuleTask.rule_id == "NET-004",
                RuleTask.event_id.in_(positives),
            )
            .values(available_at=env.auth.clock())
        )
    stale = worker.claim(env.auth.engine, env.auth.scope, "rule", env.auth.clock())
    assert stale is not None
    env.auth.clock.now += timedelta(seconds=61)
    with ThreadPoolExecutor(max_workers=2) as pool:
        leases = list(
            pool.map(
                lambda _: worker.claim(env.auth.engine, env.auth.scope, "rule", env.auth.clock()),
                range(2),
            )
        )
    assert all(lease is not None for lease in leases)
    assert len({lease.id for lease in leases}) == 2
    with ThreadPoolExecutor(max_workers=2) as pool:
        assert all(
            pool.map(lambda lease: worker.complete(env.auth.engine, lease, env.auth.clock), leases)
        )
    with pytest.raises(worker.LeaseLost):
        worker.complete(env.auth.engine, stale, env.auth.clock)
    assert volume_alert(env)["match_count"] == 2
    with transaction(env.auth.engine) as session:
        assert session.scalar(select(func.count()).select_from(AlertMatch)) == 2
        assert session.scalar(select(func.count()).select_from(RuleEvaluation)) == 2


def test_later_volume_match_preserves_human_resolution_and_pins_source(sensor_env, monkeypatch):
    env = sensor_env
    source, _, payload = prepare(env)
    first = {**payload, "records": [payload["records"][3]]}
    digests = []
    digest = ingest_service.record_digest

    def count_digest(record):
        digests.append(1)
        return digest(record)

    with monkeypatch.context() as patch:
        patch.setattr(ingest_service, "record_digest", count_digest)
        assert send(env, first).status_code == 200
    assert len(digests) == 2, "Compute only the request and its corresponding reviewed digest"
    drain(env)
    case = fetch(env.auth.client, INCIDENTS, kind="network")["items"][0]
    headers = mutation_headers(signin(env.auth))
    close_case(env.auth, headers, "network", case["id"], case["version"])
    closed = fetch(env.auth.client, INCIDENTS + "/" + case["id"], kind="network")
    assert send(env, {**payload, "batch_id": str(uuid4())}).status_code == 200
    assert complete(env, source).status_code == 200
    drain(env)
    after = fetch(env.auth.client, INCIDENTS + "/" + case["id"], kind="network")
    assert after["status"] == "resolved"
    for field in ("version", "status", "assigned_user_id", "resolved_at", "resolution_reason"):
        assert after[field] == closed[field]
    assert after["last_seen_at"] > closed["last_seen_at"]
    assert volume_alert(env)["match_count"] == 2
    with transaction(env.auth.engine) as session:
        session.add(RetentionPolicyRevision(**policy_values(env.auth)))
    env.auth.clock.now += timedelta(days=31)
    with transaction(env.auth.engine) as session:
        assert (
            source_eligibility(session, env.auth.scope, UUID(source["id"]), env.auth.clock()).reason
            == "evidence_pinned"
        )


@pytest.mark.parametrize(
    "changes,failure",
    [
        ({"response_bytes": None}, "detector_mismatch"),
        ({"response_bytes": 300}, "detector_mismatch"),
        ({"response_bytes": 302}, "receipt_mismatch"),
        ({"origin_bytes": 201, "response_bytes": 300}, "receipt_mismatch"),
    ],
)
def test_retired_volume_recovery_binds_original_counters_even_when_still_positive(
    sensor_env, changes, failure
):
    env = sensor_env
    _, _, payload = prepare(env)
    assert send(env, payload).status_code == 200
    drain(env)
    case = fetch(env.auth.client, INCIDENTS, kind="network")["items"][0]
    headers = mutation_headers(signin(env.auth))
    close_case(env.auth, headers, "network", case["id"], case["version"])
    assert set_days(env.auth, headers, 0, 1).status_code == 200
    env.auth.clock.now += timedelta(days=2)
    headers = mutation_headers(signin(env.auth))
    retired = env.auth.client.post(
        INCIDENTS + "/" + case["id"] + "/retention-expiry",
        params={"kind": "network"},
        headers=headers,
        json=reviewed_request(env.auth, "network", case["id"]),
    )
    assert retired.status_code == 200, retired.text
    with recovery.snapshot(env.auth.engine) as reference:
        trusted = recovery.capture_record(reference)
        assert trusted.version == 9
        assert recovery.check_record(trusted, reference).investigation_retirement_count == 1
        with transaction(env.auth.engine) as session:
            session.execute(
                update(NetworkEvent)
                .where(
                    NetworkEvent.tenant_id == env.auth.scope.tenant_id,
                    NetworkEvent.stable_record_key == "volume-004",
                )
                .values(**changes)
            )
        with recovery.snapshot(env.auth.engine) as candidate:
            for compare, args in (
                (recovery.check_record, (trusted, candidate)),
                (recovery.check_coverage, (reference, candidate)),
            ):
                with pytest.raises(
                    recovery.RecoveryBlocked,
                    match="investigation_retirement_" + failure,
                ):
                    compare(*args)


@pytest.mark.parametrize("index", [0, 2, 4], ids=["zero", "equality", "missing"])
def test_nonmatching_volume_evaluations_can_hold_the_head_concurrently(
    sensor_env, monkeypatch, index
):
    env = sensor_env
    _, _, payload = prepare(env)
    payload["records"] = [payload["records"][index], payload["records"][1]]
    assert send(env, payload).status_code == 200
    for _ in range(2):
        assert (
            worker.run_one(env.auth.engine, env.auth.scope, env.auth.clock, queue_offset=1)
            == "dispatched"
        )

    with transaction(env.auth.engine) as session:
        volume_ids = set(
            session.scalars(
                select(RuleTask.id).where(
                    RuleTask.tenant_id == env.auth.scope.tenant_id,
                    RuleTask.rule_id == "NET-004",
                )
            )
        )
    assert len(volume_ids) == 2
    leases, remaining = [], []
    for _ in range(8):
        lease = worker.claim(env.auth.engine, env.auth.scope, "rule", env.auth.clock())
        assert isinstance(lease, worker.Lease)
        (leases if lease.id in volume_ids else remaining).append(lease)
    assert {lease.id for lease in leases} == volume_ids

    entered = Barrier(2)
    evaluate = worker.evaluate_task

    def concurrently(session, scope, task, now, **options):
        if task.rule_id == "NET-004":
            entered.wait(timeout=2)
        return evaluate(session, scope, task, now, **options)

    monkeypatch.setattr(worker, "evaluate_task", concurrently)
    with ThreadPoolExecutor(max_workers=2) as pool:
        pending = [
            pool.submit(worker.complete, env.auth.engine, lease, env.auth.clock) for lease in leases
        ]
        assert all(result.result(timeout=5) for result in pending)
    for lease in remaining:
        assert worker.complete(env.auth.engine, lease, env.auth.clock)

    with transaction(env.auth.engine) as session:
        results = session.scalars(
            select(RuleEvaluation).where(
                RuleEvaluation.tenant_id == env.auth.scope.tenant_id,
                RuleEvaluation.rule_id == "NET-004",
            )
        ).all()
        assert {result.task_id for result in results} == volume_ids
        assert sorted(result.reason for result in results) == (
            ["connection_counters_unavailable", "within_connection_byte_limit"]
            if index == 4
            else ["within_connection_byte_limit"] * 2
        )
        assert all(result.outcome != "matched" for result in results)
        assert (
            session.scalar(
                select(func.count())
                .select_from(AlertMatch)
                .where(AlertMatch.tenant_id == env.auth.scope.tenant_id)
            )
            == 0
        )
        assert verify_chain(session, env.auth.scope).valid


def test_volume_positive_rejects_an_incorrect_shared_hint_without_side_effects(
    sensor_env, monkeypatch
):
    env = sensor_env
    _, _, payload = prepare(env)
    # Both recorded counters are signed int64 maxima.
    payload["records"] = [payload["records"][5]]
    assert send(env, payload).status_code == 200
    assert worker.run_one(env.auth.engine, env.auth.scope, env.auth.clock) == "dispatched"
    with transaction(env.auth.engine) as session:
        volume_id = session.scalar(
            select(RuleTask.id).where(
                RuleTask.tenant_id == env.auth.scope.tenant_id,
                RuleTask.rule_id == "NET-004",
            )
        )
    for _ in range(4):
        lease = worker.claim(env.auth.engine, env.auth.scope, "rule", env.auth.clock())
        assert isinstance(lease, worker.Lease)
        if lease.id == volume_id:
            break
    else:
        pytest.fail("Volume lease not found")

    with transaction(env.auth.engine) as session:
        before = verify_chain(session, env.auth.scope)
        assert before.valid
    with monkeypatch.context() as patch:
        patch.setattr(worker, "_exclusive_scope", lambda *args: False)
        with pytest.raises(ValueError, match="^evaluation_requires_exclusive_scope$"):
            worker.complete(env.auth.engine, lease, env.auth.clock)
    with transaction(env.auth.engine) as session:
        assert (
            session.scalar(
                select(func.count())
                .select_from(RuleEvaluation)
                .where(
                    RuleEvaluation.tenant_id == env.auth.scope.tenant_id,
                )
            )
            == 0
        )
        assert (
            session.scalar(
                select(func.count())
                .select_from(AlertMatch)
                .where(
                    AlertMatch.tenant_id == env.auth.scope.tenant_id,
                )
            )
            == 0
        )
        task = session.scalar(
            select(RuleTask).where(
                RuleTask.tenant_id == env.auth.scope.tenant_id, RuleTask.id == lease.id
            )
        )
        assert task.state == "leased" and task.lease_token == lease.token
        assert verify_chain(session, env.auth.scope) == before

    assert worker.complete(env.auth.engine, lease, env.auth.clock)
    signin(env.auth)
    assert volume_alert(env)["rule_id"] == "NET-004"
