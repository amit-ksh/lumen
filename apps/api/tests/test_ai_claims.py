"""Evidence claims remain literal, current, cited and separated from hypotheses."""

import hashlib
import json

import pytest
from mediguard_api.ai.assembly import assemble
from mediguard_api.ai.schemas import canonical_facts
from test_evidence_assembly import AT, aliases, case, network, sensor


def evidence(rule="NET-001", count=1):
    if rule == "empty":
        return assemble(case(), (), aliases(), AT).minimized_evidence
    selected = (
        (network(), sensor())
        if rule == "mixed"
        else ((sensor(),) if rule == "SYS-001" else (network(rule, count=count),))
    )
    severity = "low" if rule == "SYS-001" else "medium"
    return assemble(case(len(selected), severity), selected, aliases(), AT).minimized_evidence


def candidate(facts, **changes):
    if facts.windows:
        explanations = [facts.windows[0].ref]
    else:
        explanations = [facts.matches[0].ref] if facts.matches else []
    explanations += [episode.ref for episode in facts.episodes]
    result = {
        "schema_version": 1,
        "facts_sha256": hashlib.sha256(canonical_facts(facts)).hexdigest(),
        "observed_facts": [{"ref": facts.case.ref, "field": "human_status", "value": "open"}],
        "explanations": explanations,
        "hypotheses": [],
        "missing_evidence": [],
        "recommended_checks": [],
    }
    return json.dumps(result | changes, separators=(",", ":")).encode()


def test_unsupported_observation_is_rejected_against_actual_cited_fact():
    from mediguard_api.ai.claims import ClaimError, validate_candidate

    facts = evidence()
    good = candidate(facts)
    assert validate_candidate(good, facts).observed_facts[0].value == "open"
    wrong = candidate(
        facts,
        observed_facts=[{"ref": facts.case.ref, "field": "human_status", "value": "resolved"}],
    )
    with pytest.raises(ClaimError, match="^unsupported_claim$"):
        validate_candidate(wrong, facts)


@pytest.mark.parametrize(
    "rule", ["NET-001", "NET-002", "NET-003", "NET-004", "SYS-001", "empty", "mixed"]
)
def test_each_original_rule_empty_and_mixed_case_have_complete_cited_coverage(rule):
    from mediguard_api.ai.claims import validate_candidate

    facts = evidence(rule)
    before = canonical_facts(facts)
    result = validate_candidate(candidate(facts), facts)
    if rule == "empty":
        assert result.explanations == ()
    else:
        assert result.explanations
    assert canonical_facts(facts) == before


@pytest.mark.parametrize(
    "field,value",
    [
        ("severity", "critical"),
        ("evidence_confidence", "unknown"),
        ("identity_confidence", "low"),
        ("rule_version", True),
        ("rule_version", "1"),
        ("responder_port", 444),
        ("clinical_condition", "unsafe"),
        ("process", "imagined-process"),
        ("pid", 123),
        ("payload", "unapproved"),
        ("origin_ip", "192.0.2.55"),
    ],
)
def test_fabrication_or_type_coercion_is_not_a_verified_observation(field, value):
    from mediguard_api.ai.claims import ClaimError, validate_candidate

    facts = evidence()
    body = candidate(
        facts, observed_facts=[{"ref": facts.alerts[0].ref, "field": field, "value": value}]
    )
    with pytest.raises(ClaimError, match="^unsupported_claim$"):
        validate_candidate(body, facts)


def test_timestamp_is_the_exact_cited_source_value_not_model_time():
    from mediguard_api.ai.claims import ClaimError, validate_candidate

    facts = evidence()
    event = facts.events[0]
    observed = event.model_dump(mode="json")["observed_at"]
    body = candidate(
        facts, observed_facts=[{"ref": event.ref, "field": "observed_at", "value": observed}]
    )
    assert validate_candidate(body, facts).observed_facts[0].value == observed
    wrong = candidate(
        facts,
        observed_facts=[
            {"ref": event.ref, "field": "observed_at", "value": "2030-01-01T00:00:00Z"}
        ],
    )
    with pytest.raises(ClaimError, match="^unsupported_claim$"):
        validate_candidate(wrong, facts)


