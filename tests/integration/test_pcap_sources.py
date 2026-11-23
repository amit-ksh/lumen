"""Reviewed synthetic-PCAP source sessions (ADR-0049) against real PostgreSQL."""

import dataclasses
import hashlib
import json
import shutil
from datetime import timedelta
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from alembic import command
from mediguard_api.audit.service import verify_chain
from mediguard_api.db import MIGRATION_HEAD, transaction
from mediguard_api.detection.models import NetworkAlert, RuleEvaluation
from mediguard_api.detection.temporal_models import SourceWindowClock
from mediguard_api.ingestion.models import NetworkEvent
from mediguard_api.sources.models import SourceCompletion, SourceSession
from mediguard_contracts import pcap_catalog
from mediguard_contracts.pcap_catalog import reviewed_pcap_input
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError

from scripts.synthetic_pcap_failures import failure_capture
from tests.conftest import migration_config
from tests.integration.auth_support import mutation_headers
from tests.integration.sensor_support import bearer, sensor_body
from tests.integration.test_detection_worker import publish
from tests.integration.test_event_snapshots import configuration
from tests.integration.test_failure_windows import drain
from tests.integration.test_ingestion import body, send, source_time
from tests.integration.test_source_completion import complete
from tests.integration.test_source_sessions import CATALOG, PATH, register

pytestmark = pytest.mark.postgres
PACKAGED = Path(pcap_catalog.__file__).parent / "fixtures" / "pcap-v1"
HAND_AUTHORED = Path("data/fixtures/metadata-v1")


def pcap_body(catalog_id="pcap-v1-header", **overrides):
    return {"input_kind": "reviewed_pcap", "catalog_id": catalog_id, **overrides}


def sensor_with_mode(env, mode):
    response = env.auth.client.post(
        "/api/v1/sensors",
        headers=mutation_headers(env.info),
        json=sensor_body(env, slug="pcap-" + uuid4().hex[:12], capture_mode=mode),
    )
    assert response.status_code == 201, response.text
    return dataclasses.replace(
        env, sensor=response.json()["sensor"], token=response.json()["token"]
    )


def replay_env(env):
    return sensor_with_mode(env, "pcap_replay")


def register_pcap(env, catalog_id="pcap-v1-header", **overrides):
    return env.auth.client.post(PATH, headers=bearer(env), json=pcap_body(catalog_id, **overrides))


def rows_for(catalog_id):
    keys = [key for key, _ in reviewed_pcap_input(catalog_id)[1]]
    return raw_rows(PACKAGED, catalog_id.removeprefix("pcap-v1-") + ".jsonl", keys)


def raw_rows(root: Path, name: str, keys):
    lines = (root / name).read_text(encoding="utf-8").splitlines()
    return [
        {"stable_record_key": key, "zeek_json": line} for key, line in zip(keys, lines, strict=True)
    ]


def event_count(env):
    with transaction(env.auth.engine) as session:
        return session.scalar(
            select(func.count())
            .select_from(NetworkEvent)
            .where(NetworkEvent.tenant_id == env.auth.scope.tenant_id)
        )


def test_registration_replay_and_final_watermark_for_header_and_matrix(sensor_env):
    env = replay_env(sensor_env)
    for catalog_id, count in (("pcap-v1-header", 1), ("pcap-v1-matrix", 7)):
        first = register_pcap(env, catalog_id)
        assert first.status_code == 200, first.text
        source = first.json()["source"]
        approved = reviewed_pcap_input(catalog_id)[0]
        assert first.json()["outcome"] == "registered"
        assert source["source_type"] == "zeek" and source["fixture_id"] == catalog_id
        assert source["provenance"] == "reviewed_synthetic_pcap"
        assert source["pcap_sha256"] == approved.pcap_sha256
        assert source["zeek_runtime_digest"] == approved.zeek_runtime_digest
        assert source["content_sha256"] == approved.content_sha256
        assert source["record_count"] == count
        again = register_pcap(env, catalog_id)
        assert again.json()["outcome"] == "existing" and again.json()["source"] == source
        rows = rows_for(catalog_id)
        batch = body(source, records=rows)
        assert send(env, batch).status_code == 200
        assert send(env, batch).json()["accepted_count"] == count  # same batch: same receipt
        replay = send(env, body(source, records=rows)).json()  # fresh batch id, same records
        assert replay["accepted_count"] == 0 and replay["duplicate_count"] == count
        assert complete(env, source).status_code == 200
    assert event_count(env) == 8
    drain(env)
    with transaction(env.auth.engine) as session:
        completions = list(session.scalars(select(SourceCompletion)))
        sessions = {item.id: item for item in session.scalars(select(SourceSession))}
        assert len(completions) == 2 and len(sessions) == 2
        for completion in completions:
            source = sessions[completion.source_session_id]
            assert completion.clock_basis == "zeek_ts"
            assert completion.watermark_at == source.synthetic_end_at
            assert completion.accepted_count == source.record_count
        assert {item.provenance for item in sessions.values()} == {"reviewed_synthetic_pcap"}
        assert all(
            item.finalized_at is not None
            and item.watermark_at == sessions[item.source_session_id].synthetic_end_at
            for item in session.scalars(select(SourceWindowClock))
        )
        assert verify_chain(session, env.auth.scope).valid


