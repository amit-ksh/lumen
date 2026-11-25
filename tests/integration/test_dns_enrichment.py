"""Synthetic DNS enrichment and DNS-001 (ADR-0047) against real PostgreSQL."""

import json
from datetime import timedelta
from uuid import uuid4

import pytest
from alembic import command
from mediguard_api.audit.models import AuditEvent
from mediguard_api.audit.service import verify_chain
from mediguard_api.db import MIGRATION_HEAD, transaction
from mediguard_api.dns.models import DnsObservation
from mediguard_api.signals.models import SignalAlert
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError

from tests.conftest import migration_config
from tests.integration.auth_support import ORIGIN, mutation_headers, signin
from tests.integration.dns_support import (
    APPROVED,
    BASE_TS,
    PATH,
    body,
    configure,
    counts,
    enable,
    fixture_rows,
    row_for,
    send,
)
from tests.integration.test_source_sessions import another_sensor

pytestmark = pytest.mark.postgres


def observations(env):
    with transaction(env.auth.engine) as session:
        return list(session.scalars(select(DnsObservation).order_by(DnsObservation.observed_at)))


def alerts(env):
    with transaction(env.auth.engine) as session:
        return list(session.scalars(select(SignalAlert)))


# ------------------------------------------------------------------ off by default


def test_disabled_workspace_refuses_and_stores_nothing(sensor_env):
    env = sensor_env
    configure(env)
    before = counts(env)
    # Sensor opt-in alone is not enough; the workspace switch is off by default.
    sensor_only = env.auth.client.patch(
        f"/api/v1/dns/sensors/{env.sensor['id']}",
        headers=mutation_headers(env.info),
        json={"version": 1, "opted_in": True},
    )
    assert sensor_only.status_code == 200
    audit_after_toggle = counts(env)[3]
    response = send(env, body(fixture_rows("dns-v1-positive")))
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "dns_enrichment_disabled"
    assert counts(env)[:3] == before[:3] == (0, 0, 0)
    assert counts(env)[3] == audit_after_toggle  # not even an audit row for a refusal
    settings = env.auth.client.get("/api/v1/dns/settings").json()
    assert settings["enabled"] is False and settings["workspace_version"] == 0


def test_sensor_must_opt_in_even_when_workspace_enabled(sensor_env):
    env = sensor_env
    configure(env)
    enable(env, sensor=False)
    response = send(env, body(fixture_rows("dns-v1-positive")))
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "dns_sensor_not_enabled"
    assert counts(env)[:3] == (0, 0, 0)


def test_live_sensors_can_never_opt_in_or_ingest(sensor_env):
    env = sensor_env
    live = another_sensor(env, mode="live")["sensor"]
    response = env.auth.client.patch(
        f"/api/v1/dns/sensors/{live['id']}",
        headers=mutation_headers(env.info),
        json={"version": 1, "opted_in": True},
    )
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "source_mode_unavailable"


def test_disabling_again_stops_ingest_and_hides_observed_names(sensor_env):
    env = sensor_env
    configure(env)
    enable(env)
    assert send(env, body(fixture_rows("dns-v1-near-misses"))).status_code == 200
    off = env.auth.client.patch(
        "/api/v1/dns/settings",
        headers=mutation_headers(env.info),
        json={"workspace_version": 1, "enabled": False},
    )
    assert off.status_code == 200 and off.json()["enabled"] is False
    assert send(env, body(fixture_rows("dns-v1-positive"))).status_code == 409
    assert len(observations(env)) == 4  # earlier rows remain until retention removes them


# ------------------------------------------------------------------ ingest and rule