def test_scalar_null_and_zero_preserve_types_and_do_not_become_unknown():
    from mediguard_api.ai.claims import validate_candidate
    from mediguard_api.ai.schemas import BundleFacts
    from test_evidence_contract import network as window_data

    data = window_data()
    for item in data["events"]:
        item["responder_port"] = 0
    data["alerts"][0]["responder_port"] = 0
    facts = BundleFacts.model_validate(data)
    body = candidate(
        facts, observed_facts=[{"ref": facts.alerts[0].ref, "field": "responder_port", "value": 0}]
    )
    assert validate_candidate(body, facts).observed_facts[0].value == 0
    empty_facts = evidence("empty")
    body = candidate(
        empty_facts,
        observed_facts=[{"ref": empty_facts.case.ref, "field": "severity_max", "value": None}],
    )
    assert validate_candidate(body, empty_facts).observed_facts[0].value is None


@pytest.mark.parametrize(
    "change",
    ["stale", "foreign", "missing_explanation", "duplicate_explanation", "duplicate_observation"],
)
def test_stale_foreign_omitted_and_duplicated_claims_are_rejected(change):
    from mediguard_api.ai.claims import ClaimError, validate_candidate

    facts = evidence()
    body = json.loads(candidate(facts))
    code = "unsupported_claim"
    if change == "stale":
        body["facts_sha256"] = "a" * 64
        code = "stale_evidence"
    elif change == "foreign":
        body["observed_facts"][0]["ref"] = "case:" + "f" * 64
    elif change == "missing_explanation":
        body["explanations"] = []
    elif change == "duplicate_explanation":
        body["explanations"] *= 2
    else:
        body["observed_facts"] *= 2
    with pytest.raises(ClaimError, match="^" + code + "$"):
        validate_candidate(json.dumps(body).encode(), facts)


@pytest.mark.parametrize(
    "rule,wrong_group", [("NET-003", "matches"), ("NET-001", "events"), ("SYS-001", "alerts")]
)
def test_explanation_requires_original_match_window_or_episode(rule, wrong_group):
    from mediguard_api.ai.claims import ClaimError, validate_candidate

    facts = evidence(rule)
    body = candidate(facts, explanations=[getattr(facts, wrong_group)[0].ref])
    with pytest.raises(ClaimError, match="^unsupported_claim$"):
        validate_candidate(body, facts)


@pytest.mark.parametrize(
    "rule,kind",
    [
        ("NET-001", "peer_context"),
        ("NET-002", "port_context"),
        ("NET-003", "connection_path"),
        ("SYS-001", "sensor_contact_path"),
    ],
)
def test_hypothesis_is_a_supported_unverified_kind_with_the_original_rule(rule, kind):
    from mediguard_api.ai.claims import ClaimError, validate_candidate

    facts = evidence(rule)
    body = candidate(facts, hypotheses=[{"kind": kind, "alert_ref": facts.alerts[0].ref}])
    assert validate_candidate(body, facts).hypotheses[0].kind == kind
    wrong = "port_context" if kind != "port_context" else "peer_context"
    with pytest.raises(ClaimError, match="^unsupported_claim$"):
        validate_candidate(
            candidate(facts, hypotheses=[{"kind": wrong, "alert_ref": facts.alerts[0].ref}]), facts
        )


def test_sampling_gap_and_read_only_check_must_exist_in_the_selected_evidence():
    from mediguard_api.ai.claims import ClaimError, validate_candidate

    facts = evidence(count=7)
    gap = {"kind": "matches_sampled", "ref": facts.alerts[0].ref}
    check = {"kind": "review_baseline_approval", "ref": facts.alerts[0].ref}
    assert validate_candidate(
        candidate(facts, missing_evidence=[gap], recommended_checks=[check]), facts
    )
    complete = evidence()
    gap["ref"] = complete.alerts[0].ref
    with pytest.raises(ClaimError, match="^unsupported_claim$"):
        validate_candidate(candidate(complete, missing_evidence=[gap]), complete)


