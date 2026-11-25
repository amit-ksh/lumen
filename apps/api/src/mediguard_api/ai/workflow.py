"""Prepare under authority, release the transaction, then reauthorize the result."""

import json
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime
from typing import Annotated, Any, Literal, cast
from uuid import UUID

from fastapi import Query, Request
from pydantic import Field, model_validator
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from mediguard_api.ai import service
from mediguard_api.ai.assistant import Analysis, render_candidate
from mediguard_api.ai.claims import ClaimError, validate_candidate
from mediguard_api.ai.jobs import Identity, enqueue, lookup
from mediguard_api.ai.schemas import BundleFacts, EvidenceBundle, View
from mediguard_api.auth.dependencies import authenticated, require_analyst
from mediguard_api.auth.rate_limits import consume_budgets
from mediguard_api.errors import ApiError
from mediguard_api.investigations.workflow_schemas import IncidentTypeQuery
from mediguard_api.tenancy.repository import TenantScope

MAX_ASSISTANCE_BYTES = 524_288


GenerationState = Literal[
    "disabled", "not_requested", "pending", "running", "succeeded", "rejected", "failed"
]
GenerationReason = Literal[
    "invalid_configuration",
    "timeout",
    "rate_limited",
    "unavailable",
    "invalid_output",
    "blocked",
    "too_large",
    "unsupported_claim",
    "stale_evidence",
    "superseded",
    "expired",
    "lease_lost",
]
Two = Annotated[int, Field(ge=2, le=2)]


class Generation(View):
    """Asynchronous AI summary state (ADR-0063). The AI text is offered, never swapped in."""

    state: GenerationState
    reason: GenerationReason | None
    ai_analysis: Analysis | None

    @model_validator(mode="after")
    def shape(self) -> "Generation":
        if (self.ai_analysis is not None) != (self.state == "succeeded"):
            raise ValueError("Generation analysis shape")
        if self.ai_analysis is not None and (
            self.ai_analysis.mode != "ai_assisted"
            or self.ai_analysis.reason is not None
            or not self.ai_analysis.model_version
        ):
            raise ValueError("Invalid assisted label")
        if self.state in {"rejected", "failed"} and self.reason is None:
            raise ValueError("Generation reason required")
        if self.state not in {"rejected", "failed"} and self.reason is not None:
            raise ValueError("Generation reason unexpected")
        return self


class Assistance(View):
    schema_version: Two = 2
    bundle: EvidenceBundle
    analysis: Analysis
    generation: Generation

    @model_validator(mode="after")
    def agreement(self) -> "Assistance":
        references = {entry.ref for entry in self.bundle.local_references}
        analyses = [self.analysis]
        if self.generation.ai_analysis is not None:
            analyses.append(self.generation.ai_analysis)
        for analysis in analyses:
            if analysis.facts_sha256 != self.bundle.facts_sha256:
                raise ValueError("Assistance evidence mismatch")
            for group in (
                analysis.observed_facts,
                analysis.explanations,
                analysis.hypotheses,
                analysis.missing_evidence,
                analysis.recommended_checks,
            ):
                if any(ref not in references for item in group for ref in item.references):
                    raise ValueError("Assistance citation mismatch")
        # The primary analysis is always the deterministic one; AI text is only in generation.
        if (
            self.analysis.mode != "deterministic"
            or self.analysis.reason is None
            or self.analysis.model_version is not None
        ):
            raise ValueError("Invalid deterministic assistance label")
        if len(self.model_dump_json().encode("utf-8")) > MAX_ASSISTANCE_BYTES:
            raise ValueError("Assistance byte bound")
        return self


@dataclass(frozen=True)
class Prepared:
    incident_id: UUID
    tenant_id: UUID
    user_id: UUID
    bundle: EvidenceBundle


