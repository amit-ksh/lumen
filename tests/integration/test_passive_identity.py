"""Synthetic passive identity, hardware bindings and ID-001/ID-002 (ADR-0048) on PostgreSQL."""

from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest
from alembic import command
from mediguard_api.db import MIGRATION_HEAD, transaction
from mediguard_api.detection.rules import ID_001_SPEC, ID_002_SPEC, spec_digest
from mediguard_api.identity.models import IdentityObservation, IdentityRuleEvaluation
from mediguard_api.signals.models import SignalAlert
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError

from tests.conftest import migration_config
from tests.integration.auth_support import mutation_headers, signin
from tests.integration.identity_support import (
    BASE_TS,
    BOUND_MAC,
    PATH,
    STATIC_ADDRESS,
    body,
    configure,
    counts,
    enable,
    evaluations,
    fixture_rows,
    row_for,
    second_segment_sensor,
    send,
)
from tests.integration.test_source_sessions import another_sensor

pytestmark = pytest.mark.postgres
ALERTS = "/api/v1/alerts"
OTHER_MAC = "02:00:5e:10:00:09"


def alerts(env):
    return env.auth.client.get(ALERTS, params={"kind": "signal"}).json()["items"]


def rules(env):
    return [(rule, outcome, reason) for rule, outcome, reason in evaluations(env)]


# ------------------------------------------------------------------ off by default


def test_disabled_workspace_refuses_and_stores_nothing(sensor_env):
    env = sensor_env
    configure(env)
    before = counts(env)
    sensor_only = env.auth.client.patch(
        f"/api/v1/identity/sensors/{env.sensor['id']}",
        headers=mutation_headers(env.info),
        json={"version": 1, "opted_in": True},
    )
    assert sensor_only.status_code == 200
    audit_after_toggle = counts(env)[5]
    response = send(env, body(fixture_rows("identity-v1-positive")))
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "identity_enrichment_disabled"
    assert counts(env)[:5] == before[:5] and counts(env)[5] == audit_after_toggle
    settings = env.auth.client.get("/api/v1/identity/settings").json()
    assert settings["enabled"] is False and settings["workspace_version"] == 0


def test_sensor_must_opt_in_even_when_workspace_enabled(sensor_env):
    env = sensor_env
    configure(env)
    enable(env, sensor=False)
    response = send(env, body(fixture_rows("identity-v1-positive")))
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "identity_sensor_not_enabled"
    assert counts(env)[:4] == (0, 0, 0, 0)


def test_live_sensors_can_never_opt_in(sensor_env):
    env = sensor_env
    live = another_sensor(env, mode="live")["sensor"]
    response = env.auth.client.patch(
        f"/api/v1/identity/sensors/{live['id']}",
        headers=mutation_headers(env.info),
        json={"version": 1, "opted_in": True},
    )
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "source_mode_unavailable"


# ------------------------------------------------------------------ ID-001 and ID-002


def test_positive_fixture_creates_one_id001_and_one_id002_alert(sensor_env):
    env = sensor_env
    device = configure(env)
    enable(env)
    receipt = send(env, body(fixture_rows("identity-v1-positive")))
    assert receipt.status_code == 200, receipt.text
    assert receipt.json()["accepted_count"] == 4
    found = {item["rule_id"]: item for item in alerts(env)}
    assert set(found) == {"ID-001", "ID-002"}
    one, two = found["ID-001"], found["ID-002"]
    assert (one["family"], one["subject_kind"], one["device_id"]) == (
        "identity",
        "device",
        str(device),
    )
    assert (one["severity"], one["evidence_confidence"], one["identity_confidence"]) == (
        "low",
        "high",
        "medium",
    )
    assert (two["family"], two["subject_kind"], two["device_id"]) == (
        "identity",
        "segment_address",
        None,
    )
    assert two["subject_ip"] == "192.0.2.50" and two["capture_segment_id"] == env.segment["id"]
    assert (two["severity"], two["evidence_confidence"], two["identity_confidence"]) == (
        "medium",
        "medium",
        "unknown",
    )
    assert one["time_basis"] == two["time_basis"] == "source_event_time"
    assert rules(env) == [
        ("ID-001", "not_applicable", "static_mapping_overrides"),
        ("ID-002", "not_matched", "single_mac_claim"),
        ("ID-001", "matched", "bound_mac_new_address"),
        ("ID-002", "not_matched", "single_mac_claim"),
        ("ID-001", "not_applicable", "mac_not_bound"),
        ("ID-002", "not_matched", "single_mac_claim"),
        ("ID-001", "not_applicable", "mac_not_bound"),
        ("ID-002", "matched", "address_claimed_by_multiple_macs"),
    ]
    # Evidence: analyst sees MACs, the ID-002 witness freezes both claimants.
    evidence = env.auth.client.get(
        f"{ALERTS}/{two['id']}/evidence", params={"kind": "signal"}
    ).json()
    assert evidence["total_matches"] == 1
    item = evidence["items"][0]
    assert (
        item["kind"] == "identity_evaluation"
        and item["reason"] == "address_claimed_by_multiple_macs"
    )
    assert item["macs_withheld"] is False and item["window_seconds"] == 60
    assert sorted(w["mac"] for w in item["witnesses"]) == ["02:00:5e:10:00:02", "02:00:5e:10:00:03"]
    first = env.auth.client.get(f"{ALERTS}/{one['id']}/evidence", params={"kind": "signal"}).json()
    assert first["items"][0]["prior_address"] == STATIC_ADDRESS
    assert first["items"][0]["address"] == "192.0.2.77"
    assert first["items"][0]["identity_method"] == "dhcp_lease"
    # Identity rule filters and the sensor filter reach the identity alerts.
    for rule in ("ID-001", "ID-002"):
        got = env.auth.client.get(ALERTS, params={"rule_id": rule}).json()["items"]
        assert [x["rule_id"] for x in got] == [rule]
    on_sensor = env.auth.client.get(ALERTS, params={"sensor_id": env.sensor["id"]}).json()["items"]
    assert len(on_sensor) == 2
    # Viewers get no MACs anywhere in the evidence.
    env.auth.client.cookies.clear()
    signin(env.auth, "viewer")
    shown = env.auth.client.get(f"{ALERTS}/{two['id']}/evidence", params={"kind": "signal"})
    assert shown.status_code == 200, shown.text
    assert shown.json()["items"][0]["macs_withheld"] is True
    assert "02:00:5e" not in shown.text