def test_completion_is_idempotent_and_never_trusts_a_request_digest(sensor_env):
    env = replay_env(sensor_env)
    source = register_pcap(env).json()["source"]
    assert send(env, body(source, records=rows_for("pcap-v1-header"))).status_code == 200
    first = complete(env, source)
    assert first.status_code == 200 and first.json()["clock_basis"] == "zeek_ts"
    assert complete(env, source, first.json()["completion_key"]).json() == first.json()
    for extra in (
        {"pcap_sha256": "0" * 64},
        {"content_sha256": "1" * 64},
        {"manifest_sha256": "2" * 64},
        {"zeek_runtime_digest": "3" * 64},
        {"source_type": "fixture"},
        {"tenant_id": "00000000-0000-0000-0000-000000000000"},
    ):
        assert register_pcap(env, **extra).status_code == 422


def test_catalog_listing_is_offered_only_to_declared_replay_sensors(sensor_env):
    fixture_listing = sensor_env.auth.client.get(CATALOG, headers=bearer(sensor_env)).json()
    assert fixture_listing["pcap_inputs"] == []
    env = replay_env(sensor_env)
    listing = env.auth.client.get(CATALOG, headers=bearer(env)).json()
    assert {item["catalog_id"] for item in listing["pcap_inputs"]} == {
        "pcap-v1-header",
        "pcap-v1-matrix",
    }
    assert "stable_record_keys" not in json.dumps(listing) and "uid" not in json.dumps(listing)


@pytest.mark.parametrize("mode", ["fixture", "live"])
def test_pcap_registration_is_refused_for_every_other_sensor_mode(sensor_env, mode):
    env = sensor_env if mode == "fixture" else sensor_with_mode(sensor_env, mode)
    response = register_pcap(env)
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "source_mode_unavailable"
    with transaction(env.auth.engine) as session:
        assert session.scalar(select(func.count()).select_from(SourceSession)) == 0


def test_fixture_registration_is_refused_for_a_replay_sensor(sensor_env):
    env = replay_env(sensor_env)
    assert register(env).status_code == 409
    with transaction(env.auth.engine) as session:
        assert session.scalar(select(func.count()).select_from(SourceSession)) == 0


@pytest.mark.parametrize(
    "catalog_id,status",
    [
        ("pcap-v1-unknown", 404),
        ("pcap-v1-failures", 404),  # reviewed capture, but no native Zeek output exists yet
        ("pcap-v1-failure-near-miss", 404),
        ("metadata-v1-normal", 422),
        ("../pcap-v1-header", 422),
        ("pcap-v1-HEADER", 422),
    ],
)
def test_unknown_unreviewed_or_malformed_catalog_entries_never_register(
    sensor_env, catalog_id, status
):
    env = replay_env(sensor_env)
    response = register_pcap(env, catalog_id)
    assert response.status_code == status
    if status == 404:
        assert response.json()["error"]["code"] == "source_input_unavailable"
    with transaction(env.auth.engine) as session:
        assert session.scalar(select(func.count()).select_from(SourceSession)) == 0


def test_replayed_catalog_digest_drift_is_refused_with_no_session(
    sensor_env, monkeypatch, tmp_path
):
    env = replay_env(sensor_env)
    root = tmp_path / "pcap-v1"
    shutil.copytree(PACKAGED, root)
    (root / "header.jsonl").write_bytes(
        (root / "header.jsonl").read_bytes().replace(b'"conn_state":"SF"', b'"conn_state":"S0"')
    )
    monkeypatch.setattr(pcap_catalog, "_root", lambda: root)
    pcap_catalog.clear_caches()
    try:
        response = register_pcap(env)
    finally:
        monkeypatch.undo()
        pcap_catalog.clear_caches()
    assert response.status_code == 404
    with transaction(env.auth.engine) as session:
        assert session.scalar(select(func.count()).select_from(SourceSession)) == 0


def test_sensor_view_reports_latest_source_provenance_without_cross_sensor_leak(sensor_env):
    fixture_id = sensor_env.sensor["id"]
    client = sensor_env.auth.client
    assert client.get("/api/v1/sensors/" + fixture_id).json()["source_provenance"] is None
    assert register(sensor_env).status_code == 200
    env = replay_env(sensor_env)
    assert register_pcap(env).status_code == 200
    views = {
        item["id"]: item["source_provenance"]
        for item in client.get("/api/v1/sensors").json()["items"]
    }
    assert views == {
        fixture_id: "hand_authored_synthetic",
        env.sensor["id"]: "reviewed_synthetic_pcap",
    }


