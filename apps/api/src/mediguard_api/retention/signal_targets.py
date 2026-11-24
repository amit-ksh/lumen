"""Exact preserved and erasable row sets for an approved signal-evidence expiry (ADR-0061).

Predicates depend only on the approval's persisted scope, never on how far erasure progressed,
so the hash-chained phase commitments stay verifiable after each removed prefix.
"""

from sqlalchemy import Table, literal, select
from sqlalchemy.sql.elements import ColumnElement

from mediguard_api.dns.models import DnsObservation
from mediguard_api.identity.models import IdentityObservation, IdentityRuleEvaluation
from mediguard_api.retention.positive_expiry import VerifiedPositiveExpiry
from mediguard_api.signals.models import (
    SignalAlert,
    SignalAlertEvidence,
    SignalIncident,
    SignalIncidentAlert,
)

Target = tuple[Table, ColumnElement[bool]]


def _table(model: type) -> Table:
    table = model.__table__  # type: ignore[attr-defined]
    assert isinstance(table, Table)
    return table


def preserved(scope: VerifiedPositiveExpiry) -> tuple[Target, ...]:
    """Rows that survive erasure: the closed group and its alerts keep their facts."""
    tenant = scope.receipt.tenant_id
    alerts = tuple(alert for alert, _ in scope.alerts)
    incident, member, alert = (
        _table(SignalIncident),
        _table(SignalIncidentAlert),
        _table(SignalAlert),
    )
    return (
        (incident, (incident.c.tenant_id == tenant) & incident.c.id.in_(scope.cases)),
        (member, (member.c.tenant_id == tenant) & member.c.incident_id.in_(scope.cases)),
        (alert, (alert.c.tenant_id == tenant) & alert.c.id.in_(alerts)),
    )


def erasable(scope: VerifiedPositiveExpiry) -> tuple[Target, ...]:
    """Ordered phases. Evidence goes first so the RESTRICT keys never block a later phase."""
    tenant = scope.receipt.tenant_id
    alerts = tuple(alert for alert, _ in scope.alerts)
    references = tuple(reference for _, reference, _ in scope.fences)
    evidence = _table(SignalAlertEvidence)
    phases: list[Target] = [
        (evidence, (evidence.c.tenant_id == tenant) & evidence.c.alert_id.in_(alerts))
    ]
    if scope.family == "dns":
        observation = _table(DnsObservation)
        phases.append(
            (observation, (observation.c.tenant_id == tenant) & observation.c.id.in_(references))
        )
        return tuple(phases)

    owners = tuple({owner for _, _, owner in scope.fences if owner is not None})
    evaluation, observation = _table(IdentityRuleEvaluation), _table(IdentityObservation)

    def referenced(other: Table) -> ColumnElement[bool]:
        return (
            select(literal(1))
            .select_from(evidence)
            .where(
                evidence.c.tenant_id == tenant,
                evidence.c.identity_evaluation_id == other.c.id,
            )
            .exists()
        )

    # The fenced evaluations, plus decisions of the same observation that no alert references.
    phases.append(
        (
            evaluation,
            (evaluation.c.tenant_id == tenant)
            & (
                evaluation.c.id.in_(references)
                | (
                    evaluation.c.observation_id.in_(owners)
                    & evaluation.c.id.not_in(references)
                    & ~referenced(evaluation)
                )
            ),
        )
    )
    # An observation goes only when every remaining decision is also being removed.
    sibling = _table(IdentityRuleEvaluation).alias("sibling")
    kept = (
        select(literal(1))
        .select_from(sibling)
        .where(
            sibling.c.tenant_id == tenant,
            sibling.c.observation_id == observation.c.id,
            sibling.c.id.not_in(references),
            select(literal(1))
            .select_from(evidence)
            .where(
                evidence.c.tenant_id == tenant, evidence.c.identity_evaluation_id == sibling.c.id
            )
            .exists(),
        )
        .exists()
    )
    phases.append(
        (
            observation,
            (observation.c.tenant_id == tenant) & observation.c.id.in_(owners) & ~kept,
        )
    )
    return tuple(phases)