def test_near_miss_fixture_creates_no_alert(sensor_env):
    env = sensor_env
    configure(env)
    enable(env)
    receipt = send(env, body(fixture_rows("identity-v1-near-misses")))
    assert receipt.json()["accepted_count"] == 4
    assert alerts(env) == []
    assert rules(env) == [
        ("ID-001", "not_applicable", "no_prior_observation"),
        ("ID-002", "not_matched", "single_mac_claim"),
        ("ID-001", "not_matched", "same_address_as_prior"),
        ("ID-002", "not_matched", "single_mac_claim"),
        ("ID-001", "not_applicable", "mac_not_bound"),
        ("ID-002", "not_matched", "single_mac_claim"),
        ("ID-001", "not_applicable", "mac_not_bound"),
        ("ID-002", "not_matched", "single_mac_claim"),
    ]


def pair(env, gap, *, first_ts=BASE_TS + 3000, same_mac=False):
    rows = [
        row_for(1, "arp_observation", "02:00:5e:10:00:04", "192.0.2.60", ts=first_ts),
        row_for(
            2,
            "arp_observation",
            "02:00:5e:10:00:04" if same_mac else "02:00:5e:10:00:05",
            "192.0.2.60",
            ts=first_ts + gap,
        ),
    ]
    assert send(env, body(rows)).json()["accepted_count"] == 2


def test_id002_window_is_sixty_seconds_inclusive_and_sixty_one_misses(sensor_env):
    env = sensor_env
    configure(env, bind=False)
    enable(env)
    pair(env, 60)
    assert [a["rule_id"] for a in alerts(env)] == ["ID-002"]


def test_id002_sixty_one_seconds_apart_does_not_match(sensor_env):
    env = sensor_env
    configure(env, bind=False)
    enable(env)
    pair(env, 61)
    assert alerts(env) == []


def test_same_mac_twice_at_one_address_is_not_a_conflict(sensor_env):
    env = sensor_env
    configure(env, bind=False)
    enable(env)
    pair(env, 10, same_mac=True)
    assert alerts(env) == []


def test_id002_applies_per_segment_so_the_same_address_on_another_segment_is_separate(sensor_env):
    env = sensor_env
    configure(env, bind=False)
    segment, sensor, token = second_segment_sensor(env)
    enable(env)
    enable(env, workspace=False, sensor_id=sensor["id"])
    # Different MACs, same address, but on two different capture segments.
    one = [row_for(1, "arp_observation", "02:00:5e:10:00:04", "192.0.2.60", ts=BASE_TS + 3000)]
    two = [row_for(2, "arp_observation", "02:00:5e:10:00:05", "192.0.2.60", ts=BASE_TS + 3010)]
    assert send(env, body(one)).json()["accepted_count"] == 1
    assert send(env, body(two), token=token).json()["accepted_count"] == 1
    assert alerts(env) == []


