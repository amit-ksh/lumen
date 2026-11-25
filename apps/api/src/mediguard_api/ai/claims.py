"""Closed, cited assistance claims; model prose is never verified evidence."""

import hashlib
import json
import math
from typing import Annotated, Any, Literal, cast

from pydantic import Field, ValidationError

from mediguard_api.ai.schemas import (
    MAX_BUNDLE_BYTES,
    AlertRef,
    BundleFacts,
    CaseFact,
    Digest,
    EpisodeFact,
    EventFact,
    FactRef,
    MatchFact,
    NetworkAlertFact,
    One,
    SensorAlertFact,
    SignalAlertFact,
    View,
    WindowFact,
    canonical_facts,
)

MAX_CANDIDATE_BYTES = 32_768
ClaimCode = Literal["invalid_evidence", "invalid_output", "unsupported_claim", "stale_evidence"]
RejectDetail = Literal[
    "json_decode",
    "schema",
    "digest_mismatch",
    "observation_duplicate",
    "observation_unknown_ref",
    "observation_unknown_field",
    "observation_value_mismatch",
    "explanation_unsupported_ref",
    "explanation_duplicate_alert",
    "explanation_missing_alert",
    "hypothesis_duplicate",
    "hypothesis_rule_mismatch",
    "gap_duplicate",
    "gap_not_available",
    "check_duplicate",
    "check_not_available",
]
HypothesisKind = Literal["peer_context", "port_context", "connection_path", "sensor_contact_path"]
GapKind = Literal[
    "no_alerts",
    "alerts_sampled",
    "matches_sampled",
    "windows_sampled",
    "contact_not_coverage",
    "identity_unknown",
    "evidence_names_excluded",
    "human_context_not_included",
    "cause_not_established",
]
CheckKind = Literal[
    "review_case_context",
    "verify_peer_owner",
    "review_baseline_approval",
    "review_source_timing",
    "review_capture_scope",
    "review_sensor_contact",
]
Scalar = Annotated[str, Field(max_length=256)] | int | bool | None


class ClaimError(ValueError):
    def __init__(self, code: ClaimCode, detail: RejectDetail | None = None):
        self.code = code
        self.detail = detail  # closed enum only; never model text or evidence values
        super().__init__(code)


class Observation(View):
    ref: FactRef
    field: str = Field(min_length=1, max_length=64, pattern=r"^[a-z][a-z0-9_]*$")
    value: Scalar


class Hypothesis(View):
    kind: HypothesisKind
    alert_ref: AlertRef


class Gap(View):
    kind: GapKind
    ref: FactRef


class Check(View):
    kind: CheckKind
    ref: FactRef


class Candidate(View):
    schema_version: One
    facts_sha256: Digest
    observed_facts: tuple[Observation, ...] = Field(max_length=20)
    explanations: tuple[FactRef, ...] = Field(max_length=5)
    hypotheses: tuple[Hypothesis, ...] = Field(max_length=5)
    missing_evidence: tuple[Gap, ...] = Field(max_length=5)
    recommended_checks: tuple[Check, ...] = Field(max_length=5)


def decode_json(data: bytes, maximum: int) -> object:
    if type(data) is not bytes or not 0 < len(data) <= maximum:
        raise ClaimError("invalid_output")

    def unique(pairs: list[tuple[str, object]]) -> dict[str, object]:
        result: dict[str, object] = {}
        for key, value in pairs:
            if key in result:
                raise ClaimError("invalid_output")
            result[key] = value
        return result

    def finite(value: str) -> float:
        number = float(value)
        if not math.isfinite(number):
            raise ClaimError("invalid_output")
        return number

    def constant(value: str) -> None:
        raise ClaimError("invalid_output")

    try:
        return cast(
            object,
            json.loads(
                data.decode("utf-8"),
                object_pairs_hook=unique,
                parse_float=finite,
                parse_constant=constant,
            ),
        )
    except (ValueError, UnicodeError, RecursionError, OverflowError):
        raise ClaimError("invalid_output") from None


def checked_facts(facts: BundleFacts) -> BundleFacts:
    if type(facts) is not BundleFacts or set(facts.__dict__) != set(BundleFacts.model_fields):
        raise ClaimError("invalid_evidence")
    groups = (
        ((facts.case,), 1, (CaseFact,)),
        (facts.alerts, 5, (NetworkAlertFact, SensorAlertFact, SignalAlertFact)),
        (facts.events, 105, (EventFact,)),
        (facts.matches, 30, (MatchFact,)),
        (facts.windows, 15, (WindowFact,)),
        (facts.episodes, 5, (EpisodeFact,)),
    )
    for items, maximum, classes in groups:
        if type(items) is not tuple or len(items) > maximum:
            raise ClaimError("invalid_evidence")
        for item in items:
            if type(item) not in classes or set(item.__dict__) != set(type(item).model_fields):
                raise ClaimError("invalid_evidence")
    try:
        result = BundleFacts.model_validate(facts.model_dump(warnings=False), strict=True)
        if len(canonical_facts(result)) > MAX_BUNDLE_BYTES:
            raise ClaimError("invalid_evidence")
        return result
    except (ValueError, TypeError, OverflowError, RecursionError):
        raise ClaimError("invalid_evidence") from None


