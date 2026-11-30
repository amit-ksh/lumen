"""QNX lab-tap source kind (ADR-0065 point 4) against real PostgreSQL."""

import dataclasses
import hashlib
import json
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest
from lumen_api.audit.service import verify_chain
from lumen_api.baselines.schemas import BaselinePublish
from lumen_api.baselines.service import publish_baseline
from lumen_api.db import transaction
from lumen_api.detection.models import NetworkAlert, RuleEvaluation
from lumen_api.ingestion.models import NetworkEvent
from lumen_api.inventory.schemas import DeviceCreate, MappingCreate
from lumen_api.inventory.service import create_device, create_mapping
from lumen_api.sources.models import SourceSession
from lumen_contracts.pcap_catalog import pcap_catalog
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError

from tests.integration.auth_support import mutation_headers
from tests.integration.sensor_support import bearer, sensor_body
from tests.integration.test_failure_windows import drain
from tests.integration.test_ingestion import body, send
from tests.integration.test_source_completion import complete
from tests.integration.test_source_sessions import PATH

pytestmark = pytest.mark.postgres
BASE_TS = 1793860200  # 2026-11-05T05:50:00Z
RUNTIME = pcap_catalog().runtime.digest
DEVICE = "10.0.2.15"
PCAP = hashlib.sha256(b"synthetic sanitized lab tap").hexdigest()


def conn(index, port, proto="udp", orig_bytes=1200, resp_bytes=0, state="S0", ts=None):
    record = {
        "ts": ts if ts is not None else BASE_TS + index,
        "uid": f"CQnxLab{index:03d}",
        "id.orig_h": DEVICE,
        "id.orig_p": 40000 + index,
        "id.resp_h": "10.0.2.2",
        "id.resp_p": port,
        "proto": proto,
        "conn_state": state,
        "duration": 1.5,
        "orig_bytes": orig_bytes,
        "resp_bytes": resp_bytes,
        "orig_pkts": 25,
        "resp_pkts": 0,
        "orig_ip_bytes": orig_bytes + 28 * 25,
        "resp_ip_bytes": 0,
        "missed_bytes": 0,
    }
    return json.dumps(record, separators=(",", ":"))


# Normal telemetry, a never-approved port, and one flow above the baseline byte limit.
LINES = (conn(0, 5683), conn(1, 5999), conn(2, 5683, orig_bytes=70_000))


def key(index, pcap=PCAP):
    return f"qnx-{pcap[:12]}-{index:05d}"


def rows(lines=LINES, pcap=PCAP):
    return [{"stable_record_key": key(i, pcap), "zeek_json": line} for i, line in enumerate(lines)]


def tap_body(lines=LINES, pcap=PCAP, **overrides):
    times = [json.loads(line)["ts"] for line in lines]
    start = datetime.fromtimestamp(min(times), UTC).isoformat()
    end = datetime.fromtimestamp(max(times), UTC).isoformat()
    return {
        "input_kind": "qnx_lab_tap",
        "pcap_sha256": pcap,
        "packet_count": 75,
        "payload_bytes": 0,
        "import_manifest_sha256": hashlib.sha256(b"import.json").hexdigest(),
        "connections_sha256": hashlib.sha256("\n".join(lines).encode()).hexdigest(),
        "zeek_runtime_digest": RUNTIME,
        "record_count": len(lines),
        "window_start_at": start,
        "window_end_at": end,
        **overrides,
    }


def tap_env(env, mode="pcap_replay"):
    response = env.auth.client.post(
        "/api/v1/sensors",
        headers=mutation_headers(env.info),
        json=sensor_body(env, slug="tap-" + uuid4().hex[:12], capture_mode=mode),
    )
    assert response.status_code == 201, response.text
    return dataclasses.replace(
        env, sensor=response.json()["sensor"], token=response.json()["token"]
    )


def enable(env, *, workspace=True, sensor=True):
    with env.auth.engine.begin() as connection:
        if workspace:
            connection.execute(
                text(
                    "INSERT INTO workspace_settings (tenant_id, version, display_label, "
                    "updated_by, updated_at, qnx_lab_tap_enabled) "
                    "VALUES (:t, 1, 'Lab', :u, now(), true) "
                    "ON CONFLICT (tenant_id) DO UPDATE SET qnx_lab_tap_enabled = true"
                ),
                {"t": env.auth.scope.tenant_id, "u": env.auth.ids["admin"]},
            )
        if sensor:
            connection.execute(
                text("UPDATE sensors SET qnx_lab_tap_opt_in = true WHERE id = :s"),
                {"s": env.sensor["id"]},
            )


def register_tap(env, payload=None):
    return env.auth.client.post(PATH, headers=bearer(env), json=payload or tap_body())