def test_id001_ignores_unbound_macs_static_override_and_other_segments(sensor_env):
    env = sensor_env
    configure(env)
    segment, sensor, token = second_segment_sensor(env)
    enable(env)
    enable(env, workspace=False, sensor_id=sensor["id"])
    rows = [
        # Unbound MAC moving between addresses is not evaluated.
        row_for(1, "dhcp_lease", "02:00:5e:10:00:20", "192.0.2.90", ts=BASE_TS + 10),
        row_for(2, "dhcp_lease", "02:00:5e:10:00:20", "192.0.2.91", ts=BASE_TS + 20),
        # The bound MAC at its own static address and then at another static address.
        row_for(3, "dhcp_lease", BOUND_MAC, STATIC_ADDRESS, ts=BASE_TS + 30),
    ]
    assert send(env, body(rows)).json()["accepted_count"] == 3
    # The same MAC on another segment has no binding there, so a move there is not ID-001.
    other = [
        row_for(4, "dhcp_lease", BOUND_MAC, "192.0.2.70", ts=BASE_TS + 40),
        row_for(5, "dhcp_lease", BOUND_MAC, "192.0.2.71", ts=BASE_TS + 50),
    ]
    assert send(env, body(other), token=token).json()["accepted_count"] == 2
    assert alerts(env) == []
    outcomes = [(r, o, why) for r, o, why in rules(env) if r == "ID-001"]
    assert outcomes == [
        ("ID-001", "not_applicable", "mac_not_bound"),
        ("ID-001", "not_applicable", "mac_not_bound"),
        ("ID-001", "not_applicable", "static_mapping_overrides"),
        ("ID-001", "not_applicable", "mac_not_bound"),
        ("ID-001", "not_applicable", "mac_not_bound"),
    ]


def test_id001_matches_arp_at_low_identity_confidence_and_renewal_does_not(sensor_env):
    env = sensor_env
    configure(env)
    enable(env)
    rows = [
        row_for(1, "dhcp_lease", BOUND_MAC, "192.0.2.77", ts=BASE_TS + 10),
        row_for(2, "dhcp_lease", BOUND_MAC, "192.0.2.77", ts=BASE_TS + 20),  # renewal
        row_for(3, "arp_observation", BOUND_MAC, "192.0.2.78", ts=BASE_TS + 30),  # moved
    ]
    assert send(env, body(rows)).json()["accepted_count"] == 3
    got = alerts(env)
    assert [a["rule_id"] for a in got] == ["ID-001"] and got[0]["match_count"] == 1
    assert got[0]["identity_confidence"] == "low"
    outcomes = [(o, why) for r, o, why in rules(env) if r == "ID-001"]
    assert outcomes == [
        ("not_applicable", "no_prior_observation"),
        ("not_matched", "same_address_as_prior"),
        ("matched", "bound_mac_new_address"),
    ]


def test_alert_identity_confidence_is_the_weakest_basis_in_a_bucket(sensor_env):
    env = sensor_env
    configure(env)
    enable(env)
    rows = [
        row_for(1, "dhcp_lease", BOUND_MAC, "192.0.2.77", ts=BASE_TS + 10),
        row_for(2, "dhcp_lease", BOUND_MAC, "192.0.2.78", ts=BASE_TS + 20),
        row_for(3, "arp_observation", BOUND_MAC, "192.0.2.79", ts=BASE_TS + 30),
    ]
    assert send(env, body(rows)).json()["accepted_count"] == 3
    got = alerts(env)
    assert len(got) == 1 and got[0]["match_count"] == 2
    assert got[0]["identity_confidence"] == "low"


# ------------------------------------------------------------------ effective dating


def test_binding_effective_dating_late_observations_and_revisions(sensor_env):
    env = sensor_env
    device = configure(env, bind=False)
    enable(env)
    headers = mutation_headers(env.info)
    segment = env.segment["id"]
    start = datetime.now(UTC) + timedelta(days=3650)  # far-future effective start
    created = env.auth.client.post(
        "/api/v1/device-bindings",
        headers=headers,
        json={
            "device_id": str(device),
            "capture_segment_id": segment,
            "mac": BOUND_MAC.upper().replace(":", "-"),
            "effective_from": start.isoformat(),
            "rationale": "Future dated synthetic binding",
        },
    )
    assert created.status_code == 201, created.text
    assert created.json()["mac"] == BOUND_MAC
    rows = [
        row_for(1, "dhcp_lease", BOUND_MAC, "192.0.2.77", ts=BASE_TS + 10),
        row_for(2, "dhcp_lease", BOUND_MAC, "192.0.2.78", ts=BASE_TS + 20),
    ]
    assert send(env, body(rows)).json()["accepted_count"] == 2
    # Not effective yet, so neither observation identified the device and nothing matched.
    assert alerts(env) == []
    assert {why for r, _, why in rules(env) if r == "ID-001"} == {"mac_not_bound"}
    # A revision cannot be backdated to cover earlier observations.
    binding_id = created.json()["id"]
    backdated = env.auth.client.post(
        f"/api/v1/device-bindings/{binding_id}/revisions",
        headers=headers,
        json={
            "version": 1,
            "state": "active",
            "effective_from": "2020-01-01T00:00:00Z",
            "rationale": "Attempt to rewrite synthetic history",
        },
    )
    assert backdated.status_code == 422
    assert backdated.json()["error"]["code"] == "backdated_binding"
    history = env.auth.client.get(f"/api/v1/device-bindings/{binding_id}/revisions").json()
    assert [(i["version"], i["state"]) for i in history["items"]] == [(1, "active")]
    # Retiring appends a revision; the earlier one remains in the history.
    retired = env.auth.client.post(
        f"/api/v1/device-bindings/{binding_id}/revisions",
        headers=headers,
        json={"version": 1, "state": "retired", "rationale": "Retire the synthetic binding"},
    )
    assert retired.status_code == 201, retired.text
    history = env.auth.client.get(f"/api/v1/device-bindings/{binding_id}/revisions").json()
    assert [(i["version"], i["state"]) for i in history["items"]] == [(1, "active"), (2, "retired")]
    stale = env.auth.client.post(
        f"/api/v1/device-bindings/{binding_id}/revisions",
        headers=headers,
        json={"version": 1, "state": "active", "rationale": "Stale version should conflict"},
    )
    assert stale.status_code == 409


