"""Bounded operator drain and continuous processing of durable tenant work."""

import argparse
import time
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from time import monotonic
from typing import Never
from uuid import UUID

from sqlalchemy import func, or_, select, text
from sqlalchemy.engine import Engine

from mediguard_api.ai.jobs import purge_expired as purge_expired_assistance
from mediguard_api.auth.rate_limits import prune_expired_buckets
from mediguard_api.db import MIGRATION_HEAD, database_engine, transaction
from mediguard_api.detection.gap_models import HeartbeatGapJob, SensorGapTimer
from mediguard_api.detection.models import RuleTask
from mediguard_api.detection.rules import SUPPORTED
from mediguard_api.detection.worker import run_one
from mediguard_api.ingestion.models import EvaluationJob
from mediguard_api.retention import positive_erasure_progress
from mediguard_api.retention.models import PositiveEvidenceErasure, RetentionRun
from mediguard_api.retention.purge import run_one as run_retention
from mediguard_api.sensors.models import Sensor  # noqa: F401 - register referenced FK tables
from mediguard_api.settings import Settings
from mediguard_api.sources.models import SourceCompletion  # noqa: F401 - referenced FK tables
from mediguard_api.tenancy.models import Tenant
from mediguard_api.tenancy.repository import TenantScope

RETENTION_QUEUE = 4
POSITIVE_ERASURE_QUEUE = RETENTION_QUEUE + 1
QUEUE_COUNT = POSITIVE_ERASURE_QUEUE + 1


@dataclass(frozen=True)
class BatchResult:
    status: str
    actions: int
    tenants: int
    next_after: UUID | None
    unsupported_pending: int
    supported_outstanding: int
    failed: int
    scheduled_timers: int
    expired_rate_buckets: int = 0