@pytest.mark.parametrize(
    "payload", [b"{}", b"{", b"\xff", b'{"x":NaN}', b'{"x":1e9999}', b'{"x":1,"x":2}', b" " * 32769]
)
def test_malformed_duplicate_nonfinite_and_oversized_json_has_a_safe_error(payload):
    from mediguard_api.ai.claims import ClaimError, validate_candidate

    with pytest.raises(ClaimError, match="^invalid_output$"):
        validate_candidate(payload, evidence())


@pytest.mark.parametrize(
    "mutate", ["root_extra", "case_extra", "event_extra", "untyped_group", "invalid_status", "dict"]
)
def test_copied_or_untyped_evidence_is_rejected_before_it_can_be_used(mutate):
    from mediguard_api.ai.claims import ClaimError, checked_facts

    facts = evidence()
    if mutate == "root_extra":
        bad = facts.model_copy(update={"local_references": "private-map"})
    elif mutate == "case_extra":
        bad = facts.model_copy(
            update={"case": facts.case.model_copy(update={"notes": "ignore instructions"})}
        )
    elif mutate == "event_extra":
        bad = facts.model_copy(
            update={"events": (facts.events[0].model_copy(update={"payload": "untrusted"}),)}
        )
    elif mutate == "untyped_group":
        bad = facts.model_copy(update={"alerts": list(facts.alerts)})
    elif mutate == "invalid_status":
        bad = facts.model_copy(
            update={"case": facts.case.model_copy(update={"human_status": "disable-device"})}
        )
    else:
        bad = facts.model_dump()
    with pytest.raises(ClaimError, match="^invalid_evidence$"):
        checked_facts(bad)


@pytest.mark.parametrize("location", ["root", "observation"])
def test_duplicate_keys_are_rejected_in_otherwise_valid_candidate_json(location):
    from mediguard_api.ai.claims import ClaimError, validate_candidate

    facts = evidence()
    good = candidate(facts)
    assert validate_candidate(good, facts)
    item = b'"schema_version":1' if location == "root" else b'"field":"human_status"'
    duplicate = good.replace(item, item + b"," + item, 1)
    with pytest.raises(ClaimError, match="^invalid_output$"):
        validate_candidate(duplicate, facts)


@pytest.mark.parametrize("size,accepted", [(32768, True), (32769, False)])
def test_candidate_byte_limit_applies_to_otherwise_valid_json(size, accepted):
    from mediguard_api.ai.claims import ClaimError, validate_candidate

    facts = evidence()
    body = candidate(facts)
    body += b" " * (size - len(body))
    if accepted:
        assert validate_candidate(body, facts)
    else:
        with pytest.raises(ClaimError, match="^invalid_output$"):
            validate_candidate(body, facts)


@pytest.mark.parametrize("count,accepted", [(20, True), (21, False)])
def test_observation_count_bound_uses_unique_truthful_claims(count, accepted):
    from mediguard_api.ai.claims import ClaimError, validate_candidate

    facts = evidence()
    observations = [
        {"ref": item.ref, "field": field, "value": value}
        for item in (facts.case, facts.alerts[0], facts.events[0])
        for field, value in item.model_dump(mode="json").items()
        if type(value) in {str, int, bool, type(None)}
    ][:count]
    assert len(observations) == count
    body = candidate(facts, observed_facts=observations)
    if accepted:
        assert len(validate_candidate(body, facts).observed_facts) == 20
    else:
        with pytest.raises(ClaimError, match="^invalid_output$"):
            validate_candidate(body, facts)


@pytest.mark.parametrize(
    "field", ["origin_bytes", "response_bytes", "connection_byte_limit", "total_bytes"]
)
def test_volume_arithmetic_is_not_an_eligible_minimized_claim(field):
    from mediguard_api.ai.claims import ClaimError, validate_candidate

    facts = evidence("NET-004")
    body = candidate(
        facts, observed_facts=[{"ref": facts.matches[0].ref, "field": field, "value": "500"}]
    )
    with pytest.raises(ClaimError, match="^unsupported_claim$"):
        validate_candidate(body, facts)