def test_historical_binding_still_explains_earlier_observations_after_retirement(sensor_env):
    env = sensor_env
    configure(env)
    enable(env)
    first = [
        row_for(1, "dhcp_lease", BOUND_MAC, "192.0.2.77", ts=BASE_TS + 10),
        row_for(2, "dhcp_lease", BOUND_MAC, "192.0.2.78", ts=BASE_TS + 20),
    ]
    assert send(env, body(first)).json()["accepted_count"] == 2
    binding = env.auth.client.get("/api/v1/device-bindings").json()["items"][0]
    retired = env.auth.client.post(
        f"/api/v1/device-bindings/{binding['id']}/revisions",
        headers=mutation_headers(env.info),
        json={"version": 1, "state": "retired", "rationale": "Retire the synthetic binding"},
    )
    assert retired.status_code == 201
    # The earlier alert and its observations keep the identity that applied at the time.
    assert len(alerts(env)) == 1
    with transaction(env.auth.engine) as session:
        rows = list(
            session.scalars(select(IdentityObservation).order_by(IdentityObservation.observed_at))
        )
    assert all(row.device_id is not None for row in rows)
    # Observations arriving later with a past timestamp still resolve against the revision that
    # was effective then, not today's retired one (the retirement took effect after them).
    assert len(rows) == 2


def test_late_observation_is_evaluated_against_what_is_already_stored(sensor_env):
    env = sensor_env
    configure(env)
    enable(env)
    later = [row_for(2, "dhcp_lease", BOUND_MAC, "192.0.2.78", ts=BASE_TS + 100)]
    earlier = [row_for(1, "dhcp_lease", BOUND_MAC, "192.0.2.77", ts=BASE_TS + 10)]
    assert send(env, body(later)).json()["accepted_count"] == 1
    assert send(env, body(earlier)).json()["accepted_count"] == 1
    # Arrival order is the evaluation order: the later one had no earlier sighting yet, and the
    # late one finds nothing earlier either. Nothing is retroactively re-decided.
    assert alerts(env) == []
    assert [(o, why) for r, o, why in rules(env) if r == "ID-001"] == [
        ("not_applicable", "no_prior_observation"),
        ("not_applicable", "no_prior_observation"),
    ]


# ------------------------------------------------------------------ bindings API


def test_binding_validation_cross_tenant_and_cross_segment(sensor_env):
    env = sensor_env
    device = configure(env, bind=False)
    headers = mutation_headers(env.info)
    segment, _, _ = second_segment_sensor(env)

    def create(**overrides):
        payload = {
            "device_id": str(device),
            "capture_segment_id": env.segment["id"],
            "mac": BOUND_MAC,
            "rationale": "Synthetic binding for validation",
            **overrides,
        }
        return env.auth.client.post("/api/v1/device-bindings", headers=headers, json=payload)

    # Excluded or malformed MACs never reach the database.
    for bad in ("00:1a:2b:3c:4d:5e", "02:00:5e:10:00", "02:00:5e:10:00:0g", "zz", ""):
        assert create(mac=bad).status_code == 422, bad
    # The device must already be placed on the segment by a static mapping.
    cross_segment = create(capture_segment_id=segment["id"])
    assert cross_segment.status_code == 422
    assert cross_segment.json()["error"]["code"] == "binding_segment_mismatch"
    assert create(device_id=str(uuid4())).status_code == 404
    assert create(capture_segment_id=str(uuid4())).status_code == 404
    ok = create()
    assert ok.status_code == 201, ok.text
    duplicate = create()
    assert duplicate.status_code == 409 and duplicate.json()["error"]["code"] == "binding_exists"
    # A foreign tenant sees none of it and cannot bind against our device or segment.
    env.auth.client.cookies.clear()
    info = signin(env.auth, "foreign", tenant="lab-b")
    h = mutation_headers(info)
    assert env.auth.client.get("/api/v1/device-bindings").json()["items"] == []
    assert env.auth.client.get(f"/api/v1/device-bindings/{ok.json()['id']}").status_code == 404
    assert (
        env.auth.client.get(f"/api/v1/device-bindings/{ok.json()['id']}/revisions").status_code
        == 404
    )
    taken = env.auth.client.post(
        "/api/v1/device-bindings",
        headers=h,
        json={
            "device_id": str(device),
            "capture_segment_id": env.segment["id"],
            "mac": OTHER_MAC,
            "rationale": "Foreign tenant must not bind this device",
        },
    )
    assert taken.status_code == 404
    revise = env.auth.client.post(
        f"/api/v1/device-bindings/{ok.json()['id']}/revisions",
        headers=h,
        json={"version": 1, "state": "retired", "rationale": "Foreign retirement attempt"},
    )
    assert revise.status_code == 404
    assert env.auth.client.get("/api/v1/identity-observations").json()["items"] == []