def test_positive_fixture_creates_one_explainable_low_alert(sensor_env):
    env = sensor_env
    device = configure(env)
    enable(env)
    first = send(env, body(fixture_rows("dns-v1-positive")))
    assert first.status_code == 200, first.text
    receipt = first.json()
    assert (receipt["accepted_count"], receipt["duplicate_count"], receipt["rejected_count"]) == (
        3,
        0,
        0,
    )
    assert first.headers["cache-control"] == "no-store"
    rows = observations(env)
    assert [item.query for item in rows] == [
        "updates.vendor-lab.test",
        "evilcorp.example.test",  # sibling-label trick: ends with the approved text, not a label
        "corp.example.test.vendor-lab.test",
    ]
    assert {item.eval_outcome for item in rows} == {"matched"}
    assert {item.eval_reason for item in rows} == {"domain_not_approved"}
    assert all(item.device_id == device and item.identity_confidence == "high" for item in rows)
    assert all(item.received_at != item.observed_at for item in rows)
    stored = alerts(env)
    assert len(stored) == 1
    alert = stored[0]
    assert (alert.severity, alert.evidence_confidence, alert.identity_confidence) == (
        "low",
        "high",
        "high",
    )
    assert alert.match_count == 3 and alert.rule_id == "DNS-001" and alert.rule_version == 1
    detail = env.auth.client.get(f"/api/v1/alerts/{alert.id}", params={"kind": "signal"})
    assert detail.status_code == 200, detail.text
    view = detail.json()
    assert view["kind"] == "signal" and view["family"] == "dns" and view["match_count"] == 3
    assert view["rule_id"] == "DNS-001" and len(view["spec_sha256"]) == 64
    assert (view["severity"], view["evidence_confidence"], view["identity_confidence"]) == (
        "low",
        "high",
        "high",
    )
    assert view["time_basis"] == "source_event_time"
    assert "not proof of compromise" in view["description"]
    evidence = env.auth.client.get(
        f"/api/v1/alerts/{alert.id}/evidence", params={"kind": "signal"}
    ).json()
    assert evidence["total_matches"] == 3 and len(evidence["items"]) == 3
    assert {item["query"] for item in evidence["items"]} == {row.query for row in rows}
    assert all(item["approved_domains"] == [APPROVED] for item in evidence["items"])
    assert all(item["baseline_version"] == 1 for item in evidence["items"])
    listing = env.auth.client.get("/api/v1/alerts", params={"kind": "signal"}).json()
    assert [item["id"] for item in listing["items"]] == [str(alert.id)]
    with transaction(env.auth.engine) as session:
        assert verify_chain(session, env.auth.scope).valid
        actions = set(session.scalars(select(AuditEvent.action)))
    assert {"dns.ingest_recorded", "alert.created", "alert.evidence_added"} <= actions
    assert {"incident.created", "incident.alert_linked"} <= actions


def test_near_misses_do_not_alert_including_case_variant_and_trailing_dot(sensor_env):
    env = sensor_env
    configure(env)
    enable(env)
    response = send(env, body(fixture_rows("dns-v1-near-misses")))
    assert response.json()["accepted_count"] == 4
    rows = observations(env)
    assert [item.query for item in rows] == [
        "corp.example.test",
        "api.corp.example.test",
        "api.corp.example.test",  # case variant and trailing dot normalized
        "a.b.c.corp.example.test",
    ]
    assert {item.eval_outcome for item in rows} == {"not_matched"}
    assert {item.eval_reason for item in rows} == {"within_approved_domains"}
    assert alerts(env) == []