def _prepare(
    request: Request,
    incident_id: UUID,
    query: IncidentTypeQuery,
    budgets: tuple[tuple[str, int], tuple[str, int]],
) -> Prepared:
    with contextmanager(authenticated)(request) as context:
        require_analyst(context)
        scope = context.identity.scope
        proofs = context.runtime.proofs
        assert proofs is not None
        consume_budgets(
            cast(Engine, request.app.state.engine),
            proofs,
            [
                (f"{budgets[0][0]}:{scope.tenant_id}:{context.identity.user.id}", budgets[0][1]),
                (f"{budgets[1][0]}:{scope.tenant_id}", budgets[1][1]),
            ],
            context.runtime.clock(),
        )
        return Prepared(
            incident_id,
            scope.tenant_id,
            context.identity.user.id,
            service.prepare(context, query.kind, incident_id),
        )


def prepare_assistance(
    request: Request,
    incident_id: UUID,
    query: Annotated[IncidentTypeQuery, Query()],
) -> Prepared:
    return _prepare(
        request, incident_id, query, (("assistance-user", 5), ("assistance-tenant", 50))
    )


def prepare_poll(
    request: Request,
    incident_id: UUID,
    query: Annotated[IncidentTypeQuery, Query()],
) -> Prepared:
    return _prepare(
        request,
        incident_id,
        query,
        (("assistance-poll-user", 60), ("assistance-poll-tenant", 600)),
    )


def provider_identity(request: Request) -> Identity | None:
    """None while AI is disabled; the request path never touches the provider itself."""
    state = getattr(getattr(request, "app", None), "state", None)
    if getattr(state, "assist_provider", None) is None:
        return None
    configured = getattr(state, "assist_identity", None)
    return configured if isinstance(configured, Identity) else Identity("injected", "unspecified")


def _generation(
    session: Session,
    scope: TenantScope,
    incident_id: UUID,
    facts: BundleFacts,
    identity: Identity | None,
    now: datetime,
    *,
    create: bool,
) -> Generation:
    if identity is None:
        return Generation(state="disabled", reason=None, ai_analysis=None)
    job = (
        enqueue(session, scope, facts.case.kind, incident_id, facts, identity, now)
        if create
        else lookup(session, scope, facts, identity, now)
    )
    if job is None:
        return Generation(state="not_requested", reason=None, ai_analysis=None)
    if job.state == "pending":
        return Generation(state="pending", reason=None, ai_analysis=None)
    if job.state == "running":
        return Generation(state="running", reason=None, ai_analysis=None)
    if job.state == "succeeded":
        # The cache is derived data: validate it again against the facts as they are now.
        try:
            if job.candidate is None or not job.model_version:
                raise ClaimError("invalid_output")
            candidate = validate_candidate(
                json.dumps(job.candidate, separators=(",", ":")).encode("utf-8"), facts
            )
            analysis = render_candidate(facts, candidate, job.model_version)
        except (ClaimError, ValueError):
            return Generation(state="rejected", reason="stale_evidence", ai_analysis=None)
        return Generation(state="succeeded", reason=None, ai_analysis=analysis)
    reason: Any = job.reason or "unavailable"
    return Generation(
        state="rejected" if job.state == "rejected" else "failed", reason=reason, ai_analysis=None
    )


def finish_assistance(
    request: Request, before: Prepared, analysis: Analysis, *, enqueue_job: bool = True
) -> Assistance:
    with contextmanager(authenticated)(request) as context:
        require_analyst(context)
        if (context.identity.scope.tenant_id, context.identity.user.id) != (
            before.tenant_id,
            before.user_id,
        ):
            raise ApiError(403, "forbidden", "Investigation authority changed")
        current = service.prepare(
            context, before.bundle.minimized_evidence.case.kind, before.incident_id
        )
        if (
            current.facts_sha256 != before.bundle.facts_sha256
            or current.local_references != before.bundle.local_references
        ):
            raise ApiError(409, "evidence_changed", "Evidence changed; prepare a fresh draft")
        generation = _generation(
            context.session,
            context.identity.scope,
            before.incident_id,
            current.minimized_evidence,
            provider_identity(request),
            context.runtime.clock(),
            create=enqueue_job,
        )
        return Assistance(bundle=current, analysis=analysis, generation=generation)