def test_bindings_are_administrator_writes_with_csrf_and_analyst_reads(sensor_env):
    env = sensor_env
    device = configure(env, bind=False)
    payload = {
        "device_id": str(device),
        "capture_segment_id": env.segment["id"],
        "mac": BOUND_MAC,
        "rationale": "Synthetic binding for authorization",
    }
    # No CSRF token or a foreign origin is rejected.
    assert env.auth.client.post("/api/v1/device-bindings", json=payload).status_code in (401, 403)
    ok = env.auth.client.post(
        "/api/v1/device-bindings", headers=mutation_headers(env.info), json=payload
    )
    assert ok.status_code == 201
    env.auth.client.cookies.clear()
    analyst = signin(env.auth, "analyst")
    assert env.auth.client.get("/api/v1/device-bindings").status_code == 200
    denied = env.auth.client.post(
        "/api/v1/device-bindings",
        headers=mutation_headers(analyst),
        json={**payload, "mac": OTHER_MAC},
    )
    assert denied.status_code == 403
    env.auth.client.cookies.clear()
    signin(env.auth, "viewer")
    assert env.auth.client.get("/api/v1/device-bindings").status_code == 403
    assert env.auth.client.get("/api/v1/identity-observations").status_code == 403
    assert env.auth.client.get("/api/v1/identity/settings").status_code == 403


# ------------------------------------------------------------------ ingest boundaries


def test_excluded_fields_segment_and_payload_are_rejected_per_row(sensor_env):
    env = sensor_env
    configure(env)
    enable(env)
    rows = [
        row_for(1, "dhcp_lease", BOUND_MAC, "192.0.2.77", hostname="infusion-pump-7"),
        row_for(2, "dhcp_lease", BOUND_MAC, "192.0.2.77", client_id="01:aa:bb"),
        row_for(3, "dhcp_lease", BOUND_MAC, "192.0.2.77", vendor_class="MSFT"),
        row_for(4, "dhcp_lease", BOUND_MAC, "192.0.2.77", fqdn="pump.example.test"),
        row_for(5, "dhcp_lease", BOUND_MAC, "192.0.2.77", payload="AAAA"),
        row_for(6, "dhcp_lease", "00:1a:2b:3c:4d:5e", "192.0.2.77"),
        row_for(7, "dhcp_lease", BOUND_MAC, "192.0.2.77", lease=30),
        row_for(8, "arp_observation", BOUND_MAC, "192.0.2.77", lease_seconds=60),
        row_for(9, "dhcp_lease", BOUND_MAC, "192.0.2.77", segment="not-this-segment"),
        {"stable_record_key": "malformed-0001", "zeek_json": "{"},
    ]
    result = send(env, body(rows)).json()
    assert result["accepted_count"] == 0 and result["rejected_count"] == 10
    assert result["results"][8]["code"] == "segment_mismatch"
    assert counts(env)[:4] == (0, 0, 0, 0)
    # The matching segment label is accepted; the body never selects a different segment.
    good = row_for(10, "dhcp_lease", BOUND_MAC, "192.0.2.77", segment="sensor-lab-a")
    assert send(env, body([good])).json()["accepted_count"] == 1


def test_body_cannot_select_tenant_or_sensor_and_credentials_are_required(sensor_env):
    env = sensor_env
    configure(env)
    enable(env)
    payload = body(fixture_rows("identity-v1-near-misses"))
    assert env.auth.client.post(PATH, json=payload).status_code == 401
    forged = {**payload, "tenant_id": str(uuid4()), "sensor_id": str(uuid4())}
    assert send(env, forged).status_code == 422
    assert counts(env)[:4] == (0, 0, 0, 0)


def test_replay_and_conflict_are_idempotent(sensor_env):
    env = sensor_env
    configure(env)
    enable(env)
    payload = body(fixture_rows("identity-v1-positive"))
    assert send(env, payload).json()["accepted_count"] == 4
    before = counts(env)
    for _ in range(2):
        replay = send(env, payload).json()
        assert replay["duplicate_count"] == 4 and replay["accepted_count"] == 0
    assert counts(env) == before
    key = payload["records"][0]["stable_record_key"]
    changed = row_for(1, "dhcp_lease", BOUND_MAC, "192.0.2.99", ts=BASE_TS + 10)
    changed["stable_record_key"] = key
    conflict = send(env, body([changed])).json()
    assert conflict["results"][0]["code"] == "record_conflict" and conflict["rejected_count"] == 1
    assert counts(env) == before


# ------------------------------------------------------------------ reads, resolver