def test_replay_and_conflicts_never_duplicate_observations_or_alerts(sensor_env):
    env = sensor_env
    configure(env)
    enable(env)
    payload = body(fixture_rows("dns-v1-positive"))
    first = send(env, payload).json()
    assert send(env, payload).json()["duplicate_count"] == 3  # same batch id
    again = send(env, body(fixture_rows("dns-v1-positive"))).json()  # new batch id, same keys
    assert (again["accepted_count"], again["duplicate_count"]) == (0, 3)
    assert [r["observation_id"] for r in again["results"]] == [
        r["observation_id"] for r in first["results"]
    ]
    assert counts(env)[:3] == (3, 1, 3)
    changed = fixture_rows("dns-v1-positive")
    record = json.loads(changed[0]["zeek_json"])
    record["answers"] = ["203.0.113.250"]
    changed[0]["zeek_json"] = json.dumps(record)
    conflict = send(env, body(changed)).json()
    assert conflict["results"][0]["outcome"] == "rejected"
    assert conflict["results"][0]["code"] == "record_conflict"
    assert conflict["duplicate_count"] == 2
    assert counts(env)[:3] == (3, 1, 3)
    # A fresh uid for identical facts is still the same record.
    uid_changed = fixture_rows("dns-v1-positive")
    record = json.loads(uid_changed[1]["zeek_json"])
    record["uid"] = "FreshUidDns"
    uid_changed[1]["zeek_json"] = json.dumps(record)
    assert send(env, body(uid_changed)).json()["duplicate_count"] == 3
    # Same batch twice with a mixed receipt is deterministic.
    mixed = body(
        [*fixture_rows("dns-v1-near-misses")[:1], {"stable_record_key": "bad-1", "zeek_json": "[]"}]
    )
    ack = send(env, mixed).json()
    assert [r["outcome"] for r in ack["results"]] == ["accepted", "rejected"]
    assert send(env, mixed).json()["duplicate_count"] == 1


def test_event_bucket_groups_and_new_bucket_makes_a_new_alert(sensor_env):
    env = sensor_env
    configure(env)
    enable(env)
    rows = [
        row_for(1, "a.vendor-lab.test", ts=BASE_TS + 10),
        row_for(2, "b.vendor-lab.test", ts=BASE_TS + 20),
        row_for(3, "c.vendor-lab.test", ts=BASE_TS + 400),  # next 300s bucket
    ]
    assert send(env, body(rows)).json()["accepted_count"] == 3
    stored = sorted(alerts(env), key=lambda item: item.bucket_at)
    assert [item.match_count for item in stored] == [2, 1]
    assert stored[1].bucket_at - stored[0].bucket_at == timedelta(seconds=300)


@pytest.mark.parametrize(
    "setup,reason",
    [
        ({"baseline": False}, "baseline_not_active"),
        ({"domains": ()}, "domain_baseline_not_configured"),
        ({"confidence": "medium"}, "identity_not_high"),
        ({"duplicate_address": True}, "identity_unresolved"),
    ],
)
def test_rule_requires_unambiguous_high_identity_and_an_active_domain_baseline(
    sensor_env, setup, reason
):
    env = sensor_env
    configure(env, **setup)
    enable(env)
    assert send(env, body([row_for(1, "x.vendor-lab.test")])).json()["accepted_count"] == 1
    [item] = observations(env)
    assert (item.eval_outcome, item.eval_reason) == ("not_applicable", reason)
    assert alerts(env) == []
    if reason == "identity_unresolved":
        assert item.identity_status == "ambiguous" and item.device_id is None


def test_unknown_origin_address_is_unresolved_not_guessed(sensor_env):
    env = sensor_env
    configure(env)
    enable(env)
    send(env, body([row_for(1, "x.vendor-lab.test", orig="192.0.2.99")]))
    [item] = observations(env)
    assert item.identity_status == "unknown" and item.eval_reason == "identity_unresolved"
    assert alerts(env) == []


def test_hostile_rows_are_rejected_without_storing_values(sensor_env):
    env = sensor_env
    configure(env)
    enable(env)
    base = json.loads(row_for(1, "ok.vendor-lab.test")["zeek_json"])
    hostile = [
        {**base, "query": "real-customer.example.com"},
        {**base, "query": "ok.vendor-lab.test", "id.orig_p": 1234},
        {**base, "payload": "AAAA"},
        {**base, "query": "<img src=x onerror=alert(1)>.test"},
        {**base, "qtype_name": "TXT"},
        {**base, "answers": ["not-an-ip.test"]},
        {**base, "query": ("a" * 64) + ".test"},
    ]
    rows = [
        {"stable_record_key": f"hostile-{index}", "zeek_json": json.dumps(item)}
        for index, item in enumerate(hostile)
    ]
    receipt = send(env, body(rows)).json()
    assert receipt["rejected_count"] == 7 and receipt["accepted_count"] == 0
    assert {r["code"] for r in receipt["results"]} == {"invalid_dns_query"}
    oversized = [{"stable_record_key": "hostile-big", "zeek_json": "x" * 16_385}]
    assert send(env, body(oversized)).status_code == 422  # bounded before parsing
    assert counts(env)[:3] == (0, 0, 0)
    assert "onerror" not in json.dumps(receipt) and "example.com" not in json.dumps(receipt)


