"""Register exact parent snapshots; never manufacture pre-registration actions."""

from datetime import datetime
from typing import Literal, Protocol
from uuid import UUID

from sqlalchemy.orm import Session

from mediguard_api.investigations.models import InvestigationHandle

IncidentKind = Literal["network", "sensor", "manual", "signal"]


class HumanRecord(Protocol):
    id: UUID
    tenant_id: UUID
    status: str
    version: int
    assigned_user_id: UUID | None
    resolved_at: datetime | None
    resolution_reason: str | None


def state(item: HumanRecord) -> dict[str, object]:
    return {
        "status": item.status,
        "version": item.version,
        "assigned_user_id": str(item.assigned_user_id) if item.assigned_user_id else None,
        "resolved_at": item.resolved_at.isoformat() if item.resolved_at else None,
        "resolution_reason": item.resolution_reason,
    }


def register(session: Session, kind: IncidentKind, item: HumanRecord, now: datetime) -> None:
    session.add(
        InvestigationHandle(
            tenant_id=item.tenant_id,
            kind=kind,
            id=item.id,
            network_id=item.id if kind == "network" else None,
            sensor_id=item.id if kind == "sensor" else None,
            manual_id=item.id if kind == "manual" else None,
            signal_id=item.id if kind == "signal" else None,
            initial_state=state(item),
            registered_at=now,
        )
    )
    session.flush()
