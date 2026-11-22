from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest
from mediguard_api.ai.schemas import BundleFacts, EvidenceBundle, canonical_facts, make_bundle
from pydantic import ValidationError

AT = datetime(2026, 11, 5, tzinfo=UTC)


def ref(tag, n):
    return tag + ":" + format(n, "064x")


def empty():
    return {
        "case": {
            "ref": ref("case", 1),
            "kind": "manual",
            "human_status": "open",
            "version": 1,
            "severity_max": None,
            "total_alerts": 0,
            "time_basis": "human_record_time",
            "created_at": AT,
            "updated_at": AT,
            "alerts_truncated": False,
        },
        "alerts": (),
        "events": (),
        "matches": (),
        "windows": (),
        "episodes": (),
    }


def test_empty_manual_bundle_roundtrips_and_keeps_local_identifiers_separate():
    facts = BundleFacts.model_validate(empty())
    local = (
        {
            "ref": ref("case", 1),
            "resource": "incident",
            "record_id": uuid4(),
            "kind": "manual",
            "parent_alert_id": None,
        },
    )
    bundle = make_bundle(facts, local, AT)
    decoded = EvidenceBundle.model_validate_json(bundle.model_dump_json())
    assert decoded == bundle
    assert decoded.minimized_evidence.case.severity_max is None
    assert str(decoded.local_references[0].record_id) not in facts.model_dump_json()
    assert make_bundle(facts, local, AT + timedelta(seconds=1)).facts_sha256 == bundle.facts_sha256


@pytest.mark.parametrize("field", ["title", "summary", "notes", "origin_ip", "password"])
def test_free_text_addresses_and_secrets_cannot_enter_minimized_case(field):
    data = empty()
    data["case"][field] = "untrusted synthetic value"
    with pytest.raises(ValidationError):
        BundleFacts.model_validate(data)


@pytest.mark.parametrize(
    "change",
    [
        {"version": True},
        {"total_alerts": True},
        {"alerts_truncated": 0},
        {"kind": "device_control"},
        {"ref": "192.0.2.1"},
        {"severity_max": "confirmed_compromise"},
        {"total_alerts": 1},
    ],
)
def test_empty_case_rejects_coercion_unknown_facts_and_unrepresented_alerts(change):
    data = empty()
    data["case"].update(change)
    with pytest.raises(ValidationError):
        BundleFacts.model_validate(data)


def network():
    data = empty()
    data["case"].update(
        kind="network", severity_max="medium", total_alerts=1, time_basis="source_event_time"
    )
    base = {
        "source_ref": ref("source", 1),
        "sensor_ref": ref("sensor", 1),
        "capture_segment_ref": ref("segment", 1),
        "source_type": "fixture",
        "clock_basis": "registered_fixture",
        "fixture_ref": ref("fixture", 1),
        "time_quality": "normal",
        "origin_ref": ref("address", 1),
        "responder_ref": ref("address", 2),
        "transport": "tcp",
        "connection_state": "S0",
        "identity_status": "resolved",
        "identity_method": "static_ip",
        "identity_confidence": "high",
        "device_ref": ref("device", 1),
        "mapping_ref": ref("mapping", 1),
        "mapping_revision_ref": ref("mapping_revision", 1),
        "baseline_ref": ref("baseline", 1),
        "baseline_revision_ref": ref("baseline_revision", 1),
        "baseline_reason": "active",
        "received_at": AT,
        "snapshot_at": AT,
    }
    data["events"] = tuple(
        {
            **base,
            "ref": ref("event", i),
            "observed_at": AT - timedelta(seconds=6 - i),
            "responder_port": 443,
        }
        for i in range(1, 7)
    )
    data["alerts"] = (
        {
            "ref": ref("alert", 2),
            "kind": "network",
            "rule_id": "NET-003",
            "rule_version": 1,
            "spec_sha256": "b" * 64,
            "severity": "medium",
            "evidence_confidence": "high",
            "identity_confidence": "high",
            "time_basis": "source_event_time",
            "device_ref": ref("device", 1),
            "responder_ref": ref("address", 2),
            "responder_port": 443,
            "transport": "tcp",
            "bucket_at": AT,
            "first_seen_at": AT,
            "last_seen_at": AT,
            "total_matches": 1,
            "matches_truncated": False,
            "windows_truncated": False,
            "created_at": AT,
            "updated_at": AT,
        },
    )
    data["matches"] = (
        {
            "ref": ref("match", 1),
            "alert_ref": ref("alert", 2),
            "event_ref": ref("event", 6),
            "reason": "failure_threshold",
        },
    )
    data["windows"] = (
        {
            "ref": ref("window", 1),
            "alert_ref": ref("alert", 2),
            "match_ref": ref("match", 1),
            "source_ref": ref("source", 1),
            "device_ref": ref("device", 1),
            "qualifying_count": 6,
            "recorded_at": AT,
            "threshold": 5,
            "window_seconds": 60,
            "anchor_ref": ref("event", 6),
            "witness_refs": tuple(ref("event", i) for i in range(1, 6)),
        },
    )
    return data