def test_body_identity_fields_are_not_authoritative(sensor_env):
    env = sensor_env
    configure(env)
    enable(env)
    forged = body([row_for(1, "x.vendor-lab.test")], sensor_id=str(uuid4()), tenant_id=str(uuid4()))
    assert send(env, forged).status_code == 422
    assert counts(env)[:3] == (0, 0, 0)
    inner = json.loads(row_for(2, "y.vendor-lab.test")["zeek_json"])
    inner["sensor_id"] = str(uuid4())
    assert (
        send(env, body([{"stable_record_key": "inner-1", "zeek_json": json.dumps(inner)}])).json()[
            "results"
        ][0]["code"]
        == "invalid_dns_query"
    )
    assert send(env, body([row_for(3, "z.vendor-lab.test")])).status_code == 200
    [item] = observations(env)
    assert item.sensor_id == __import__("uuid").UUID(env.sensor["id"])
    assert item.tenant_id == env.auth.scope.tenant_id


def test_unauthenticated_oversized_and_cross_sensor_ingest(sensor_env):
    env = sensor_env
    configure(env)
    enable(env)
    assert env.auth.client.post(PATH, json=body(fixture_rows("dns-v1-positive"))).status_code == 401
    assert (
        send(env, body(fixture_rows("dns-v1-positive")), token="mgs1." + "A" * 150).status_code
        == 401
    )
    too_many = [row_for(index, "x.vendor-lab.test") for index in range(501)]
    assert send(env, body(too_many)).status_code == 422
    assert send(env, {"batch_id": str(uuid4()), "records": []}).status_code == 422
    # A second sensor that never opted in cannot write even though the workspace is enabled.
    other = another_sensor(env)
    sent = env.auth.client.post(
        PATH,
        headers={"Authorization": "Bearer " + other["token"]},
        json=body([row_for(1, "x.vendor-lab.test")]),
    )
    assert sent.status_code == 409 and sent.json()["error"]["code"] == "dns_sensor_not_enabled"
    assert counts(env)[:3] == (0, 0, 0)


# ------------------------------------------------------------------ reads and authorization


def seeded(env):
    configure(env)
    enable(env)
    receipt = send(env, body(fixture_rows("dns-v1-positive"))).json()
    return receipt["results"][0]["observation_id"]


@pytest.mark.parametrize("role,expected", [("viewer", 403), ("analyst", 200), ("admin", 200)])
def test_dns_reads_are_analyst_and_above(sensor_env, role, expected):
    env = sensor_env
    observation = seeded(env)
    env.auth.client.cookies.clear()
    signin(env.auth, role)
    for target in (
        "/api/v1/events/dns",
        f"/api/v1/events/dns/{observation}",
    ):
        response = env.auth.client.get(target)
        assert response.status_code == expected, (target, response.text)
        assert response.headers["cache-control"] == "no-store"
    if role == "viewer":
        assert "vendor-lab" not in response.text


def test_unauthenticated_reads_and_non_admin_settings_are_denied(sensor_env):
    env = sensor_env
    observation = seeded(env)
    env.auth.client.cookies.clear()
    for target in (
        "/api/v1/events/dns",
        f"/api/v1/events/dns/{observation}",
        "/api/v1/alerts",
        "/api/v1/dns/settings",
    ):
        assert env.auth.client.get(target).status_code == 401
    for role in ("viewer", "analyst"):
        env.auth.client.cookies.clear()
        info = signin(env.auth, role)
        assert env.auth.client.get("/api/v1/dns/settings").status_code == 403
        for method, target, payload in (
            ("PATCH", "/api/v1/dns/settings", {"workspace_version": 1, "enabled": False}),
            ("PATCH", f"/api/v1/dns/sensors/{env.sensor['id']}", {"version": 2, "opted_in": False}),
        ):
            result = env.auth.client.request(
                method, target, json=payload, headers=mutation_headers(info)
            )
            assert result.status_code == 403
    assert env.auth.client.get("/api/v1/dns/settings").status_code == 403


