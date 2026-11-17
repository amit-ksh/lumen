"""One bounded evidence read under the existing authority and tenant-head locks."""

from uuid import UUID

from sqlalchemy import text

from mediguard_api.ai.aliases import scoped_aliases
from mediguard_api.ai.assembly import SelectedEvidence, assemble
from mediguard_api.ai.schemas import EvidenceBundle
from mediguard_api.auth.dependencies import AuthContext
from mediguard_api.investigations import service as investigations
from mediguard_api.investigations.registry import IncidentKind
from mediguard_api.investigations.schemas import TypedPageQuery
from mediguard_api.investigations.workflow_schemas import IncidentPageQuery


def prepare(context: AuthContext, kind: IncidentKind, identifier: UUID) -> EvidenceBundle:
    context.session.execute(text("SET LOCAL transaction_timeout = '5s'"))
    prepared_at = context.runtime.clock()
    proofs = context.runtime.proofs
    assert proofs is not None
    try:
        case = investigations.incident_detail(context, kind, identifier)
        page = investigations.members(context, identifier, IncidentPageQuery(kind=kind, limit=5))
        if len(page.items) != min(5, case.alert_count) or (page.next_cursor is not None) != (
            case.alert_count > 5
        ):
            raise investigations.unavailable()
        selected = tuple(
            SelectedEvidence(
                alert,
                investigations.evidence(
                    context, alert.id, TypedPageQuery(kind=alert.kind, limit=3)
                ),
                investigations.snapshots(
                    context, alert.id, TypedPageQuery(kind=alert.kind, limit=3)
                ),
            )
            for alert in page.items
        )
        return assemble(
            case,
            selected,
            scoped_aliases(proofs, context.identity.scope.tenant_id, kind, identifier),
            prepared_at,
        )
    except ValueError:
        raise investigations.unavailable() from None