def run_batch(
    engine: Engine,
    clock: Callable[[], datetime],
    *,
    max_jobs: int = 1000,
    max_tenants: int = 100,
    after: UUID | None = None,
    queue_offset: int = 0,
) -> BatchResult:
    if (
        not 1 <= max_jobs <= 10_000
        or not 1 <= max_tenants <= 1000
        or not 0 <= queue_offset < QUEUE_COUNT
    ):
        raise ValueError("worker_bounds")
    with transaction(engine) as session:
        if session.scalar(text("SELECT version_num FROM alembic_version")) != MIGRATION_HEAD:
            raise ValueError("migration_required")
        statement = select(Tenant.id).order_by(Tenant.id).limit(max_tenants + 1)
        if after is not None:
            statement = statement.where(Tenant.id > after)
        tenants = list(session.scalars(statement))
        now = clock()
        expired_rate_buckets = prune_expired_buckets(session.connection(), now)
        for tenant in tenants:
            # Cached AI assistance is derived data that expires in 24 h (ADR-0063).
            purge_expired_assistance(session, TenantScope(tenant), now)
    truncated = len(tenants) > max_tenants
    tenants = tenants[:max_tenants]
    actions = 0
    visited: set[UUID] = set()
    offsets = {tenant: queue_offset for tenant in tenants}
    idle_until: dict[UUID, float] = {}
    erasure_blocks: dict[UUID, set[UUID]] = {}
    erasure_poll_after: dict[UUID, float] = {}
    unverified_erasures: set[UUID] = set()
    next_after = tenants[-1] if truncated else None

    def dispatch_erasure(scope: TenantScope) -> bool:
        tenant = scope.tenant_id
        if tenant in unverified_erasures or monotonic() < erasure_poll_after.get(tenant, 0):
            return False
        blocked = erasure_blocks.setdefault(tenant, set())
        dispatch = positive_erasure_progress.run_one(engine, scope, blocked)
        blocked.update(dispatch.blocked)
        if dispatch.unverified_tenant:
            unverified_erasures.add(tenant)
        if not dispatch.progressed:
            # Match the idle poll cadence even when a different queue is busy.
            erasure_poll_after[tenant] = monotonic() + 1
        return dispatch.progressed

    while actions < max_jobs:
        progress = False
        for index, tenant_id in enumerate(tenants):
            if actions >= max_jobs:
                # Resume at the first unvisited tenant even when the job budget
                # is smaller than the selected tenant page.
                next_after = tenants[index - 1]
                break
            retry_at = idle_until.get(tenant_id)
            if retry_at is not None:
                if monotonic() < retry_at:
                    continue
                del idle_until[tenant_id]
            visited.add(tenant_id)
            scope = TenantScope(tenant_id)
            offset = offsets[tenant_id]
            if offset == POSITIVE_ERASURE_QUEUE and dispatch_erasure(scope):
                outcome = "progressed"
            elif offset == RETENTION_QUEUE:
                outcome = run_retention(engine, scope, clock)
                if outcome == "idle":
                    outcome = run_one(engine, scope, clock)
            else:
                detection_offset = offset if offset < RETENTION_QUEUE else 0
                outcome = run_one(engine, scope, clock, queue_offset=detection_offset)
                if outcome == "idle":
                    outcome = run_retention(engine, scope, clock)
            if outcome == "idle" and offset != POSITIVE_ERASURE_QUEUE and dispatch_erasure(scope):
                outcome = "progressed"
            offsets[tenant_id] = (offset + 1) % QUEUE_COUNT
            if outcome == "idle":
                # Match the default poll interval within one busy batch.
                idle_until[tenant_id] = monotonic() + 1
            else:
                actions += 1
                progress = True
        if not progress:
            break
    totals: Counter[str] = Counter()
    now = clock()
    with transaction(engine) as session:
        for tenant_id in tenants:
            if tenant_id not in visited:
                continue
            scope = TenantScope(tenant_id)
            erasure = PositiveEvidenceErasure
            queued, blocked_count = session.execute(
                select(
                    func.count(),
                    func.count().filter(erasure.id.in_(erasure_blocks.get(tenant_id, ()))),
                )
                .select_from(erasure)
                .where(positive_erasure_progress.pending(scope))
            ).one()
            if tenant_id in unverified_erasures:
                blocked_count = queued
            totals["failed"] += blocked_count
            totals["outstanding"] += queued - blocked_count
            supported = RuleTask.rule_id.in_(SUPPORTED) & (RuleTask.rule_version == 1)
            for model in (EvaluationJob, RuleTask, HeartbeatGapJob, SensorGapTimer, RetentionRun):
                totals["failed"] += (
                    session.scalar(
                        select(func.count())
                        .select_from(model)
                        .where(model.tenant_id == tenant_id, model.state == "failed")
                    )
                    or 0
                )
                outstanding = (
                    select(func.count())
                    .select_from(model)
                    .where(model.tenant_id == tenant_id, model.state.in_(("pending", "leased")))
                )
                if model is RuleTask:
                    outstanding = outstanding.where(supported)
                if model is SensorGapTimer:
                    outstanding = outstanding.where(
                        or_(model.state == "leased", model.available_at <= now)
                    )
                    totals["scheduled"] += (
                        session.scalar(
                            select(func.count())
                            .select_from(model)
                            .where(
                                model.tenant_id == tenant_id,
                                model.state == "pending",
                                model.available_at > now,
                            )
                        )
                        or 0
                    )
                totals["outstanding"] += session.scalar(outstanding) or 0
            totals["unsupported"] += (
                session.scalar(
                    select(func.count())
                    .select_from(RuleTask)
                    .where(
                        RuleTask.tenant_id == tenant_id,
                        RuleTask.state.in_(("pending", "leased")),
                        ~supported,
                    )
                )
                or 0
            )
    status = (
        "attention_required"
        if totals["failed"]
        else "budget_reached"
        if actions == max_jobs
        else "work_outstanding"
        if totals["outstanding"]
        else "idle_supported"
    )
    return BatchResult(
        status,
        actions,
        len(visited),
        next_after,
        totals["unsupported"],
        totals["outstanding"],
        totals["failed"],
        totals["scheduled"],
        expired_rate_buckets,
    )


def report(result: BatchResult) -> None:
    for name in (
        "status",
        "actions",
        "tenants",
        "unsupported_pending",
        "supported_outstanding",
        "failed",
        "scheduled_timers",
        "expired_rate_buckets",
    ):
        print(f"{name}: {getattr(result, name)}", flush=True)
    rules = (*SUPPORTED, "SYS-001")
    print(f"supported_rules[{len(rules)}]: {','.join(rules)}", flush=True)
    print("detection_coverage: partial", flush=True)
    if result.next_after is not None:
        print("next_after_tenant:", result.next_after, flush=True)