@pytest.mark.parametrize("missing", ["Origin", "X-CSRF-Token"])
def test_settings_mutations_require_origin_and_csrf(sensor_env, missing):
    env = sensor_env
    headers = mutation_headers(env.info)
    del headers[missing]
    for method, target, payload in (
        ("PATCH", "/api/v1/dns/settings", {"workspace_version": 0, "enabled": True}),
        ("PATCH", f"/api/v1/dns/sensors/{env.sensor['id']}", {"version": 1, "opted_in": True}),
    ):
        assert (
            env.auth.client.request(method, target, json=payload, headers=headers).status_code
            == 403
        )
    assert env.auth.client.get("/api/v1/dns/settings").json()["enabled"] is False


def test_cross_tenant_reads_and_settings_are_isolated(sensor_env):
    env = sensor_env
    observation = seeded(env)
    alert = alerts(env)[0].id
    env.auth.client.cookies.clear()
    info = signin(env.auth, "foreign", tenant="lab-b")
    assert env.auth.client.get(f"/api/v1/events/dns/{observation}").status_code == 404
    assert (
        env.auth.client.get(f"/api/v1/alerts/{alert}", params={"kind": "signal"}).status_code == 404
    )
    assert env.auth.client.get("/api/v1/events/dns").json()["items"] == []
    assert env.auth.client.get("/api/v1/alerts", params={"kind": "signal"}).json()["items"] == []
    foreign = env.auth.client.get("/api/v1/dns/settings").json()
    assert foreign["enabled"] is False and foreign["sensors"] == []
    # A foreign administrator cannot opt in someone else's sensor.
    result = env.auth.client.patch(
        f"/api/v1/dns/sensors/{env.sensor['id']}",
        headers=mutation_headers(info),
        json={"version": 2, "opted_in": False},
    )
    assert result.status_code == 404
    assert (
        env.auth.client.get("/api/v1/events/dns", params={"device_id": str(uuid4())}).json()[
            "items"
        ]
        == []
    )
    # Foreign cursor and filter values never reach another tenant's rows.
    assert (
        env.auth.client.get("/api/v1/events/dns", params={"sensor_id": env.sensor["id"]}).json()[
            "items"
        ]
        == []
    )


def test_dns_event_pages_are_bounded_filtered_and_cursor_bound(sensor_env):
    env = sensor_env
    seeded(env)
    page = env.auth.client.get("/api/v1/events/dns", params={"limit": 2}).json()
    assert len(page["items"]) == 2 and page["next_cursor"]
    rest = env.auth.client.get(
        "/api/v1/events/dns", params={"limit": 2, "after": page["next_cursor"]}
    ).json()
    assert len(rest["items"]) == 1 and rest["next_cursor"] is None
    assert env.auth.client.get("/api/v1/events/dns", params={"limit": 101}).status_code == 422
    assert env.auth.client.get("/api/v1/events/dns", params={"limit": "x"}).status_code == 422
    stale = env.auth.client.get(
        "/api/v1/events/dns", params={"after": page["next_cursor"], "qtype": "AAAA"}
    )
    assert stale.status_code == 422  # cursor is bound to its filters
    filtered = env.auth.client.get("/api/v1/events/dns", params={"qtype": "AAAA"}).json()
    assert [item["query"] for item in filtered["items"]] == ["corp.example.test.vendor-lab.test"]
    assert (
        env.auth.client.get("/api/v1/events/dns", params=[("limit", 1), ("limit", 2)]).status_code
        == 422
    )
    assert env.auth.client.get("/api/v1/events/dns", params={"unknown": "1"}).status_code == 422
    assert env.auth.client.get(f"/api/v1/events/dns/{uuid4()}").status_code == 404
    detail = env.auth.client.get(f"/api/v1/events/dns/{page['items'][0]['id']}").json()
    assert detail["rule_id"] == "DNS-001" and detail["dns_fingerprint_version"] == 1
    assert "payload" not in json.dumps(detail)


