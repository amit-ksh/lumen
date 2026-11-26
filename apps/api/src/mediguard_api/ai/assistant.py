"""Render verified selections; assistance has no domain writes or action tools."""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal

from pydantic import Field

from mediguard_api.ai.claims import (
    Candidate,
    CheckKind,
    ClaimError,
    GapKind,
    HypothesisKind,
    available_gaps,
    checked_facts,
    fact_index,
    fallback_candidate,
    validate_candidate,
)
from mediguard_api.ai.provider import AssistProvider, ProviderError
from mediguard_api.ai.schemas import (
    BundleFacts,
    Digest,
    EpisodeFact,
    EventFact,
    FactRef,
    MatchFact,
    NetworkAlertFact,
    SignalAlertFact,
    View,
    WindowFact,
)

MAX_ANALYSIS_BYTES = 131_072
Reason = Literal[
    "disabled",
    "invalid_configuration",
    "timeout",
    "rate_limited",
    "unavailable",
    "invalid_output",
    "blocked",
    "too_large",
    "unsupported_claim",
    "stale_evidence",
]
_HYPOTHESES: dict[HypothesisKind, str] = {
    "peer_context": (
        "The peer mismatch may relate to undocumented usage or require authorization review."
    ),
    "port_context": (
        "The port/transport mismatch may relate to an undocumented operational dependency."
    ),
    "connection_path": (
        "The repeated failed connections may relate to a connection-path "
        "or peer-availability issue."
    ),
    "sensor_contact_path": (
        "The contact gap may relate to the telemetry path or collector availability."
    ),
}
_GAPS: dict[GapKind, str] = {
    "no_alerts": "There are no linked rule alerts in the selected case evidence.",
    "alerts_sampled": "The selected alerts are a bounded sample of the case membership.",
    "matches_sampled": "The selected matches are a bounded sample of the original alert evidence.",
    "windows_sampled": "The selected original windows are a bounded sample.",
    "contact_not_coverage": (
        "Sensor contact and recorded capture-mode declarations do not establish "
        "packet coverage or device condition."
    ),
    "identity_unknown": "The sensor alert does not establish a device identity.",
    "evidence_names_excluded": (
        "The observed query names are excluded from the minimized evidence; review the cited "
        "alert's original evidence locally. An unapproved name is an investigative signal, "
        "not proof of intent or compromise."
    ),
    "human_context_not_included": (
        "Human notes, names and narrative context are omitted from the minimized evidence."
    ),
    "cause_not_established": (
        "The selected metadata does not establish cause, intent, compromise or clinical condition."
    ),
}
_CHECKS: dict[CheckKind, str] = {
    "review_case_context": (
        "Review the original human investigation context and cited source evidence."
    ),
    "verify_peer_owner": (
        "Verify the recorded peer's ownership and approval context through existing records."
    ),
    "review_baseline_approval": (
        "Review the original baseline revision and its recorded approval context."
    ),
    "review_source_timing": (
        "Review source observation, server receive and snapshot times as distinct clocks."
    ),
    "review_capture_scope": (
        "Review the recorded capture context and its stated visibility limitations."
    ),
    "review_sensor_contact": "Review the original sensor contact and recovery receipts.",
}


class CitedText(View):
    text: str = Field(min_length=1, max_length=2048)
    references: tuple[FactRef, ...] = Field(min_length=1, max_length=10)


class Analysis(View):
    mode: Literal["ai_assisted", "deterministic"]
    reason: Reason | None
    model_version: str | None = Field(max_length=96)
    facts_sha256: Digest
    observed_facts: tuple[CitedText, ...] = Field(max_length=20)
    explanations: tuple[CitedText, ...] = Field(max_length=5)
    hypotheses: tuple[CitedText, ...] = Field(max_length=5)
    missing_evidence: tuple[CitedText, ...] = Field(max_length=20)
    recommended_checks: tuple[CitedText, ...] = Field(max_length=5)
    summary: str = Field(max_length=65_536)
    draft: str = Field(max_length=65_536)