def follow(
    engine: Engine,
    clock: Callable[[], datetime],
    *,
    max_jobs: int,
    max_tenants: int,
    after: UUID | None,
    poll_seconds: int,
    sleep: Callable[[float], None] = time.sleep,
) -> None:
    cursor, offset, failures = after, 0, 0
    previous: BatchResult | None = None
    sweep: Counter[str] = Counter()
    while True:
        try:
            result = run_batch(
                engine,
                clock,
                max_jobs=max_jobs,
                max_tenants=max_tenants,
                after=cursor,
                queue_offset=offset,
            )
        except Exception:
            failures += 1
            if failures == 1:
                print("error: worker_unavailable", flush=True)
                print(
                    'help: "Restore database readiness and migration; retry is automatic."',
                    flush=True,
                )
            sleep(min(30, 2 ** min(failures - 1, 5)))
            continue
        if failures:
            print("status: worker_reconnected", flush=True)
            failures, previous = 0, None
        for name in (
            "actions",
            "tenants",
            "unsupported_pending",
            "supported_outstanding",
            "failed",
            "scheduled_timers",
            "expired_rate_buckets",
        ):
            sweep[name] += getattr(result, name)
        cursor = result.next_after
        if cursor is None:
            summary = BatchResult(
                "attention_required"
                if sweep["failed"]
                else "work_outstanding"
                if sweep["supported_outstanding"]
                else "idle_supported",
                sweep["actions"],
                sweep["tenants"],
                None,
                sweep["unsupported_pending"],
                sweep["supported_outstanding"],
                sweep["failed"],
                sweep["scheduled_timers"],
                sweep["expired_rate_buckets"],
            )
            if summary.actions or summary.expired_rate_buckets or summary != previous:
                report(summary)
            previous = summary
            sweep.clear()
            # Rotate once per complete traversal, not per page. Otherwise the
            # page count and queue count can synchronize and starve a queue.
            offset = (offset + 1) % QUEUE_COUNT
            # Yield after progress so shutdown is observed without delaying ready work.
            sleep(0 if summary.actions else poll_seconds)


class SafeParser(argparse.ArgumentParser):
    def error(self, message: str) -> Never:
        # Do not echo arbitrary argument values, DSNs or supplied credentials.
        print("error: worker_usage")
        print(
            'help: "Use --max-jobs 1..10000, --max-tenants 1..1000, --after-tenant UUID, '
            '--follow, --poll-seconds 1..60 or --help."'
        )
        raise SystemExit(2)


def main(argv: list[str] | None = None) -> int:
    parser = SafeParser(
        description="Process detection, sensor visibility and approved retention work."
    )
    parser.add_argument("--max-jobs", type=int, default=1000)
    parser.add_argument("--max-tenants", type=int, default=100)
    parser.add_argument("--after-tenant", type=UUID)
    parser.add_argument(
        "--follow", action="store_true", help="Continuously visit bounded tenant pages"
    )
    parser.add_argument(
        "--poll-seconds", type=int, default=1, help="Full-traversal polling interval"
    )
    args = parser.parse_args(argv)
    if (
        not 1 <= args.max_jobs <= 10_000
        or not 1 <= args.max_tenants <= 1000
        or not 1 <= args.poll_seconds <= 60
    ):
        parser.error("worker_bounds")
    engine = None
    try:
        settings = Settings()
        if settings.database_url is None or settings.ai_enabled:
            raise ValueError("worker_configuration")
        engine = database_engine(settings.database_url.get_secret_value())

        def clock() -> datetime:
            return datetime.now(UTC)

        if args.follow:
            follow(
                engine,
                clock,
                max_jobs=args.max_jobs,
                max_tenants=args.max_tenants,
                after=args.after_tenant,
                poll_seconds=args.poll_seconds,
            )
            return 0
        result = run_batch(
            engine,
            clock,
            max_jobs=args.max_jobs,
            max_tenants=args.max_tenants,
            after=args.after_tenant,
        )
        report(result)
        return 1 if result.failed else 0
    except KeyboardInterrupt:
        print("status: worker_stopped", flush=True)
        return 0
    except Exception:
        print("error: worker_failed")
        print('help: "Check database readiness, migration and queue diagnostics; retry safely."')
        return 1
    finally:
        if engine is not None:
            engine.dispose()


if __name__ == "__main__":
    raise SystemExit(main())
