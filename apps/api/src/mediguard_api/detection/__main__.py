"""Bounded operator-only drain; unsupported rule work remains durable and visible."""

import argparse
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Never
from uuid import UUID

from sqlalchemy import func, select, text
from sqlalchemy.engine import Engine

from mediguard_api.db import MIGRATION_HEAD, database_engine, transaction
from mediguard_api.detection.models import RuleTask
from mediguard_api.detection.rules import SUPPORTED
from mediguard_api.detection.worker import run_one
from mediguard_api.ingestion.models import EvaluationJob
from mediguard_api.sensors.models import Sensor  # noqa: F401 — register referenced FK tables
from mediguard_api.settings import Settings
from mediguard_api.sources.models import SourceCompletion  # noqa: F401 — referenced FK tables
from mediguard_api.tenancy.models import Tenant
from mediguard_api.tenancy.repository import TenantScope


@dataclass(frozen=True)
class BatchResult:
    status: str
    actions: int
    tenants: int
    next_after: UUID | None
    unsupported_pending: int
    supported_outstanding: int
    failed: int


def run_batch(
    engine: Engine,
    clock: Callable[[], datetime],
    *,
    max_jobs: int = 1000,
    max_tenants: int = 100,
    after: UUID | None = None,
) -> BatchResult:
    if not 1 <= max_jobs <= 10_000 or not 1 <= max_tenants <= 1000:
        raise ValueError("worker_bounds")
    with transaction(engine) as session:
        if session.scalar(text("SELECT version_num FROM alembic_version")) != MIGRATION_HEAD:
            raise ValueError("migration_required")
        statement = select(Tenant.id).order_by(Tenant.id).limit(max_tenants + 1)
        if after is not None:
            statement = statement.where(Tenant.id > after)
        tenants = list(session.scalars(statement))
    truncated = len(tenants) > max_tenants
    tenants = tenants[:max_tenants]
    actions = 0
    while actions < max_jobs:
        progress = False
        for tenant_id in tenants:
            if actions >= max_jobs:
                break
            outcome = run_one(engine, TenantScope(tenant_id), clock)
            if outcome != "idle":
                actions += 1
                progress = True
        if not progress:
            break
    totals: Counter[str] = Counter()
    with transaction(engine) as session:
        for tenant_id in tenants:
            supported = (
                (RuleTask.kind == "event")
                & RuleTask.rule_id.in_(SUPPORTED)
                & (RuleTask.rule_version == 1)
            )
            for model in (EvaluationJob, RuleTask):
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
        len(tenants),
        tenants[-1] if truncated else None,
        totals["unsupported"],
        totals["outstanding"],
        totals["failed"],
    )


class SafeParser(argparse.ArgumentParser):
    def error(self, message: str) -> Never:
        # Do not echo arbitrary argument values, DSNs or supplied credentials.
        print("error: worker_usage")
        print(
            'help: "Use --max-jobs 1..10000, --max-tenants 1..1000, --after-tenant UUID or --help."'
        )
        raise SystemExit(2)


def main(argv: list[str] | None = None) -> int:
    parser = SafeParser(
        description="Drain implemented rule work; report unsupported pending tasks."
    )
    parser.add_argument("--max-jobs", type=int, default=1000)
    parser.add_argument("--max-tenants", type=int, default=100)
    parser.add_argument("--after-tenant", type=UUID)
    args = parser.parse_args(argv)
    if not 1 <= args.max_jobs <= 10_000 or not 1 <= args.max_tenants <= 1000:
        parser.error("worker_bounds")
    engine = None
    try:
        settings = Settings()
        if settings.database_url is None or settings.ai_enabled:
            raise ValueError("worker_configuration")
        engine = database_engine(settings.database_url.get_secret_value())
        result = run_batch(
            engine,
            lambda: datetime.now(UTC),
            max_jobs=args.max_jobs,
            max_tenants=args.max_tenants,
            after=args.after_tenant,
        )
        for name in (
            "status",
            "actions",
            "tenants",
            "unsupported_pending",
            "supported_outstanding",
            "failed",
        ):
            print(f"{name}: {getattr(result, name)}")
        print("supported_rules[2]: NET-001,NET-002")
        print("detection_coverage: partial")
        if result.next_after is not None:
            print("next_after_tenant:", result.next_after)
        return 1 if result.failed else 0
    except Exception:
        print("error: worker_failed")
        print('help: "Check database readiness, migration and queue diagnostics; retry safely."')
        return 1
    finally:
        if engine is not None:
            engine.dispose()


if __name__ == "__main__":
    raise SystemExit(main())
