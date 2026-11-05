"""Committed global infrastructure budgets; no submitted routing label is stored."""

from datetime import datetime, timedelta
from typing import Protocol

from sqlalchemy import case, delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.engine import Engine

from mediguard_api.auth.models import AuthRateBucket
from mediguard_api.errors import ApiError


class RateKeys(Protocol):
    def budget_key(self, label: str) -> str: ...


def consume_budgets(
    engine: Engine, proofs: RateKeys, budgets: list[tuple[str, int]], now: datetime
) -> None:
    exceeded = False
    with engine.begin() as connection:
        expired = select(AuthRateBucket.key_hash).where(AuthRateBucket.expires_at < now)
        connection.execute(
            delete(AuthRateBucket).where(
                AuthRateBucket.key_hash.in_(
                    expired.order_by(AuthRateBucket.expires_at, AuthRateBucket.key_hash)
                    .limit(100)
                    .with_for_update(skip_locked=True)
                )
            )
        )
        # Consistent key order prevents lock inversions across multiple budget rows.
        for key, limit in sorted((proofs.budget_key(label), limit) for label, limit in budgets):
            reset = AuthRateBucket.window_start <= now - timedelta(seconds=60)
            statement = (
                insert(AuthRateBucket)
                .values(
                    key_hash=key,
                    window_start=now,
                    attempts=1,
                    expires_at=now + timedelta(minutes=15),
                )
                .on_conflict_do_update(
                    index_elements=[AuthRateBucket.key_hash],
                    set_={
                        "window_start": case((reset, now), else_=AuthRateBucket.window_start),
                        "attempts": case(
                            (reset, 1), else_=func.least(AuthRateBucket.attempts + 1, limit + 1)
                        ),
                        "expires_at": now + timedelta(minutes=15),
                    },
                )
                .returning(AuthRateBucket.attempts)
            )
            count = connection.scalar(statement)
            exceeded = exceeded or (count is not None and count > limit)
    if exceeded:
        raise ApiError(
            429, "rate_limited", "Too many requests; retry after the current window", retry_after=60
        )