def test_observation_reads_filters_paging_and_detail(sensor_env):
    env = sensor_env
    configure(env)
    enable(env)
    assert send(env, body(fixture_rows("identity-v1-positive"))).status_code == 200
    page = env.auth.client.get("/api/v1/identity-observations", params={"limit": 3}).json()
    assert len(page["items"]) == 3 and page["next_cursor"]
    rest = env.auth.client.get(
        "/api/v1/identity-observations", params={"limit": 3, "after": page["next_cursor"]}
    ).json()
    assert len(rest["items"]) == 1 and rest["next_cursor"] is None
    only_arp = env.auth.client.get(
        "/api/v1/identity-observations", params={"observation_kind": "arp_observation"}
    ).json()["items"]
    assert len(only_arp) == 2 and all(i["identity_method"] == "unresolved" for i in only_arp)
    bound = env.auth.client.get(
        "/api/v1/identity-observations", params={"ip": "192.0.2.77"}
    ).json()["items"]
    assert len(bound) == 1 and bound[0]["identity_method"] == "dhcp_lease"
    assert bound[0]["identity_confidence"] == "medium"
    detail = env.auth.client.get(f"/api/v1/identity-observations/{bound[0]['id']}").json()
    assert {e["rule_id"] for e in detail["evaluations"]} == {"ID-001", "ID-002"}
    assert env.auth.client.get(f"/api/v1/identity-observations/{uuid4()}").status_code == 404
    # A cursor is bound to its filters.
    mismatch = env.auth.client.get(
        "/api/v1/identity-observations",
        params={"after": page["next_cursor"], "observation_kind": "arp_observation"},
    )
    assert mismatch.status_code == 422


def test_resolver_precedence_static_then_lease_then_arp_and_ambiguity(sensor_env):
    env = sensor_env
    configure(env)
    enable(env)
    segment = env.segment["id"]

    def resolve(address, offset):
        at = datetime.fromtimestamp(BASE_TS + offset, UTC).isoformat()
        return env.auth.client.get(
            "/api/v1/identity/resolution",
            params={"capture_segment_id": segment, "address": address, "at": at},
        ).json()

    rows = [
        row_for(1, "dhcp_lease", BOUND_MAC, "192.0.2.77", ts=BASE_TS + 10, lease=120),
        row_for(2, "arp_observation", "02:00:5e:10:00:02", "192.0.2.50", ts=BASE_TS + 10),
    ]
    assert send(env, body(rows)).json()["accepted_count"] == 2
    static = resolve(STATIC_ADDRESS, 30)
    assert (static["identity_method"], static["identity_confidence"]) == ("static_ip", "high")
    lease = resolve("192.0.2.77", 30)
    assert (lease["status"], lease["identity_method"], lease["identity_confidence"]) == (
        "resolved",
        "dhcp_lease",
        "medium",
    )
    assert resolve("192.0.2.77", 10 + 120)["status"] == "unknown"  # the lease has ended
    arp_only = resolve("192.0.2.50", 30)  # claimed by an unbound MAC: not an identity
    assert arp_only["status"] == "unknown"
    # Two claimants of one address are reported as ambiguous, never resolved to a guess.
    assert (
        send(
            env,
            body(
                [row_for(3, "arp_observation", "02:00:5e:10:00:03", "192.0.2.50", ts=BASE_TS + 20)]
            ),
        ).json()["accepted_count"]
        == 1
    )
    ambiguous = resolve("192.0.2.50", 30)
    assert ambiguous["status"] == "ambiguous" and ambiguous["conflicting_mac_count"] == 2
    assert ambiguous["device_id"] is None and ambiguous["identity_method"] == "unresolved"


def test_arp_for_a_bound_mac_resolves_at_low_confidence(sensor_env):
    env = sensor_env
    configure(env)
    enable(env)
    assert (
        send(
            env, body([row_for(1, "arp_observation", BOUND_MAC, "192.0.2.77", ts=BASE_TS + 10)])
        ).json()["accepted_count"]
        == 1
    )
    at = datetime.fromtimestamp(BASE_TS + 60, UTC).isoformat()
    got = env.auth.client.get(
        "/api/v1/identity/resolution",
        params={"capture_segment_id": env.segment["id"], "address": "192.0.2.77", "at": at},
    ).json()
    assert (got["identity_method"], got["identity_confidence"]) == ("arp_observation", "low")
    stale = datetime.fromtimestamp(BASE_TS + 10 + 301, UTC).isoformat()
    gone = env.auth.client.get(
        "/api/v1/identity/resolution",
        params={"capture_segment_id": env.segment["id"], "address": "192.0.2.77", "at": stale},
    ).json()
    assert gone["status"] == "unknown"


# ------------------------------------------------------------------ database constraints