def sensor():
    data = empty()
    data["case"].update(kind="sensor", severity_max="low", total_alerts=1, time_basis="server_time")
    data["alerts"] = (
        {
            "ref": ref("alert", 2),
            "kind": "sensor",
            "rule_id": "SYS-001",
            "rule_version": 1,
            "spec_sha256": "b" * 64,
            "severity": "low",
            "evidence_confidence": "high",
            "identity_confidence": "unknown",
            "time_basis": "server_time",
            "episode_ref": ref("episode", 3),
            "created_at": AT,
            "updated_at": AT,
        },
    )
    data["episodes"] = (
        {
            "ref": ref("episode", 3),
            "sensor_ref": ref("sensor", 1),
            "capture_segment_ref": ref("segment", 1),
            "capture_mode": "fixture",
            "capture_mode_basis": "recorded_episode_declaration",
            "enrolled_at": AT,
            "basis_heartbeat_ref": None,
            "basis_sequence": "0",
            "basis_at": AT,
            "reason": "never_seen_overdue",
            "started_at": AT + timedelta(seconds=180, microseconds=1),
            "detected_at": AT + timedelta(seconds=181),
            "recovery_heartbeat_ref": None,
            "recovery_sequence": None,
            "recovery_at": None,
            "threshold_seconds": 180,
            "strictly_greater": True,
        },
    )
    return data


def local_map(data):
    entries = [
        {
            "ref": data["case"]["ref"],
            "resource": "incident",
            "record_id": UUID(int=1),
            "kind": data["case"]["kind"],
            "parent_alert_id": None,
        }
    ]
    for i, item in enumerate(data["alerts"], start=2):
        entries.append(
            {
                "ref": item["ref"],
                "resource": "alert",
                "record_id": UUID(int=i),
                "kind": item["kind"],
                "parent_alert_id": None,
            }
        )
    for name, resource, kind in [
        ("events", "event", "network"),
        ("matches", "evaluation", "network"),
        ("windows", "failure_snapshot", "network"),
        ("episodes", "sensor_episode", "sensor"),
    ]:
        for item in data[name]:
            entries.append(
                {
                    "ref": item["ref"],
                    "resource": resource,
                    "record_id": UUID(int=100 + len(entries)),
                    "kind": kind,
                    "parent_alert_id": UUID(int=2),
                }
            )
    return tuple(entries)


@pytest.mark.parametrize("build", [network, sensor])
def test_valid_network_windows_and_server_time_gaps_roundtrip(build):
    data = build()
    facts = BundleFacts.model_validate(data)
    bundle = make_bundle(facts, local_map(data), AT)
    assert EvidenceBundle.model_validate_json(bundle.model_dump_json()) == bundle
    minimized = facts.model_dump_json()
    assert "192.0.2." not in minimized and "record_id" not in minimized
    assert len(bundle.model_dump_json().encode()) < 262144
    if data["case"]["kind"] == "network":
        window = facts.windows[0]
        assert window.anchor_ref not in window.witness_refs
        assert {event.responder_port for event in facts.events} == {443}
    else:
        assert facts.alerts[0].identity_confidence == "unknown"
        assert facts.alerts[0].evidence_confidence == "high"