def test_migration_preserves_fixture_rows_and_downgrade_refuses_zeek_rows(sensor_env):
    env = sensor_env
    fixture_source = register(env).json()["source"]
    with env.auth.engine.begin() as connection:
        command.downgrade(migration_config(connection), "0041_identity_retention")
        command.upgrade(migration_config(connection), "head")
        command.check(migration_config(connection))
    with transaction(env.auth.engine) as session:
        kept = session.scalar(select(SourceSession))
        assert str(kept.id) == fixture_source["id"] and kept.pcap_sha256 is None
    pcap_env = replay_env(env)
    assert register_pcap(pcap_env).status_code == 200
    with pytest.raises(RuntimeError, match="reviewed PCAP source rows"):
        with env.auth.engine.begin() as connection:
            command.downgrade(migration_config(connection), "0041_identity_retention")
    with env.auth.engine.begin() as connection:
        assert connection.scalar(text("SELECT version_num FROM alembic_version")) == MIGRATION_HEAD


def test_database_binds_provenance_to_source_type_and_digests(sensor_env):
    env = replay_env(sensor_env)
    assert register_pcap(env).status_code == 200
    for update in (
        "pcap_sha256 = NULL",
        "zeek_runtime_digest = 'not-a-digest'",
        "provenance = 'hand_authored_synthetic'",
        "source_type = 'fixture'",
        "source_type = 'live'",
    ):
        with pytest.raises(IntegrityError):
            with env.auth.engine.begin() as connection:
                connection.execute(text("UPDATE source_sessions SET " + update))


def install_double(monkeypatch, tmp_path, dataset, count):
    root = tmp_path / "pcap-v1"
    shutil.copytree(PACKAGED, root)
    lines = b"".join(
        (HAND_AUTHORED / "failures.jsonl").read_bytes().splitlines(keepends=True)[:count]
    )
    (root / (dataset + ".jsonl")).write_bytes(lines)
    catalog = json.loads((root / "catalog.json").read_bytes())
    entry = next(item for item in catalog["entries"] if item["dataset"] == "failures")
    entry = {
        **entry,
        "dataset": dataset,
        "catalog_id": "pcap-v1-" + dataset,
        "pcap_sha256": hashlib.sha256(failure_capture(count)).hexdigest(),
        "expected_events": count,
        "stable_record_keys": [f"pcap-v1-{dataset}-{i:03}" for i in range(1, count + 1)],
        "zeek_output": {
            "file": dataset + ".jsonl",
            "sha256": hashlib.sha256(lines).hexdigest(),
            "status": "native_zeek_9.0.1",
        },
    }
    catalog["entries"] = [entry]
    (root / "catalog.json").write_text(json.dumps(catalog), encoding="utf-8")
    monkeypatch.setattr(pcap_catalog, "_root", lambda: root)
    pcap_catalog.clear_caches()
    return entry


@pytest.mark.parametrize(
    "count,dataset,matched",
    [
        (6, "double-failures", 2),  # six S0/REJ failures
        (4, "double-near-miss", 0),  # near miss: four failures stay below the threshold
    ],
)
def test_net_003_matches_from_s0_rej_and_not_at_four_failures(
    sensor_env, monkeypatch, tmp_path, count, dataset, matched
):
    entry = install_double(monkeypatch, tmp_path, dataset, count)
    try:
        env = replay_env(sensor_env)
        response = register_pcap(env, entry["catalog_id"])
        assert response.status_code == 200, response.text
        source = response.json()["source"]
        devices, _ = configuration(env, source, baseline="active")
        publish(
            env,
            devices[0],
            source_time(source) - timedelta(seconds=1),
            peers=["198.51.100.20"],
            services=[{"transport": "tcp", "port": 443}],
        )
        rows = raw_rows(tmp_path / "pcap-v1", dataset + ".jsonl", entry["stable_record_keys"])
        assert send(env, body(source, records=rows)).json()["accepted_count"] == len(rows)
        assert complete(env, source).json()["clock_basis"] == "zeek_ts"
        drain(env)
        with transaction(env.auth.engine) as session:
            states = session.scalars(select(NetworkEvent.connection_state)).all()
            failing = sum(state in {"S0", "REJ"} for state in states)
            assert len(states) == len(rows) and failing == count
            assert {"S0", "REJ"} <= set(states)
            positives = session.scalars(
                select(RuleEvaluation).where(
                    RuleEvaluation.rule_id == "NET-003", RuleEvaluation.outcome == "matched"
                )
            ).all()
            assert len(positives) == matched
            alerts = session.scalars(select(NetworkAlert)).all()
            assert len(alerts) == (1 if matched else 0)
            clock = session.scalar(select(SourceWindowClock))
            assert clock.finalized_at is not None
    finally:
        monkeypatch.undo()
        pcap_catalog.clear_caches()


def test_sensor_scope_isolation_for_pcap_sources(sensor_env):
    env = replay_env(sensor_env)
    source = register_pcap(env).json()["source"]
    other = replay_env(sensor_env)
    path = "/api/v1/sensor/source-sessions/" + source["id"]
    assert other.auth.client.get(path, headers=bearer(other)).status_code == 404
    assert UUID(source["id"]) and source["sensor_id"] == env.sensor["id"]