def _explanation(ref: str, facts: BundleFacts) -> CitedText:
    index = fact_index(facts)
    item = index[ref]
    if isinstance(item, MatchFact):
        alert, event = index[item.alert_ref], index[item.event_ref]
        assert isinstance(alert, NetworkAlertFact) and isinstance(event, EventFact)
        compared = {
            "NET-001": "the recorded peer against the original baseline",
            "NET-002": f"destination port {event.responder_port} and transport {event.transport} "
            "against the original baseline",
            "NET-004": "the sum of recorded origin and response bytes against the original "
            "approved connection byte limit using a strictly-greater comparison",
        }[alert.rule_id]
        limitation = (
            " Counter values and the numeric limit are omitted from these minimized facts; "
            "review the cited original evidence for authorized arithmetic detail. Recorded "
            "connection volume does not establish capture coverage or total device traffic."
            if alert.rule_id == "NET-004"
            else ""
        )
        return CitedText(
            text=f"{alert.rule_id} version {alert.rule_version} compared {compared}. "
            f"The original evaluation recorded {item.reason}; captured baseline revision "
            f"{event.baseline_revision_ref}. This is an investigative signal, "
            "not established cause." + limitation,
            references=(alert.ref, item.ref, event.ref),
        )
    if isinstance(item, SignalAlertFact) and item.family == "identity":
        return CitedText(
            text=f"{item.rule_id} version {item.rule_version} recorded {item.total_matches} "
            "synthetic passive identity observation(s) showing an identity change or conflict "
            f"between {item.first_seen_at.isoformat()} and {item.last_seen_at.isoformat()} "
            "source-event time. Severity, evidence confidence and identity confidence are "
            "separate recorded fields. This is an investigative signal, not established cause.",
            references=(item.ref,),
        )
    if isinstance(item, SignalAlertFact):
        return CitedText(
            text=f"{item.rule_id} version {item.rule_version} recorded {item.total_matches} "
            "synthetic DNS observation(s) outside the device's approved domain snapshot between "
            f"{item.first_seen_at.isoformat()} and {item.last_seen_at.isoformat()} source-event "
            "time. Severity, evidence confidence and identity confidence are separate recorded "
            "fields. This is an investigative signal, not established cause.",
            references=(item.ref,),
        )
    if isinstance(item, WindowFact):
        anchor = index[item.anchor_ref]
        assert isinstance(anchor, EventFact)
        return CitedText(
            text=f"NET-003 version 1 recorded {item.qualifying_count} qualifying TCP S0/REJ "
            f"events against threshold {item.threshold} within {item.window_seconds} "
            f"source-event seconds. Anchor source time: {anchor.observed_at.isoformat()}; "
            f"original snapshot record time: {item.recorded_at.isoformat()}. "
            "Only the original five selected witnesses are included; the count is the "
            "recorded aggregate. Snapshot time does not establish first promotion time.",
            references=tuple(
                dict.fromkeys(
                    (item.ref, item.alert_ref, item.match_ref, item.anchor_ref, *item.witness_refs)
                )
            ),
        )
    if isinstance(item, EpisodeFact):
        alerts = sorted(
            alert.ref
            for alert in facts.alerts
            if alert.kind == "sensor" and alert.episode_ref == item.ref
        )
        recovery = (
            f"A subsequent contact was recorded at {item.recovery_at.isoformat()}. "
            if item.recovery_at is not None
            else "No recovery receipt is included. "
        )
        return CitedText(
            text=f"SYS-001 version 1 recorded a contact gap strictly greater than "
            f"{item.threshold_seconds} seconds after server-time basis "
            f"{item.basis_at.isoformat()}. Episode start: {item.started_at.isoformat()}; "
            f"detection time: {item.detected_at.isoformat()}. {recovery}"
            f"Capture mode {item.capture_mode} is a recorded declaration, not coverage "
            "proof. Contact or recovery does not establish device condition "
            "or resolve a human case.",
            references=(item.ref, *alerts),
        )
    raise ClaimError("unsupported_claim")