@pytest.mark.parametrize(
    ("group", "field", "value"),
    [
        ("events", "responder_port", True),
        ("events", "responder_port", 65536),
        ("events", "connection_state", "<script>"),
        ("events", "baseline_reason", "invented"),
        ("events", "baseline_ref", None),
        ("events", "origin_ref", "192.0.2.1"),
        ("events", "device_ref", ref("device", 99)),
        ("matches", "reason", "peer_not_approved"),
        ("matches", "event_ref", ref("event", 99)),
        ("windows", "source_ref", ref("source", 99)),
        ("windows", "match_ref", ref("match", 99)),
        ("windows", "qualifying_count", 4),
        ("windows", "threshold", 4),
        ("windows", "window_seconds", 61),
        ("alerts", "rule_version", True),
        ("alerts", "total_matches", "1"),
        ("alerts", "matches_truncated", True),
    ],
)
def test_invalid_or_changed_original_network_facts_fail_closed(group, field, value):
    data = network()
    data[group][0][field] = value
    with pytest.raises(ValidationError):
        BundleFacts.model_validate(data)


@pytest.mark.parametrize("seconds", [60, -0.000001])
def test_original_failure_witness_interval_excludes_lower_edge_and_future(seconds):
    data = network()
    data["events"][0]["observed_at"] = AT - timedelta(seconds=seconds)
    with pytest.raises(ValidationError):
        BundleFacts.model_validate(data)


@pytest.mark.parametrize("group", ["alerts", "events", "matches", "windows", "episodes"])
def test_duplicate_or_orphan_facts_are_rejected(group):
    data = sensor() if group == "episodes" else network()
    data[group] = (*data[group], data[group][0])
    with pytest.raises(ValidationError):
        BundleFacts.model_validate(data)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("basis_sequence", "9223372036854775808"),
        ("basis_sequence", "00"),
        ("basis_sequence", "1"),
        ("basis_heartbeat_ref", ref("heartbeat", 1)),
        ("started_at", AT + timedelta(seconds=180)),
        ("detected_at", AT),
        ("recovery_sequence", "1"),
        ("threshold_seconds", True),
        ("strictly_greater", 1),
    ],
)
def test_gap_cannot_invent_receipts_time_or_threshold(field, value):
    data = sensor()
    data["episodes"][0][field] = value
    with pytest.raises(ValidationError):
        BundleFacts.model_validate(data)


@pytest.mark.parametrize(
    "change", ["missing", "duplicate", "wrong_kind", "foreign_parent", "digest", "schema_bool"]
)
def test_local_navigation_and_digest_fail_closed(change):
    data = network()
    bundle = make_bundle(BundleFacts.model_validate(data), local_map(data), AT)
    value = bundle.model_dump()
    if change == "missing":
        value["local_references"] = value["local_references"][:-1]
    elif change == "duplicate":
        value["local_references"] = (*value["local_references"], value["local_references"][0])
    elif change == "wrong_kind":
        value["local_references"][-1]["kind"] = "sensor"
    elif change == "foreign_parent":
        value["local_references"][-1]["parent_alert_id"] = uuid4()
    elif change == "digest":
        value["facts_sha256"] = "0" * 64
    elif change == "schema_bool":
        value["schema_version"] = True
    with pytest.raises(ValidationError):
        EvidenceBundle.model_validate(value)


def test_equivalent_utc_instants_have_identical_canonical_bytes():
    from datetime import timezone

    first = empty()
    second = empty()
    for key in ["created_at", "updated_at"]:
        second["case"][key] = AT.astimezone(timezone(timedelta(hours=5, minutes=30)))
    assert canonical_facts(BundleFacts.model_validate(first)) == canonical_facts(
        BundleFacts.model_validate(second)
    )


def test_per_alert_sample_cannot_exceed_three_original_windows():
    data = network()
    data["windows"] = tuple({**data["windows"][0], "ref": ref("window", i)} for i in range(1, 5))
    with pytest.raises(ValidationError):
        BundleFacts.model_validate(data)