def test_database_pins_each_identity_rule_classification_and_evidence_shape(sensor_env):
    env = sensor_env
    configure(env)
    enable(env)
    assert send(env, body(fixture_rows("identity-v1-positive"))).status_code == 200
    for statement in (
        "UPDATE signal_alerts SET severity = 'medium' WHERE rule_id = 'ID-001'",
        "UPDATE signal_alerts SET severity = 'low' WHERE rule_id = 'ID-002'",
        "UPDATE signal_alerts SET identity_confidence = 'high' WHERE rule_id = 'ID-001'",
        "UPDATE signal_alerts SET evidence_confidence = 'high' WHERE rule_id = 'ID-002'",
        "UPDATE signal_alerts SET family = 'dns' WHERE rule_id = 'ID-001'",
        "UPDATE identity_rule_evaluations SET eval_reason = 'single_mac_claim' "
        "WHERE rule_id = 'ID-001'",
        "UPDATE passive_identity_observations SET mac = '00:1a:2b:3c:4d:5e'",
        "UPDATE device_hardware_bindings SET mac = '00:1a:2b:3c:4d:5e'",
        "UPDATE signal_alert_evidence SET device_id = NULL WHERE rule_id = 'ID-001'",
    ):
        with pytest.raises(IntegrityError):
            with env.auth.engine.begin() as connection:
                connection.execute(text(statement))
    # Evidence cannot point at a non-matching evaluation or another subject.
    with transaction(env.auth.engine) as session:
        unmatched = session.scalar(
            select(IdentityRuleEvaluation.id).where(
                IdentityRuleEvaluation.eval_outcome == "not_matched"
            )
        )
        alert = session.scalar(select(SignalAlert.id).where(SignalAlert.rule_id == "ID-001"))
        device = session.scalar(
            select(SignalAlert.device_id).where(SignalAlert.rule_id == "ID-001")
        )
    with pytest.raises(IntegrityError):
        with env.auth.engine.begin() as connection:
            connection.execute(
                text(
                    "INSERT INTO signal_alert_evidence (id, tenant_id, alert_id, evidence_kind, "
                    "identity_evaluation_id, device_id, rule_id, rule_version, evaluation_outcome) "
                    "SELECT gen_random_uuid(), tenant_id, :alert, 'identity_evaluation', :ev, "
                    ":device, 'ID-001', 1, 'matched' FROM signal_alerts WHERE id = :alert"
                ),
                {"alert": alert, "ev": unmatched, "device": device},
            )
    assert UUID(str(alert))


# ------------------------------------------------------------------ unified workflow end to end

INCIDENTS = "/api/v1/incidents"


def write(env, path, payload, *, method="POST", kind="signal"):
    return env.auth.client.request(
        method, path, params={"kind": kind}, headers=mutation_headers(env.info), json=payload
    )


