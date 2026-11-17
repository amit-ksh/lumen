"""Prepare under authority, release the transaction, then reauthorize the result."""

from contextlib import contextmanager
from dataclasses import dataclass
from typing import Annotated, cast
from uuid import UUID

from fastapi import Query, Request
from pydantic import model_validator
from sqlalchemy.engine import Engine

from mediguard_api.ai import service
from mediguard_api.ai.assistant import Analysis
from mediguard_api.ai.schemas import EvidenceBundle, One, View
from mediguard_api.auth.dependencies import authenticated, require_analyst
from mediguard_api.auth.rate_limits import consume_budgets
from mediguard_api.errors import ApiError
from mediguard_api.investigations.workflow_schemas import IncidentTypeQuery

MAX_ASSISTANCE_BYTES = 524_288


class Assistance(View):
    schema_version: One = 1
    bundle: EvidenceBundle
    analysis: Analysis

    @model_validator(mode="after")
    def agreement(self) -> "Assistance":
        if self.analysis.facts_sha256 != self.bundle.facts_sha256:
            raise ValueError("Assistance evidence mismatch")
        references = {entry.ref for entry in self.bundle.local_references}
        for group in (
            self.analysis.observed_facts,
            self.analysis.explanations,
            self.analysis.hypotheses,
            self.analysis.missing_evidence,
            self.analysis.recommended_checks,
        ):
            if any(ref not in references for item in group for ref in item.references):
                raise ValueError("Assistance citation mismatch")
        if self.analysis.mode == "deterministic":
            if self.analysis.reason is None or self.analysis.model_version is not None:
                raise ValueError("Invalid deterministic assistance label")
        elif self.analysis.reason is not None or not self.analysis.model_version:
            raise ValueError("Invalid assisted label")
        if len(self.model_dump_json().encode("utf-8")) > MAX_ASSISTANCE_BYTES:
            raise ValueError("Assistance byte bound")
        return self


@dataclass(frozen=True)
class Prepared:
    incident_id: UUID
    tenant_id: UUID
    user_id: UUID
    bundle: EvidenceBundle


def prepare_assistance(
    request: Request,
    incident_id: UUID,
    query: Annotated[IncidentTypeQuery, Query()],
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
                (f"assistance-user:{scope.tenant_id}:{context.identity.user.id}", 5),
                (f"assistance-tenant:{scope.tenant_id}", 50),
            ],
            context.runtime.clock(),
        )
        return Prepared(
            incident_id,
            scope.tenant_id,
            context.identity.user.id,
            service.prepare(context, query.kind, incident_id),
        )


def finish_assistance(request: Request, before: Prepared, analysis: Analysis) -> Assistance:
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
        return Assistance(bundle=current, analysis=analysis)
