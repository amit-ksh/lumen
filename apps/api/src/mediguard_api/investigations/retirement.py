"""Keep retired cases out of human workflows while preserving detector references."""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import InstrumentedAttribute
from sqlalchemy.sql import ColumnElement

from mediguard_api.investigations.models import InvestigationRetirement


def active_case(
    tenant: InstrumentedAttribute[UUID],
    kind: str,
    identifier: InstrumentedAttribute[UUID],
) -> ColumnElement[bool]:
    return (
        ~select(InvestigationRetirement.incident_id)
        .where(
            InvestigationRetirement.tenant_id == tenant,
            InvestigationRetirement.kind == kind,
            InvestigationRetirement.incident_id == identifier,
        )
        .exists()
    )