def fact_index(facts: BundleFacts) -> dict[str, View]:
    return {
        item.ref: item
        for group in (
            (facts.case,),
            facts.alerts,
            facts.events,
            facts.matches,
            facts.windows,
            facts.episodes,
        )
        for item in group
    }


def available_gaps(facts: BundleFacts) -> tuple[Gap, ...]:
    gaps = [
        Gap(kind="human_context_not_included", ref=facts.case.ref),
        Gap(kind="cause_not_established", ref=facts.case.ref),
    ]
    if facts.case.total_alerts == 0:
        gaps.append(Gap(kind="no_alerts", ref=facts.case.ref))
    if facts.case.alerts_truncated:
        gaps.append(Gap(kind="alerts_sampled", ref=facts.case.ref))
    for alert in facts.alerts:
        if isinstance(alert, NetworkAlertFact):
            if alert.matches_truncated:
                gaps.append(Gap(kind="matches_sampled", ref=alert.ref))
            if alert.windows_truncated:
                gaps.append(Gap(kind="windows_sampled", ref=alert.ref))
        elif isinstance(alert, SignalAlertFact):
            gaps.append(Gap(kind="evidence_names_excluded", ref=alert.ref))
        else:
            gaps.extend(
                (
                    Gap(kind="identity_unknown", ref=alert.ref),
                    Gap(kind="contact_not_coverage", ref=alert.episode_ref),
                )
            )
    return tuple(gaps)


def available_checks(facts: BundleFacts) -> tuple[Check, ...]:
    checks = [Check(kind="review_case_context", ref=facts.case.ref)]
    for alert in facts.alerts:
        if isinstance(alert, NetworkAlertFact):
            checks.extend(
                (
                    Check(kind="verify_peer_owner", ref=alert.ref),
                    Check(kind="review_baseline_approval", ref=alert.ref),
                )
            )
        elif isinstance(alert, SignalAlertFact):
            checks.append(Check(kind="review_baseline_approval", ref=alert.ref))
        else:
            checks.extend(
                (
                    Check(kind="review_sensor_contact", ref=alert.episode_ref),
                    Check(kind="review_capture_scope", ref=alert.episode_ref),
                )
            )
    checks.extend(Check(kind="review_source_timing", ref=item.ref) for item in facts.events)
    checks.extend(Check(kind="review_capture_scope", ref=item.ref) for item in facts.events)
    return tuple(checks)


def explained_alerts(ref: str, facts: BundleFacts, index: dict[str, View]) -> set[str]:
    item = index.get(ref)
    if isinstance(item, MatchFact):
        alert = index[item.alert_ref]
        if isinstance(alert, NetworkAlertFact) and alert.rule_id in {
            "NET-001",
            "NET-002",
            "NET-004",
        }:
            return {alert.ref}
    elif isinstance(item, SignalAlertFact):
        return {item.ref}
    elif isinstance(item, WindowFact):
        return {item.alert_ref}
    elif isinstance(item, EpisodeFact):
        return {
            alert.ref
            for alert in facts.alerts
            if isinstance(alert, SensorAlertFact) and alert.episode_ref == item.ref
        }
    raise ClaimError("unsupported_claim", "explanation_unsupported_ref")


def validate_candidate(data: bytes, evidence: BundleFacts) -> Candidate:
    facts = checked_facts(evidence)
    try:
        decode_json(data, MAX_CANDIDATE_BYTES)
    except ClaimError:
        raise ClaimError("invalid_output", "json_decode") from None
    try:
        candidate = Candidate.model_validate_json(data, strict=True)
    except ValidationError:
        raise ClaimError("invalid_output", "schema") from None
    if candidate.facts_sha256 != hashlib.sha256(canonical_facts(facts)).hexdigest():
        raise ClaimError("stale_evidence", "digest_mismatch")
    index = fact_index(facts)
    keys = [(item.ref, item.field) for item in candidate.observed_facts]
    if len(keys) != len(set(keys)):
        raise ClaimError("unsupported_claim", "observation_duplicate")
    for item in candidate.observed_facts:
        fact = index.get(item.ref)
        if fact is None:
            raise ClaimError("unsupported_claim", "observation_unknown_ref")
        values = fact.model_dump(mode="json")
        if item.field not in values:
            raise ClaimError("unsupported_claim", "observation_unknown_field")
        actual = values[item.field]
        if type(actual) is not type(item.value) or actual != item.value:
            raise ClaimError("unsupported_claim", "observation_value_mismatch")
    covered: set[str] = set()
    for ref in candidate.explanations:
        described = explained_alerts(ref, facts, index)
        if covered & described:
            raise ClaimError("unsupported_claim", "explanation_duplicate_alert")
        if not described:
            raise ClaimError("unsupported_claim", "explanation_unsupported_ref")
        covered.update(described)
    if covered != {alert.ref for alert in facts.alerts}:
        raise ClaimError("unsupported_claim", "explanation_missing_alert")
    rules: dict[HypothesisKind, str] = {
        "peer_context": "NET-001",
        "port_context": "NET-002",
        "connection_path": "NET-003",
        "sensor_contact_path": "SYS-001",
    }
    pairs = [(item.kind, item.alert_ref) for item in candidate.hypotheses]
    if len(pairs) != len(set(pairs)):
        raise ClaimError("unsupported_claim", "hypothesis_duplicate")
    for hypothesis in candidate.hypotheses:
        alert = index.get(hypothesis.alert_ref)
        if not isinstance(alert, (NetworkAlertFact, SensorAlertFact, SignalAlertFact)) or (
            alert.rule_id != rules[hypothesis.kind]
        ):
            raise ClaimError("unsupported_claim", "hypothesis_rule_mismatch")
    gap_codes: tuple[RejectDetail, RejectDetail] = ("gap_duplicate", "gap_not_available")
    check_codes: tuple[RejectDetail, RejectDetail] = ("check_duplicate", "check_not_available")
    for requested, permitted, names in (
        (candidate.missing_evidence, available_gaps(facts), gap_codes),
        (candidate.recommended_checks, available_checks(facts), check_codes),
    ):
        selections = [(item.kind, item.ref) for item in requested]
        if len(selections) != len(set(selections)):
            raise ClaimError("unsupported_claim", names[0])
        if not set(selections) <= {(item.kind, item.ref) for item in permitted}:
            raise ClaimError("unsupported_claim", names[1])
    return candidate