def test_observed_names_on_connection_event_detail_are_correlated_and_bounded(sensor_env):
    from tests.integration.test_ingestion import body as conn_body
    from tests.integration.test_ingestion import send as conn_send
    from tests.integration.test_source_sessions import register

    env = sensor_env
    configure(env)
    enable(env)
    # Fixture connection: origin 192.0.2.11 -> 198.51.100.20 at 1793860200.123456.
    name = row_for(1, "lookup.vendor-lab.test", ts=BASE_TS - 60, answers=("198.51.100.20",))
    stale = row_for(2, "stale.vendor-lab.test", ts=BASE_TS - 900, answers=("198.51.100.20",))
    other_client = row_for(
        3, "other.vendor-lab.test", ts=BASE_TS - 30, orig="192.0.2.77", answers=("198.51.100.20",)
    )
    wrong_answer = row_for(
        4, "elsewhere.vendor-lab.test", ts=BASE_TS - 20, answers=("198.51.100.21",)
    )
    assert send(env, body([name, stale, other_client, wrong_answer])).json()["accepted_count"] == 4
    source = register(env).json()["source"]
    assert conn_send(env, conn_body(source)).status_code == 200
    events = env.auth.client.get("/api/v1/events").json()["items"]
    detail = env.auth.client.get(f"/api/v1/events/{events[0]['id']}")
    assert detail.status_code == 200, detail.text
    names = detail.json()["observed_names"]
    assert [item["query"] for item in names] == ["lookup.vendor-lab.test"]
    assert set(names[0]) == {"observation_id", "query", "qtype", "observed_at"}
    # Switching enrichment off removes the correlation from reads.
    off = env.auth.client.patch(
        "/api/v1/dns/settings",
        headers=mutation_headers(env.info),
        json={"workspace_version": 1, "enabled": False},
    )
    assert off.status_code == 200
    assert env.auth.client.get(f"/api/v1/events/{events[0]['id']}").json()["observed_names"] == []
    # Viewers cannot read event detail at all, so names stay analyst-only.
    env.auth.client.cookies.clear()
    signin(env.auth, "viewer")
    assert env.auth.client.get(f"/api/v1/events/{events[0]['id']}").status_code == 403


# ------------------------------------------------------------------ settings


def test_settings_versioning_idempotence_and_audit(sensor_env):
    env = sensor_env
    headers = mutation_headers(env.info)
    start = env.auth.client.get("/api/v1/dns/settings").json()
    assert start["enabled"] is False and start["workspace_version"] == 0
    assert [item["opted_in"] for item in start["sensors"]] == [False]
    stale = env.auth.client.patch(
        "/api/v1/dns/settings", headers=headers, json={"workspace_version": 3, "enabled": True}
    )
    assert stale.status_code == 409
    on = env.auth.client.patch(
        "/api/v1/dns/settings", headers=headers, json={"workspace_version": 0, "enabled": True}
    ).json()
    assert on["enabled"] is True and on["workspace_version"] == 1
    same = env.auth.client.patch(
        "/api/v1/dns/settings", headers=headers, json={"workspace_version": 1, "enabled": True}
    ).json()
    assert same["workspace_version"] == 1  # no change, no new version
    for payload in (
        {"workspace_version": 1, "enabled": "yes"},
        {"workspace_version": 1, "enabled": True, "extra": 1},
        {"enabled": True},
    ):
        assert (
            env.auth.client.patch("/api/v1/dns/settings", headers=headers, json=payload).status_code
            == 422
        )
    # The cosmetic workspace label keeps working and keeps the DNS switch.
    label = env.auth.client.patch(
        "/api/v1/settings", headers=headers, json={"version": 1, "display_label": "Renamed lab"}
    )
    assert label.status_code == 200, label.text
    assert env.auth.client.get("/api/v1/dns/settings").json()["enabled"] is True
    stale_sensor = env.auth.client.patch(
        f"/api/v1/dns/sensors/{env.sensor['id']}",
        headers=headers,
        json={"version": 9, "opted_in": True},
    )
    assert stale_sensor.status_code == 409
    with transaction(env.auth.engine) as session:
        assert verify_chain(session, env.auth.scope).valid
        changed = [
            event.details.get("fields_changed")
            for event in session.scalars(
                select(AuditEvent).where(AuditEvent.action == "settings.updated")
            )
        ]
    assert ["dns_enrichment_enabled"] in changed