@pytest.mark.parametrize(
    ("rule", "count", "truncated"), [("NET-001", 4, False), ("NET-003", 7, True)]
)
def test_match_sample_includes_only_bounded_snapshot_anchors(rule, count, truncated):
    data = network()
    anchor = data["events"][-1]
    data["events"] = (anchor, *({**anchor, "ref": ref("event", 6 + i)} for i in range(1, count)))
    data["alerts"][0].update(rule_id=rule, total_matches=count, windows_truncated=truncated)
    reason = "peer_not_approved" if rule == "NET-001" else "failure_threshold"
    data["matches"] = tuple(
        {
            "ref": ref("match", 1 + i),
            "alert_ref": ref("alert", 2),
            "event_ref": ref("event", 6 + i),
            "reason": reason,
        }
        for i in range(count)
    )
    if rule == "NET-003":
        original = network()
        data["events"] = (*original["events"][:-1], *data["events"])
    else:
        data["windows"] = ()
    with pytest.raises(ValidationError):
        BundleFacts.model_validate(data)


def test_window_sample_must_disclose_missing_selected_match_snapshots():
    data = network()
    data["events"] = (*data["events"], {**data["events"][-1], "ref": ref("event", 7)})
    data["matches"] = (
        *data["matches"],
        {**data["matches"][0], "ref": ref("match", 2), "event_ref": ref("event", 7)},
    )
    data["alerts"][0]["total_matches"] = 2
    with pytest.raises(ValidationError):
        BundleFacts.model_validate(data)
    data["alerts"][0]["windows_truncated"] = True
    assert BundleFacts.model_validate(data).alerts[0].windows_truncated


@pytest.mark.parametrize(
    ("rule", "reason"),
    [
        ("NET-001", "peer_not_approved"),
        ("NET-002", "port_transport_not_approved"),
        ("NET-004", "connection_byte_limit_exceeded"),
    ],
)
def test_other_network_rules_keep_their_original_predicate_and_no_failure_window(rule, reason):
    data = network()
    data["events"] = (data["events"][-1],)
    data["windows"] = ()
    data["alerts"][0]["rule_id"] = rule
    data["matches"][0]["reason"] = reason
    facts = BundleFacts.model_validate(data)
    assert facts.alerts[0].rule_id == rule and facts.matches[0].reason == reason
    assert make_bundle(facts, local_map(data), AT).minimized_evidence.windows == ()


def maximum_network():
    data = empty()
    data["case"].update(
        kind="network", total_alerts=5, severity_max="medium", time_basis="source_event_time"
    )
    alerts, events, matches, windows = [], [], [], []
    original = network()
    for a in range(5):
        alert_id = ref("alert", a + 1)
        source = ref("source", a + 1)
        device = ref("device", a + 1)
        peer = ref("address", 100 + a)
        alerts.append(
            {
                **original["alerts"][0],
                "ref": alert_id,
                "device_ref": device,
                "responder_ref": peer,
                "total_matches": 6,
                "windows_truncated": True,
                "last_seen_at": AT + timedelta(seconds=185),
            }
        )
        for w in range(3):
            index = a * 21 + w * 6
            anchor_at = AT + timedelta(seconds=61 * w)
            for e in range(6):
                events.append(
                    {
                        **original["events"][e],
                        "ref": ref("event", index + e + 1),
                        "source_ref": source,
                        "device_ref": device,
                        "responder_ref": peer,
                        "observed_at": anchor_at - timedelta(seconds=5 - e),
                    }
                )
            match_id = ref("match", a * 6 + w + 1)
            matches.append(
                {
                    **original["matches"][0],
                    "ref": match_id,
                    "alert_ref": alert_id,
                    "event_ref": ref("event", index + 6),
                }
            )
            windows.append(
                {
                    **original["windows"][0],
                    "ref": ref("window", a * 3 + w + 1),
                    "alert_ref": alert_id,
                    "match_ref": match_id,
                    "source_ref": source,
                    "device_ref": device,
                    "anchor_ref": ref("event", index + 6),
                    "witness_refs": tuple(ref("event", index + i) for i in range(1, 6)),
                }
            )
        for e in range(3):
            event_id = ref("event", a * 21 + 19 + e)
            events.append(
                {
                    **original["events"][-1],
                    "ref": event_id,
                    "source_ref": source,
                    "device_ref": device,
                    "responder_ref": peer,
                    "observed_at": AT + timedelta(seconds=183 + e),
                }
            )
            matches.append(
                {
                    **original["matches"][0],
                    "ref": ref("match", a * 6 + 4 + e),
                    "alert_ref": alert_id,
                    "event_ref": event_id,
                }
            )
    data.update(
        alerts=tuple(alerts), events=tuple(events), matches=tuple(matches), windows=tuple(windows)
    )
    return data