def test_identity_alert_takes_the_unified_workflow_exports_and_projections(sensor_env):
    env = sensor_env
    configure(env)
    enable(env)
    assert send(env, body(fixture_rows("identity-v1-positive"))).status_code == 200
    incidents = env.auth.client.get(INCIDENTS, params={"kind": "signal"}).json()["items"]
    assert len(incidents) == 2
    assert {i["family"] for i in incidents} == {"identity"}
    assert sorted(i["severity_max"] for i in incidents) == ["low", "medium"]
    by_subject = {i["subject_kind"]: i for i in incidents}
    conflict = by_subject["segment_address"]
    assert conflict["device_id"] is None and conflict["subject_ip"] == "192.0.2.50"
    listed = env.auth.client.get(INCIDENTS, params={"rule_id": "ID-002"}).json()["items"]
    assert [item["id"] for item in listed] == [conflict["id"]]
    alert = next(a for a in alerts(env) if a["rule_id"] == "ID-002")
    path = f"{INCIDENTS}/{conflict['id']}"
    version = 1
    for action, payload, method in (
        ("notes", {"body": "Reviewed by hand."}, "POST"),
        (
            "assignment",
            {
                "rationale": "Assign human investigation to a lab analyst",
                "assigned_user_id": str(env.auth.ids["analyst"]),
            },
            "PATCH",
        ),
        (
            "status",
            {"rationale": "Human review of synthetic evidence", "status": "under_review"},
            "PATCH",
        ),
    ):
        response = write(
            env,
            f"{path}/{action}",
            {"operation_id": str(uuid4()), "expected_version": version, **payload},
            method=method,
        )
        assert response.status_code == 200, response.text
        version += 1
    # A later match in the same bucket never changes the human disposition.
    later = [row_for(9, "arp_observation", "02:00:5e:10:00:07", "192.0.2.50", ts=BASE_TS + 1050)]
    assert send(env, body(later)).json()["accepted_count"] == 1
    after = env.auth.client.get(path, params={"kind": "signal"}).json()
    assert after["status"] == "under_review" and after["version"] == version
    current = env.auth.client.get(f"{ALERTS}/{alert['id']}", params={"kind": "signal"}).json()
    assert current["match_count"] == 2
    hold = env.auth.client.patch(
        path + "/retention-hold",
        params={"kind": "signal"},
        headers=mutation_headers(env.info),
        json={
            "held": True,
            "expected_hold_version": 0,
            "expected_investigation_version": version,
            "operation_id": str(uuid4()),
        },
    )
    assert hold.status_code == 200, hold.text
    created = env.auth.client.post(
        INCIDENTS,
        headers=mutation_headers(env.info),
        json={
            "operation_id": str(uuid4()),
            "title": "Manual identity review",
            "summary": "Human review of a synthetic identity alert.",
        },
    ).json()
    attached = write(
        env,
        f"{INCIDENTS}/{created['incident_id']}/alerts",
        {
            "operation_id": str(uuid4()),
            "expected_version": 1,
            "rationale": "Correlate the synthetic identity alert by hand",
            "alert_kind": "signal",
            "alert_id": alert["id"],
        },
        kind="manual",
    )
    assert attached.status_code == 200, attached.text
    # Exports, bundle and assistance never carry a hardware address or an observed address.
    headers = mutation_headers(env.info)
    exported = env.auth.client.post(
        "/api/v1/exports",
        headers=headers,
        json={"resource": "incidents", "records": [{"kind": "signal", "id": conflict["id"]}]},
    )
    assert exported.status_code == 200, exported.text
    bundle = env.auth.client.get(f"{path}/evidence-bundle", params={"kind": "signal"})
    assert bundle.status_code == 200, bundle.text
    facts = bundle.json()["minimized_evidence"]["alerts"][0]
    assert facts["family"] == "identity" and facts["rule_id"] == "ID-002"
    assert facts["evidence_names_excluded"] is True and facts["device_ref"] is None
    assistance = env.auth.client.post(
        f"{path}/assistance", params={"kind": "signal"}, headers=headers
    )
    assert assistance.status_code == 200, assistance.text
    assert "not established cause" in assistance.text
    for text_value in (exported.text, bundle.text, assistance.text):
        assert "02:00:5e" not in text_value and "192.0.2.50" not in text_value
    saved = env.auth.client.post(
        "/api/v1/saved-filters",
        headers=headers,
        json={
            "name": "Identity alerts",
            "selection": {
                "resource": "alerts",
                "filters": {"kind": "signal", "rule_id": "ID-002"},
            },
        },
    )
    assert saved.status_code == 201, saved.text
    summary = env.auth.client.get("/api/v1/dashboard/summary").json()
    assert summary["alerts"]["signal"] == "2" and summary["incidents"]["signal"] == "2"
    assert summary["alerts"]["low"] == "1" and summary["alerts"]["medium"] == "1"
    # A foreign tenant sees none of it.
    env.auth.client.cookies.clear()
    info = signin(env.auth, "foreign", tenant="lab-b")
    for target in (
        f"{ALERTS}/{alert['id']}",
        f"{ALERTS}/{alert['id']}/evidence",
        path,
        f"{path}/history",
        f"{path}/evidence-bundle",
    ):
        assert env.auth.client.get(target, params={"kind": "signal"}).status_code == 404, target
    foreign = env.auth.client.post(
        f"{path}/assistance", params={"kind": "signal"}, headers=mutation_headers(info)
    )
    assert foreign.status_code == 404


# ------------------------------------------------------------------ retention and migration


def test_identity_retention_period_is_policy_level_disabled_by_default(inventory_env):
    env = inventory_env
    headers = mutation_headers(env.info)
    initial = env.auth.client.get("/api/v1/retention-policy")
    assert initial.status_code == 200, initial.text
    assert initial.json()["passive_identity_days"] is None
    response = env.auth.client.patch(
        "/api/v1/retention-policy",
        headers=headers,
        json={
            "version": 0,
            "passive_identity_days": 30,
            "rationale": "Synthetic passive identity retention",
        },
    )
    assert response.status_code == 200, response.text
    assert response.json()["passive_identity_days"] == 30
    assert response.json()["dns_observation_days"] is None
    for bad in (0, 3651, "30", True):
        rejected = env.auth.client.patch(
            "/api/v1/retention-policy",
            headers=headers,
            json={
                "version": 1,
                "passive_identity_days": bad,
                "rationale": "Synthetic passive identity retention",
            },
        )
        assert rejected.status_code == 422


def test_migration_roundtrip_and_downgrade_refuses_identity_data(sensor_env):
    env = sensor_env
    with env.auth.engine.begin() as connection:
        command.downgrade(migration_config(connection), "0044_signal_alerts")
        command.upgrade(migration_config(connection), "head")
        command.check(migration_config(connection))
        # The two identity rules are catalogued with the digests the code computes.
        digests = dict(
            connection.execute(
                text("SELECT rule_id, spec_sha256 FROM rule_definitions WHERE rule_id LIKE 'ID-%'")
            ).all()
        )
    assert digests == {"ID-001": spec_digest(ID_001_SPEC), "ID-002": spec_digest(ID_002_SPEC)}
    configure(env)
    enable(env)
    assert send(env, body(fixture_rows("identity-v1-positive"))).status_code == 200
    with pytest.raises(RuntimeError, match="Passive identity data"):
        with env.auth.engine.begin() as connection:
            command.downgrade(migration_config(connection), "0044_signal_alerts")
    with env.auth.engine.begin() as connection:
        assert connection.scalar(text("SELECT version_num FROM alembic_version")) == MIGRATION_HEAD
        assert connection.scalar(text("SELECT count(*) FROM signal_alerts")) == 2