# ------------------------------------------------------------------ baseline domains


def revision_path(env, device):
    return f"/api/v1/devices/{device}/baseline/revisions?capture_segment_id={env.segment['id']}"


def test_approved_domains_are_immutable_per_revision_and_carry_forward(inventory_env):
    env = inventory_env
    headers = mutation_headers(env.info)
    path = (
        f"/api/v1/devices/{env.device['id']}/baseline/revisions"
        f"?capture_segment_id={env.segment['id']}"
    )

    def publish(**overrides):
        payload = {
            "expected_version": 0,
            "rationale": "Reviewed fictional lab policy",
            "peers": [],
            "services": [],
            **overrides,
        }
        return env.auth.client.post(path, headers=headers, json=payload)

    first = publish(approved_domains=["Corp.Example.TEST.", "vendor-lab.test"])
    assert first.status_code == 201, first.text
    assert [item["suffix"] for item in first.json()["approved_domains"]] == [
        "corp.example.test",
        "vendor-lab.test",
    ]
    carried = publish(expected_version=1, peers=[{"address": "198.51.100.20"}])
    assert carried.status_code == 201
    assert [item["suffix"] for item in carried.json()["approved_domains"]] == [
        "corp.example.test",
        "vendor-lab.test",
    ]
    replaced = publish(expected_version=2, approved_domains=["only.example"])
    assert [item["suffix"] for item in replaced.json()["approved_domains"]] == ["only.example"]
    cleared = publish(expected_version=3, approved_domains=[])
    assert cleared.json()["approved_domains"] == []
    # Old revisions are immutable history.
    old = env.auth.client.get(
        f"/api/v1/baselines/{first.json()['baseline_id']}/revisions/{first.json()['id']}"
    ).json()
    assert [item["suffix"] for item in old["approved_domains"]] == [
        "corp.example.test",
        "vendor-lab.test",
    ]
    retired = publish(expected_version=4, state="retired", approved_domains=["x.test"])
    assert retired.status_code == 422
    ok_retired = publish(expected_version=4, state="retired")
    assert ok_retired.status_code == 201 and ok_retired.json()["approved_domains"] == []


@pytest.mark.parametrize(
    "domains",
    [
        ["example.com"],
        ["corp.test", "CORP.test."],
        ["test.local"],
        ["bad name.test"],
        ["a..test"],
        ["*.corp.test"],
        ["<script>.test"],
        ["x"],
        [""],
        ["a" * 64 + ".test"],
        [f"d{index}.test" for index in range(101)],
        "corp.test",
        [1],
    ],
)
def test_invalid_approved_domains_are_rejected_before_any_write(inventory_env, domains):
    env = inventory_env
    path = (
        f"/api/v1/devices/{env.device['id']}/baseline/revisions"
        f"?capture_segment_id={env.segment['id']}"
    )
    response = env.auth.client.post(
        path,
        headers=mutation_headers(env.info),
        json={
            "expected_version": 0,
            "rationale": "Reviewed fictional lab policy",
            "peers": [],
            "services": [],
            "approved_domains": domains,
        },
    )
    assert response.status_code == 422
    assert env.auth.client.get("/api/v1/baselines").json()["items"] == []