def candidate_response_schema(evidence: BundleFacts) -> dict[str, Any]:
    """Flat, small JSON schema for constrained decoding; short code enums only.

    Providers reject large or bounded schemas ("too many states"), so there are no refs,
    patterns, lengths, item bounds or numeric bounds here: refs and the digest stay plain
    strings (the policy says to copy them) and ``validate_candidate`` alone decides.
    """
    facts = checked_facts(evidence)
    index = fact_index(facts)
    text: dict[str, Any] = {"type": "string"}
    rules = {item.rule_id for item in facts.alerts}
    kinds = [
        kind
        for kind, rule in (
            ("peer_context", "NET-001"),
            ("port_context", "NET-002"),
            ("connection_path", "NET-003"),
            ("sensor_contact_path", "SYS-001"),
        )
        if rule in rules
    ] or ["peer_context"]
    fields = sorted({name for fact in index.values() for name in fact.model_dump(mode="json")})

    def obj(**props: dict[str, Any]) -> dict[str, Any]:
        return {
            "type": "object",
            "properties": props,
            "required": list(props),
            "additionalProperties": False,
        }

    def array(item: dict[str, Any]) -> dict[str, Any]:
        return {"type": "array", "items": item}

    return {
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "schema_version": {"type": "integer"},
            "facts_sha256": text,
            "observed_facts": array(
                obj(
                    ref=text,
                    field={"type": "string", "enum": fields},
                    value={
                        "anyOf": [
                            {"type": "string"},
                            {"type": "integer"},
                            {"type": "boolean"},
                            {"type": "null"},
                        ]
                    },
                )
            ),
            "explanations": array(text),
            "hypotheses": array(obj(kind={"type": "string", "enum": kinds}, alert_ref=text)),
            "missing_evidence": array(
                obj(
                    kind={
                        "type": "string",
                        "enum": sorted({g.kind for g in available_gaps(facts)}),
                    },
                    ref=text,
                )
            ),
            "recommended_checks": array(
                obj(
                    kind={
                        "type": "string",
                        "enum": sorted({c.kind for c in available_checks(facts)}),
                    },
                    ref=text,
                )
            ),
        },
        "required": [
            "schema_version",
            "facts_sha256",
            "observed_facts",
            "explanations",
            "hypotheses",
            "missing_evidence",
            "recommended_checks",
        ],
    }


def fallback_candidate(facts: BundleFacts) -> Candidate:
    refs = []
    for alert in facts.alerts:
        if isinstance(alert, SensorAlertFact):
            refs.append(alert.episode_ref)
        elif isinstance(alert, SignalAlertFact):
            refs.append(alert.ref)
        elif alert.rule_id == "NET-003":
            refs.append(next(item.ref for item in facts.windows if item.alert_ref == alert.ref))
        else:
            refs.append(next(item.ref for item in facts.matches if item.alert_ref == alert.ref))
    result = Candidate(
        schema_version=1,
        facts_sha256=hashlib.sha256(canonical_facts(facts)).hexdigest(),
        observed_facts=(
            Observation(ref=facts.case.ref, field="human_status", value=facts.case.human_status),
            Observation(ref=facts.case.ref, field="total_alerts", value=facts.case.total_alerts),
        ),
        explanations=tuple(dict.fromkeys(refs)),
        hypotheses=(),
        missing_evidence=available_gaps(facts)[:5],
        recommended_checks=available_checks(facts)[:5],
    )
    return validate_candidate(result.model_dump_json().encode(), facts)
