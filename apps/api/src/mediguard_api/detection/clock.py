from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Literal

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from mediguard_api.detection.temporal_models import SourceWindowClock, WindowAdmission
from mediguard_api.ingestion.models import NetworkEvent


@dataclass(frozen=True)
class AdmissionDecision:
    status: Literal["eligible", "late_excluded", "skew_excluded"]
    maximum: datetime | None
    watermark: datetime | None


def classify_time(
    observed: datetime, received: datetime, maximum: datetime | None, *, fixture: bool
) -> AdmissionDecision:
    watermark = maximum - timedelta(seconds=30) if maximum is not None else None
    if not fixture and abs(observed - received) > timedelta(seconds=120):
        return AdmissionDecision("skew_excluded", maximum, watermark)
    if watermark is not None and observed < watermark:
        return AdmissionDecision("late_excluded", maximum, watermark)
    maximum = max(maximum, observed) if maximum is not None else observed
    return AdmissionDecision("eligible", maximum, maximum - timedelta(seconds=30))


def admit(
    session: Session, event: NetworkEvent, clock: SourceWindowClock | None
) -> SourceWindowClock:
    if clock is None:
        session.execute(
            insert(SourceWindowClock)
            .values(
                tenant_id=event.tenant_id,
                source_session_id=event.source_session_id,
                max_observed_at=None,
                watermark_at=None,
                completion_id=None,
                finalized_at=None,
            )
            .on_conflict_do_nothing()
        )
        clock = session.scalar(
            select(SourceWindowClock)
            .where(
                SourceWindowClock.tenant_id == event.tenant_id,
                SourceWindowClock.source_session_id == event.source_session_id,
            )
            .with_for_update()
        )
    if clock is None or clock.completion_id is not None:
        raise ValueError("source_window_closed")
    if (clock.tenant_id, clock.source_session_id) != (event.tenant_id, event.source_session_id):
        raise ValueError("source_window_scope")
    before = clock.watermark_at
    decision = classify_time(
        event.observed_at,
        event.received_at,
        clock.max_observed_at,
        fixture=event.clock_basis == "registered_fixture",
    )
    clock.max_observed_at, clock.watermark_at = decision.maximum, decision.watermark
    session.add(
        WindowAdmission(
            tenant_id=event.tenant_id,
            event_id=event.id,
            source_session_id=event.source_session_id,
            status=decision.status,
            basis="acceptance",
            watermark_before=before,
            admitted_at=event.received_at,
        )
    )
    return clock