def count_sources(env):
    with transaction(env.auth.engine) as session:
        return session.scalar(select(func.count()).select_from(SourceSession))


def configure(env, *, limit="32768"):
    at = datetime.fromtimestamp(BASE_TS, UTC) - timedelta(seconds=10)
    with transaction(env.auth.engine) as session:
        device = create_device(
            session,
            env.auth.scope,
            env.auth.ids["admin"],
            DeviceCreate(asset_tag="QNX-SIM", name="QNX simulator (lab)", profile="other"),
            at,
            uuid4(),
        )
        create_mapping(
            session,
            env.auth.scope,
            env.auth.ids["admin"],
            MappingCreate(
                device_id=device.id,
                capture_segment_id=UUID(env.segment["id"]),
                address=DEVICE,
                identity_confidence="high",
                effective_from=at,
                rationale="Synthetic lab static mapping for the QEMU guest",
            ),
            at,
            uuid4(),
        )
        publish_baseline(
            session,
            env.auth.scope,
            env.auth.ids["admin"],
            device.id,
            UUID(env.segment["id"]),
            BaselinePublish(
                expected_version=0,
                peers=[{"address": "10.0.2.2"}],
                services=[{"peer_address": "10.0.2.2", "transport": "udp", "port": 5683}],
                connection_byte_limit=limit,
                rationale="Synthetic lab baseline for the QNX simulator",
            ),
            at,
            uuid4(),
        )


@pytest.mark.parametrize(
    "workspace,sensor,mode,code",
    [
        (False, False, "pcap_replay", "qnx_lab_tap_disabled"),
        (False, True, "pcap_replay", "qnx_lab_tap_disabled"),
        (True, False, "pcap_replay", "qnx_lab_tap_sensor_not_enabled"),
        (True, True, "live", "source_mode_unavailable"),
    ],
)
def test_kind_is_refused_unless_workspace_and_sensor_opt_in(
    sensor_env, workspace, sensor, mode, code
):
    env = tap_env(sensor_env, mode)
    enable(env, workspace=workspace, sensor=sensor)
    response = register_tap(env)
    assert response.status_code == 409
    assert response.json()["error"]["code"] == code
    assert count_sources(env) == 0


def test_default_state_is_off_for_a_fresh_sensor(sensor_env):
    env = tap_env(sensor_env)
    assert register_tap(env).json()["error"]["code"] == "qnx_lab_tap_disabled"


@pytest.mark.parametrize(
    "override",
    [
        {"payload_bytes": 1},
        {"payload_bytes": 0.0},
        {"payload_bytes": "0"},
        {"packet_count": 0},
        {"record_count": 0},
        {"pcap_sha256": "A" * 64},
        {"tenant_id": "00000000-0000-0000-0000-000000000000"},
        {"sensor_id": "00000000-0000-0000-0000-000000000000"},
        {"window_end_at": "2026-11-05T05:00:00+00:00"},
        {"window_start_at": "2026-11-05T05:50:00"},
    ],
)
def test_malformed_or_non_header_only_registration_is_refused_before_any_state(
    sensor_env, override
):
    env = tap_env(sensor_env)
    enable(env)
    response = register_tap(env, tap_body(**override))
    assert response.status_code == 422
    assert count_sources(env) == 0


def test_runtime_digest_must_equal_the_reviewed_pin(sensor_env):
    env = tap_env(sensor_env)
    enable(env)
    response = register_tap(env, tap_body(zeek_runtime_digest="0" * 64))
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "source_manifest_conflict"
    assert count_sources(env) == 0


def test_registration_is_idempotent_and_conflicting_facts_are_refused(sensor_env):
    env = tap_env(sensor_env)
    enable(env)
    first = register_tap(env)
    assert first.status_code == 200, first.text
    source = first.json()["source"]
    assert first.json()["outcome"] == "registered"
    assert source["provenance"] == "qnx_lab_tap" and source["source_type"] == "zeek"
    assert source["tap_packet_count"] == 75 and source["tap_payload_bytes"] == 0
    assert source["fixture_id"] == "qnx-tap-" + PCAP[:16]
    assert source["sensor_id"] == env.sensor["id"]
    again = register_tap(env)
    assert again.json()["outcome"] == "existing" and again.json()["source"] == source
    changed = register_tap(env, tap_body(packet_count=76))
    assert changed.status_code == 409
    assert changed.json()["error"]["code"] == "source_identity_conflict"
    assert count_sources(env) == 1