def test_domain_rows_are_database_constrained(inventory_env):
    env = inventory_env
    path = (
        f"/api/v1/devices/{env.device['id']}/baseline/revisions"
        f"?capture_segment_id={env.segment['id']}"
    )
    revision = env.auth.client.post(
        path,
        headers=mutation_headers(env.info),
        json={
            "expected_version": 0,
            "rationale": "Reviewed fictional lab policy",
            "peers": [],
            "services": [],
            "approved_domains": ["corp.example.test"],
        },
    ).json()
    for suffix in ("example.com", "CORP.TEST", "a..test", ""):
        with pytest.raises(IntegrityError):
            with env.auth.engine.begin() as connection:
                connection.execute(
                    text(
                        "INSERT INTO baseline_domains (id, tenant_id, revision_id, suffix) "
                        "VALUES (:id, :tenant, :revision, :suffix)"
                    ),
                    {
                        "id": uuid4(),
                        "tenant": env.auth.scope.tenant_id,
                        "revision": revision["id"],
                        "suffix": suffix,
                    },
                )
    with pytest.raises(IntegrityError):
        with env.auth.engine.begin() as connection:  # count must stay consistent with bounds
            connection.execute(text("UPDATE baseline_revisions SET domain_count = 101"))


def test_database_constrains_dns_rows(sensor_env):
    env = sensor_env
    configure(env)
    enable(env)
    assert send(env, body(fixture_rows("dns-v1-positive"))).status_code == 200
    for update in (
        "query = 'real.example.com'",
        "query = upper(query)",
        "qtype = 'TXT'",
        "transport = 'tls'",
        "eval_outcome = 'not_matched'",
        "device_id = NULL",
        "answers = ARRAY(SELECT '198.51.100.1'::inet FROM generate_series(1, 9))",
        "fingerprint = 'x'",
        "rule_id = 'NET-001'",
    ):
        with pytest.raises(IntegrityError):
            with env.auth.engine.begin() as connection:
                connection.execute(text("UPDATE dns_observations SET " + update))
    with pytest.raises(IntegrityError):
        with env.auth.engine.begin() as connection:
            connection.execute(text("UPDATE signal_alerts SET severity = 'medium'"))


# ------------------------------------------------------------------ retention and migration


def test_dns_retention_period_is_policy_level_disabled_by_default(inventory_env):
    env = inventory_env
    headers = mutation_headers(env.info)
    initial = env.auth.client.get("/api/v1/retention-policy")
    assert initial.status_code == 200, initial.text
    assert initial.json()["dns_observation_days"] is None
    response = env.auth.client.patch(
        "/api/v1/retention-policy",
        headers=headers,
        json={"version": 0, "dns_observation_days": 30, "rationale": "Synthetic DNS retention"},
    )
    assert response.status_code == 200, response.text
    assert response.json()["dns_observation_days"] == 30
    assert response.json()["completed_source_days"] is None
    for bad in (0, 3651, "30", True):
        rejected = env.auth.client.patch(
            "/api/v1/retention-policy",
            headers=headers,
            json={
                "version": 1,
                "dns_observation_days": bad,
                "rationale": "Synthetic DNS retention",
            },
        )
        assert rejected.status_code == 422


def test_migration_roundtrip_and_downgrade_refuses_dns_data(sensor_env):
    env = sensor_env
    with env.auth.engine.begin() as connection:
        command.downgrade(migration_config(connection), "0045_pcap_sources")
        command.upgrade(migration_config(connection), "head")
        command.check(migration_config(connection))
    configure(env)
    enable(env)
    assert send(env, body(fixture_rows("dns-v1-positive"))).status_code == 200
    with pytest.raises(RuntimeError, match="DNS enrichment data"):
        with env.auth.engine.begin() as connection:
            command.downgrade(migration_config(connection), "0045_pcap_sources")
    with env.auth.engine.begin() as connection:
        assert connection.scalar(text("SELECT version_num FROM alembic_version")) == MIGRATION_HEAD
    assert ORIGIN
