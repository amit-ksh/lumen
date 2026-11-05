from datetime import datetime
from uuid import UUID

from sqlalchemy import CheckConstraint, DateTime, Integer, String, text
from sqlalchemy.orm import Mapped, mapped_column


class LeaseFields:
    attempts: Mapped[int] = mapped_column(Integer, default=0, server_default=text("0"))
    available_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    lease_token: Mapped[UUID | None]
    lease_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    error_code: Mapped[str | None] = mapped_column(String(32))


def lease_checks(final: str) -> tuple[CheckConstraint, ...]:
    return (
        CheckConstraint(f"state IN ('pending','leased','{final}','failed')", name="queue_state"),
        CheckConstraint("attempts BETWEEN 0 AND 10", name="attempt_bound"),
        CheckConstraint(
            "(state = 'leased' AND lease_token IS NOT NULL AND lease_until IS NOT NULL "
            "AND attempts > 0) "
            "OR (state <> 'leased' AND lease_token IS NULL AND lease_until IS NULL)",
            name="lease_shape",
        ),
        CheckConstraint(f"(state = '{final}') = (finished_at IS NOT NULL)", name="finish_shape"),
        CheckConstraint(
            "error_code IS NULL OR error_code IN ('evaluation_failed','lease_attempts_exhausted')",
            name="safe_error",
        ),
        CheckConstraint("state <> 'failed' OR error_code IS NOT NULL", name="failed_reason"),
    )