def test_events_replay_completion_and_deterministic_alerts(sensor_env):
    env = tap_env(sensor_env)
    enable(env)
    source = register_tap(env).json()["source"]
    configure(env)
    batch = body(source, records=rows())
    first = send(env, batch)
    assert first.status_code == 200, first.text
    assert first.json()["accepted_count"] == 3
    assert send(env, batch).json() == first.json()  # same batch id: same receipt
    replay = send(env, body(source, records=rows())).json()  # fresh batch id, same records
    assert replay["accepted_count"] == 0 and replay["duplicate_count"] == 3
    done = complete(env, source)
    assert done.status_code == 200 and done.json()["clock_basis"] == "zeek_ts"
    drain(env)
    drain(env)
    with transaction(env.auth.engine) as session:
        events = session.scalars(select(NetworkEvent).order_by(NetworkEvent.observed_at)).all()
        assert len(events) == 3
        assert all(item.received_at > item.observed_at for item in events)  # kept separately
        assert {item.origin_bytes for item in events} == {1200, 70_000}  # header-derived sizes
        matched = {
            (item.rule_id, item.outcome, item.reason)
            for item in session.scalars(select(RuleEvaluation))
            if item.outcome == "matched"
        }
        assert ("NET-002", "matched", "port_transport_not_approved") in matched
        assert ("NET-004", "matched", "connection_byte_limit_exceeded") in matched
        assert not any(rule == "NET-001" for rule, _, _ in matched)
        alerts = session.scalars(select(NetworkAlert)).all()
        assert {item.rule_id for item in alerts} >= {"NET-002", "NET-004"}
        before = len(alerts)
    # A second identical import replays through the same idempotent path: nothing new.
    assert send(env, body(source, records=rows())).json()["accepted_count"] == 0
    drain(env)
    with transaction(env.auth.engine) as session:
        assert session.scalar(select(func.count()).select_from(NetworkEvent)) == 3
        assert session.scalar(select(func.count()).select_from(NetworkAlert)) == before
        assert verify_chain(session, env.auth.scope).valid


@pytest.mark.parametrize(
    "mutate",
    [
        lambda r: {**r[0], "stable_record_key": "reviewed-key-00000"},  # not this source's key
        lambda r: {**r[0], "stable_record_key": key(0, "f" * 64)},  # another capture's key
        lambda r: {**r[0], "stable_record_key": key(9)},  # beyond the declared record count
        lambda r: {**r[0], "zeek_json": conn(0, 5683, ts=BASE_TS - 100)},  # before the window
        lambda r: {**r[0], "zeek_json": conn(0, 5683, ts=BASE_TS + 100)},  # after the window
        lambda r: {  # an application service label is never accepted
            **r[0],
            "zeek_json": json.dumps({**json.loads(r[0]["zeek_json"]), "service": "dns"}),
        },
    ],
)
def test_rows_outside_the_registered_key_shape_and_window_are_rejected(sensor_env, mutate):
    env = tap_env(sensor_env)
    enable(env)
    source = register_tap(env).json()["source"]
    result = send(env, body(source, records=[mutate(rows())])).json()
    assert result["accepted_count"] == 0
    assert result["results"][0]["code"] in {"unreviewed_record", "invalid_connection"}
    with transaction(env.auth.engine) as session:
        assert session.scalar(select(func.count()).select_from(NetworkEvent)) == 0


def test_completion_requires_every_declared_record(sensor_env):
    env = tap_env(sensor_env)
    enable(env)
    source = register_tap(env).json()["source"]
    send(env, body(source, records=rows()[:2]))
    refused = complete(env, source)
    assert refused.status_code == 409
    assert refused.json()["error"]["code"] == "source_incomplete"


def test_sensor_identity_comes_from_the_credential_only(sensor_env):
    env = tap_env(sensor_env)
    other = tap_env(sensor_env)
    enable(env)
    enable(other)
    source = register_tap(env).json()["source"]
    path = "/api/v1/sensor/source-sessions/" + source["id"]
    assert other.auth.client.get(path, headers=bearer(other)).status_code == 404
    batch = body(source, records=rows())
    assert other.auth.client.post(
        "/api/v1/ingest/zeek", headers=bearer(other), json=batch
    ).status_code in {404, 422}
    with transaction(env.auth.engine) as session:
        assert session.scalar(select(func.count()).select_from(NetworkEvent)) == 0


def test_database_binds_the_kind_to_header_only_facts(sensor_env):
    env = tap_env(sensor_env)
    enable(env)
    assert register_tap(env).status_code == 200
    for update in (
        "tap_payload_bytes = 1",
        "tap_payload_bytes = NULL",
        "tap_packet_count = 0",
        "tap_packet_count = NULL",
        "provenance = 'reviewed_synthetic_pcap'",
        "zeek_runtime_digest = 'not-a-digest'",
    ):
        with pytest.raises(IntegrityError):
            with env.auth.engine.begin() as connection:
                connection.execute(text("UPDATE source_sessions SET " + update))