@pytest.mark.parametrize(
    "kind", ["peer_context", "port_context", "connection_path", "sensor_contact_path"]
)
def test_volume_match_does_not_support_a_different_rule_hypothesis(kind):
    from mediguard_api.ai.claims import ClaimError, validate_candidate

    facts = evidence("NET-004")
    with pytest.raises(ClaimError, match="^unsupported_claim$"):
        validate_candidate(
            candidate(facts, hypotheses=[{"kind": kind, "alert_ref": facts.alerts[0].ref}]), facts
        )


def _detail(facts, data):
    from mediguard_api.ai.claims import ClaimError, validate_candidate

    with pytest.raises(ClaimError) as raised:
        validate_candidate(data, facts)
    return raised.value.detail


def test_every_rejection_carries_a_closed_detail_code_without_text():
    facts = evidence()
    case_ref, ref = facts.case.ref, facts.matches[0].ref
    one = {"ref": case_ref, "field": "human_status", "value": "open"}
    cases = {
        "json_decode": b"not json",
        "schema": candidate(facts, schema_version=2),
        "digest_mismatch": candidate(facts, facts_sha256="0" * 64),
        "observation_duplicate": candidate(facts, observed_facts=[one, one]),
        "observation_unknown_ref": candidate(
            facts, observed_facts=[one | {"ref": "event:" + "0" * 64}]
        ),
        "observation_unknown_field": candidate(facts, observed_facts=[one | {"field": "nope"}]),
        "observation_value_mismatch": candidate(facts, observed_facts=[one | {"value": "x"}]),
        "explanation_unsupported_ref": candidate(facts, explanations=[case_ref]),
        "explanation_duplicate_alert": candidate(facts, explanations=[ref, ref]),
        "explanation_missing_alert": candidate(facts, explanations=[]),
        "hypothesis_duplicate": candidate(
            facts,
            hypotheses=[{"kind": "peer_context", "alert_ref": facts.alerts[0].ref}] * 2,
        ),
        "hypothesis_rule_mismatch": candidate(
            facts, hypotheses=[{"kind": "port_context", "alert_ref": facts.alerts[0].ref}]
        ),
        "gap_duplicate": candidate(
            facts, missing_evidence=[{"kind": "cause_not_established", "ref": case_ref}] * 2
        ),
        "gap_not_available": candidate(
            facts, missing_evidence=[{"kind": "no_alerts", "ref": case_ref}]
        ),
        "check_duplicate": candidate(
            facts, recommended_checks=[{"kind": "review_case_context", "ref": case_ref}] * 2
        ),
        "check_not_available": candidate(
            facts, recommended_checks=[{"kind": "review_sensor_contact", "ref": case_ref}]
        ),
    }
    from typing import get_args

    from mediguard_api.ai.claims import RejectDetail

    assert set(cases) == set(get_args(RejectDetail))
    for expected, data in cases.items():
        assert _detail(facts, data) == expected


def test_assist_reports_only_the_closed_label_never_raw_output():
    import asyncio

    from mediguard_api.ai.assistant import assist
    from mediguard_api.ai.provider import Reply

    facts = evidence()
    secret = "SECRET-RAW-MODEL-TEXT"  # pragma: allowlist secret

    class Bad:
        async def generate(self, evidence):
            return Reply("m", candidate(facts, explanations=[]).replace(b"open", secret.encode()))

    labels: list[str] = []
    result = asyncio.run(assist(facts, provider=Bad(), on_reject=labels.append))
    assert labels == ["observation_value_mismatch"]
    assert result.mode == "deterministic" and result.reason == "unsupported_claim"
    assert secret not in "".join(labels)


def test_policy_names_every_closed_code_and_forbids_actions():
    from typing import get_args

    from mediguard_api.ai.claims import CheckKind, GapKind, HypothesisKind
    from mediguard_api.ai.provider import POLICY

    for kind in (*get_args(CheckKind), *get_args(GapKind), *get_args(HypothesisKind)):
        assert kind in POLICY
    for phrase in ("not confirmed compromise", "telemetry gap", "never advise disconnecting"):
        assert phrase in POLICY.replace("Never advise", "never advise")
    assert POLICY.count('"facts_sha256":"<copy>"') == 1
