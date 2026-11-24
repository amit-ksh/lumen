import pytest
from mediguard_api.detection.rules import DNS_SPEC, SPECS, evaluate_dns, spec_digest

APPROVED = ("corp.example.test",)


def decide(query, *, approved=APPROVED, **overrides):
    facts = {
        "identity_status": "resolved",
        "identity_method": "static_ip",
        "identity_confidence": "high",
        "baseline_reason": "active",
    }
    return evaluate_dns(query=query, approved_domains=approved, **{**facts, **overrides})


@pytest.mark.parametrize(
    "query,outcome,reason",
    [
        ("corp.example.test", "not_matched", "within_approved_domains"),
        ("a.b.corp.example.test", "not_matched", "within_approved_domains"),
        ("evilcorp.example.test", "matched", "domain_not_approved"),  # sibling label
        ("corp.example.test.evil.test", "matched", "domain_not_approved"),
        ("xcorp.example.test", "matched", "domain_not_approved"),
        ("example.test", "matched", "domain_not_approved"),
        ("other.test", "matched", "domain_not_approved"),
    ],
)
def test_suffix_decisions_use_whole_labels(query, outcome, reason):
    decision = decide(query)
    assert (decision.outcome, decision.reason) == (outcome, reason)


@pytest.mark.parametrize(
    "overrides,reason",
    [
        ({"identity_status": "ambiguous"}, "identity_unresolved"),
        ({"identity_status": "unknown"}, "identity_unresolved"),
        ({"identity_confidence": "medium"}, "identity_not_high"),
        ({"identity_method": "unresolved"}, "identity_not_high"),
        ({"baseline_reason": "missing"}, "baseline_not_active"),
        ({"baseline_reason": "retired"}, "baseline_not_active"),
        ({"approved": ()}, "domain_baseline_not_configured"),
    ],
)
def test_rule_is_not_applicable_without_high_identity_and_an_active_domain_baseline(
    overrides, reason
):
    approved = overrides.pop("approved", APPROVED)
    decision = decide("unapproved.vendor-lab.test", approved=approved, **overrides)
    assert (decision.outcome, decision.reason) == ("not_applicable", reason)


def test_spec_is_explainable_versioned_and_outside_the_frozen_connection_catalog():
    assert DNS_SPEC["rule_id"] == "DNS-001" and DNS_SPEC["version"] == 1
    assert (DNS_SPEC["severity"], DNS_SPEC["evidence_confidence"]) == ("low", "high")
    assert DNS_SPEC["identity"] == "unambiguous_high_static"
    assert DNS_SPEC["grouping_seconds"] == 300
    assert all(spec["rule_id"] != "DNS-001" for spec in SPECS)
    # Pin the digest so a silent predicate change forces a new rule version.
    assert spec_digest(DNS_SPEC) == (
        "c3e8a7b42ffa4a64b517dbb7ea84ef94fa4428bb4f41ca9685283045b152206c"
    )
    assert spec_digest(DNS_SPEC) == spec_digest(dict(reversed(list(DNS_SPEC.items()))))