def _render(
    facts: BundleFacts, candidate: Candidate, *, reason: Reason | None, model: str | None
) -> Analysis:
    observations = []
    for item in candidate.observed_facts:
        value = "not recorded" if item.value is None else str(item.value)
        observations.append(
            CitedText(
                text=f"Recorded {item.field.replace('_', ' ')}: {value}.", references=(item.ref,)
            )
        )
    explanations = tuple(_explanation(ref, facts) for ref in candidate.explanations)
    hypotheses = tuple(
        CitedText(
            text="Hypothesis confidence: unknown. "
            + _HYPOTHESES[item.kind]
            + " Reason: the selected rule evidence does not establish this cause.",
            references=(item.alert_ref,),
        )
        for item in candidate.hypotheses
    )
    ordered_gaps = list(candidate.missing_evidence)
    for gap in available_gaps(facts):
        if gap not in ordered_gaps:
            ordered_gaps.append(gap)
    gaps = tuple(CitedText(text=_GAPS[item.kind], references=(item.ref,)) for item in ordered_gaps)
    checks = tuple(
        CitedText(text=_CHECKS[item.kind], references=(item.ref,))
        for item in candidate.recommended_checks
    )
    label = (
        "AI-generated investigative assistance - verify against source evidence."
        if reason is None
        else "Deterministic explanation - prepared from selected evidence."
    )
    header = [
        label,
        "Synthetic network metadata; human investigation only.",
        f"Recorded human status: {facts.case.human_status}; version {facts.case.version}. "
        f"Selected {len(facts.alerts)} of {facts.case.total_alerts} linked alerts; "
        f"case time basis: {facts.case.time_basis}. [{facts.case.ref}]",
    ]
    header.extend(
        f"{alert.rule_id} version {alert.rule_version}: recorded severity {alert.severity}; "
        f"evidence confidence {alert.evidence_confidence}; identity confidence "
        f"{alert.identity_confidence}. [{alert.ref}]"
        for alert in facts.alerts
    )
    for title, items in (
        ("Observed facts", observations),
        ("Original rule explanations", explanations),
        ("Unverified hypotheses", hypotheses),
        ("Missing evidence and limitations", gaps),
        ("Read-only investigative checks", checks),
    ):
        if items:
            header.append(title + ":")
            header.extend(item.text + " [" + ", ".join(item.references) + "]" for item in items)
    summary = "\n".join(header)
    result = Analysis(
        mode="ai_assisted" if reason is None else "deterministic",
        reason=reason,
        model_version=model,
        facts_sha256=candidate.facts_sha256,
        observed_facts=tuple(observations),
        explanations=explanations,
        hypotheses=hypotheses,
        missing_evidence=gaps,
        recommended_checks=checks,
        summary=summary,
        draft="Draft for human review and editing.\n" + summary,
    )
    if len(result.model_dump_json().encode("utf-8")) > MAX_ANALYSIS_BYTES:
        raise ClaimError("invalid_output")
    return result


def rejection_label(error: ProviderError | ClaimError) -> str:
    """Closed, text-free label for a rejected provider attempt (diagnostics only)."""
    if isinstance(error, ProviderError):
        return "provider_" + error.code
    return error.detail or error.code


@dataclass(frozen=True)
class Generated:
    """A validated Candidate (never raw output) or a closed reason it was not produced."""

    candidate: Candidate | None
    model_version: str | None
    reason: Reason | None
    rejected: bool = False


async def generate(
    evidence: BundleFacts,
    provider: AssistProvider,
    *,
    on_reject: Callable[[str], None] | None = None,
) -> Generated:
    """One provider attempt, validated mechanically; `rejected` marks an unusable answer."""
    facts = checked_facts(evidence)
    try:
        reply = await provider.generate(facts)
        candidate = validate_candidate(reply.content, facts)
        return Generated(candidate, reply.model_version, None)
    except ProviderError as error:
        if on_reject is not None:
            on_reject(rejection_label(error))
        return Generated(None, None, error.code, error.code in {"invalid_output", "blocked"})
    except ClaimError as error:
        if error.code == "invalid_evidence":
            raise
        if on_reject is not None:
            on_reject(rejection_label(error))
        return Generated(None, None, error.code, True)


def render_candidate(facts: BundleFacts, candidate: Candidate, model_version: str) -> Analysis:
    """The AI-assisted view of an already validated Candidate."""
    return _render(checked_facts(facts), candidate, reason=None, model=model_version)


async def assist(
    evidence: BundleFacts,
    *,
    provider: AssistProvider | None = None,
    on_reject: Callable[[str], None] | None = None,
) -> Analysis:
    facts = checked_facts(evidence)
    reason: Reason = "disabled"
    if provider is not None:
        outcome = await generate(facts, provider, on_reject=on_reject)
        if outcome.candidate is not None and outcome.model_version is not None:
            return _render(facts, outcome.candidate, reason=None, model=outcome.model_version)
        assert outcome.reason is not None
        reason = outcome.reason
    return _render(facts, fallback_candidate(facts), reason=reason, model=None)