def maximum_local_map(data):
    records = {a["ref"]: UUID(int=2 + i) for i, a in enumerate(data["alerts"])}
    parents = {}
    for match in data["matches"]:
        parents[match["ref"]] = match["alert_ref"]
        parents[match["event_ref"]] = match["alert_ref"]
    for window in data["windows"]:
        for key in [window["ref"], window["anchor_ref"], *window["witness_refs"]]:
            parents[key] = window["alert_ref"]
    local = []
    for entry in local_map(data):
        if entry["resource"] == "alert":
            entry["record_id"] = records[entry["ref"]]
        elif entry["ref"] in parents:
            entry["parent_alert_id"] = records[parents[entry["ref"]]]
        local.append(entry)
    return tuple(local)


def test_maximum_sample_fits_the_real_serialized_byte_bound_with_exact_navigation():
    data = maximum_network()
    facts = BundleFacts.model_validate(data)
    assert tuple(map(len, [facts.alerts, facts.events, facts.matches, facts.windows])) == (
        5,
        105,
        30,
        15,
    )
    bundle = make_bundle(facts, maximum_local_map(data), AT)
    assert len(bundle.local_references) == 156
    assert len(bundle.model_dump_json().encode("utf-8")) <= 262144
    assert EvidenceBundle.model_validate_json(bundle.model_dump_json()) == bundle


@pytest.mark.parametrize("group", ["alerts", "events", "matches", "windows"])
def test_global_sampling_bounds_are_validated_before_accepting_an_oversized_projection(group):
    data = maximum_network()
    data[group] = (*data[group], data[group][0])
    with pytest.raises(ValidationError) as error:
        BundleFacts.model_validate(data)
    assert any(
        item["loc"] == (group,) and item["type"] == "too_long" for item in error.value.errors()
    )


def test_original_failure_witness_port_must_match_the_detector_tuple():
    data = network()
    data["events"][0]["responder_port"] = 444
    with pytest.raises(ValidationError):
        BundleFacts.model_validate(data)


@pytest.mark.parametrize("index", [0, -1])
def test_positive_rule_evidence_requires_the_original_active_policy_snapshot(index):
    data = network()
    data["events"][index]["baseline_reason"] = "expired"
    with pytest.raises(ValidationError):
        BundleFacts.model_validate(data)


def test_exact_five_original_witnesses_must_include_the_anchor():
    data = network()
    assert data["windows"][0]["anchor_ref"] not in data["windows"][0]["witness_refs"]
    data["windows"][0]["qualifying_count"] = 5
    with pytest.raises(ValidationError):
        BundleFacts.model_validate(data)


def test_opaque_source_connection_label_is_not_a_minimized_connection_state():
    from mediguard_api.ai.schemas import EventFact

    data = {**network()["events"][0], "connection_state": "NAME123"}
    with pytest.raises(ValidationError):
        EventFact.model_validate(data)


@pytest.mark.parametrize("corruption", ["interval", "bucket"])
def test_matched_event_time_must_agree_with_its_alert(corruption):
    data = network()
    if corruption == "interval":
        data["alerts"][0].update(
            first_seen_at=AT + timedelta(seconds=1), last_seen_at=AT + timedelta(seconds=1)
        )
    else:
        data["alerts"][0]["bucket_at"] = AT + timedelta(minutes=5)
    with pytest.raises(ValidationError):
        BundleFacts.model_validate(data)
