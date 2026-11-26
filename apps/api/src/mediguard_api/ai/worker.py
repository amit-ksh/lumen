"""Asynchronous assistance worker (ADR-0063): claim, call the provider, finish.

Three steps per job so no database transaction is held across the provider call:
claim (commits), generate (no transaction, 30 s budget), finish (lease checked).
Nothing is constructed or contacted when no provider is configured. Only closed reason codes
are printed; evidence, candidates and model output never reach logs.
"""

import argparse
import asyncio
import random
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any, Never
from uuid import UUID, uuid4

from sqlalchemy import and_, exists, or_, select, update
from sqlalchemy.engine import Engine

from mediguard_api.ai.assistant import Reason, generate
from mediguard_api.ai.claims import ClaimError, checked_facts
from mediguard_api.ai.jobs import MAX_ATTEMPTS, facts_digest
from mediguard_api.ai.models import AiAssistanceJob
from mediguard_api.ai.provider import (
    JOB_BUDGET_SECONDS,
    LEASE_SECONDS,
    AssistProvider,
)
from mediguard_api.ai.schemas import BundleFacts
from mediguard_api.db import MIGRATION_HEAD, database_engine, transaction
from mediguard_api.tenancy.repository import TenantScope

RETRY_SECONDS = 30
RETRY_JITTER = 0.2
RETRYABLE: frozenset[str] = frozenset({"rate_limited", "unavailable"})
DEFAULT_CONCURRENCY = 2
MAX_CONCURRENCY = 4


@dataclass(frozen=True)
class Claim:
    id: UUID
    tenant_id: UUID
    token: UUID
    attempts: int
    facts: dict[str, Any]
    digest: str


def _terminal(state: str, reason: str | None, now: datetime, **extra: Any) -> dict[str, Any]:
    return {
        "state": state,
        "reason": reason,
        "request_facts": None,
        "lease_token": None,
        "lease_until": None,
        "updated_at": now,
        **extra,
    }


def claim_one(engine: Engine, tenant_id: UUID, now: datetime) -> Claim | None:
    """Claim one due job of this tenant; never more than one unexpired running job per tenant."""
    scope = TenantScope(tenant_id)
    job = AiAssistanceJob
    other = job.__table__.alias("other")
    with transaction(engine) as session:
        busy = exists().where(
            other.c.tenant_id == scope.tenant_id,
            other.c.id != job.id,
            other.c.state == "running",
            other.c.lease_until > now,
        )
        row = session.scalar(
            select(job)
            .where(
                job.tenant_id == scope.tenant_id,
                job.available_at <= now,
                or_(job.state == "pending", and_(job.state == "running", job.lease_until <= now)),
                ~busy,
            )
            .order_by(job.available_at, job.id)
            .limit(1)
            .with_for_update(skip_locked=True)
        )
        if row is None:
            return None
        if row.expires_at <= now:
            row.state, row.reason, row.request_facts = "failed", "expired", None
            row.lease_token = row.lease_until = None
            row.updated_at = now
            return None
        if row.attempts >= MAX_ATTEMPTS or row.request_facts is None:
            row.state, row.reason, row.request_facts = "failed", "lease_lost", None
            row.lease_token = row.lease_until = None
            row.updated_at = now
            return None
        token = uuid4()
        row.state = "running"
        row.attempts += 1
        row.lease_token = token
        row.lease_until = now + timedelta(seconds=LEASE_SECONDS)
        row.updated_at = now
        return Claim(
            row.id, row.tenant_id, token, row.attempts, row.request_facts, row.facts_sha256
        )


def _finish(
    engine: Engine,
    claim: Claim,
    now: datetime,
    *,
    candidate: dict[str, Any] | None,
    model_version: str | None,
    state: str,
    reason: Reason | str | None,
    retry: bool,
) -> bool:
    """Write the outcome if (and only if) this worker still owns an unexpired lease."""
    job = AiAssistanceJob
    owned = (
        job.tenant_id == claim.tenant_id,
        job.id == claim.id,
        job.lease_token == claim.token,
        job.state == "running",
    )
    with transaction(engine) as session:
        if retry and claim.attempts < MAX_ATTEMPTS:
            delay = RETRY_SECONDS * (1 + random.uniform(-RETRY_JITTER, RETRY_JITTER))  # noqa: S311
            values: dict[str, Any] = {
                "state": "pending",
                "reason": None,
                "lease_token": None,
                "lease_until": None,
                "available_at": now + timedelta(seconds=delay),
                "updated_at": now,
            }
        elif state == "succeeded":
            values = _terminal(
                "succeeded", None, now, candidate=candidate, model_version=model_version
            )
        else:
            values = _terminal(state, reason, now)
        result = session.execute(update(job).where(*owned, job.lease_until > now).values(**values))
        if result.rowcount == 1:  # type: ignore[attr-defined]
            return True
        # Our lease expired before we finished: record that, still only if the token is ours.
        session.execute(update(job).where(*owned).values(**_terminal("failed", "lease_lost", now)))
        return False


async def process(
    engine: Engine,
    provider: AssistProvider,
    claim: Claim,
    clock: Callable[[], datetime],
    *,
    report: Callable[[str], None] | None = None,
) -> str:
    """Run one claimed job to its recorded outcome; returns the closed outcome label."""
    candidate: dict[str, Any] | None = None
    model_version: str | None = None
    state, reason, retry = "failed", None, False
    try:
        facts = checked_facts(BundleFacts.model_validate(claim.facts, strict=False))
        if facts_digest(facts) != claim.digest:
            raise ClaimError("stale_evidence")
        async with asyncio.timeout(JOB_BUDGET_SECONDS):
            outcome = await generate(facts, provider)
        if outcome.candidate is not None and outcome.model_version is not None:
            state, model_version = "succeeded", outcome.model_version
            candidate = outcome.candidate.model_dump(mode="json")
        else:
            reason = outcome.reason
            state = "rejected" if outcome.rejected else "failed"
            retry = reason in RETRYABLE
    except TimeoutError:
        reason = "timeout"
    except (ClaimError, ValueError):
        reason, state = "stale_evidence", "rejected"
    except Exception:  # noqa: BLE001 - a job must always end in a closed state
        reason = "unavailable"
    now = clock()
    owned = await asyncio.to_thread(
        _finish,
        engine,
        claim,
        now,
        candidate=candidate,
        model_version=model_version,
        state=state,
        reason=reason,
        retry=retry,
    )
    label = state if owned else "lease_lost"
    if report is not None:
        report(label + (":" + reason if reason else ""))
    return label


def due_tenants(engine: Engine, now: datetime) -> list[UUID]:
    """Tenants that currently have work; each claim afterwards is itself tenant scoped."""
    job = AiAssistanceJob
    with transaction(engine) as session:
        return list(
            session.scalars(
                select(job.tenant_id)
                .where(
                    job.available_at <= now,
                    or_(
                        job.state == "pending", and_(job.state == "running", job.lease_until <= now)
                    ),
                )
                .distinct()
                .order_by(job.tenant_id)
                .limit(100)
            )
        )


async def run_pass(
    engine: Engine,
    provider: AssistProvider,
    clock: Callable[[], datetime],
    *,
    concurrency: int = DEFAULT_CONCURRENCY,
    max_jobs: int = 100,
    report: Callable[[str], None] | None = None,
) -> int:
    """Claim and process due jobs, at most ``concurrency`` at a time; returns jobs processed."""
    if not 1 <= concurrency <= MAX_CONCURRENCY:
        raise ValueError("worker_bounds")
    gate = asyncio.Semaphore(concurrency)
    handled = 0
    running: set[asyncio.Task[str]] = set()

    async def one(claim: Claim) -> str:
        try:
            return await process(engine, provider, claim, clock, report=report)
        finally:
            gate.release()

    while handled < max_jobs:
        claimed: Claim | None = None
        await gate.acquire()
        for tenant in await asyncio.to_thread(due_tenants, engine, clock()):
            claimed = await asyncio.to_thread(claim_one, engine, tenant, clock())
            if claimed is not None:
                break
        if claimed is None:
            gate.release()
            if not running:
                break
            await asyncio.wait(running, return_when=asyncio.FIRST_COMPLETED)
            running = {task for task in running if not task.done()}
            continue
        task = asyncio.create_task(one(claimed))
        running.add(task)
        task.add_done_callback(running.discard)
        handled += 1
    if running:
        await asyncio.gather(*running)
    return handled


class SafeParser(argparse.ArgumentParser):
    def error(self, message: str) -> Never:
        print("error: ai_worker_usage")
        print('help: "Use --concurrency 1..4, --follow, --poll-seconds 1..60 or --help."')
        raise SystemExit(2)


def main(argv: list[str] | None = None) -> int:
    parser = SafeParser(
        description="Process asynchronous AI assistance jobs (disabled by default)."
    )
    parser.add_argument("--concurrency", type=int, default=DEFAULT_CONCURRENCY)
    parser.add_argument("--follow", action="store_true")
    parser.add_argument("--poll-seconds", type=int, default=2)
    args = parser.parse_args(argv)
    if not 1 <= args.concurrency <= MAX_CONCURRENCY or not 1 <= args.poll_seconds <= 60:
        parser.error("worker_bounds")
    from sqlalchemy import text

    from mediguard_api.ai.enablement import build_provider
    from mediguard_api.ai.provider import ProviderError
    from mediguard_api.settings import Settings

    engine: Engine | None = None
    try:
        settings = Settings()
        try:
            provider = build_provider(settings, worker=True)
        except ProviderError:
            print("error: ai_worker_configuration")
            return 1
        if provider is None:
            print("status: ai_disabled")
            return 0
        if settings.database_url is None:
            print("error: ai_worker_configuration")
            return 1
        engine = database_engine(settings.database_url.get_secret_value())
        with transaction(engine) as session:
            if session.scalar(text("SELECT version_num FROM alembic_version")) != MIGRATION_HEAD:
                print("error: migration_required")
                return 1

        def clock() -> datetime:
            return datetime.now(UTC)

        def say(label: str) -> None:
            print("job:", label, flush=True)

        while True:
            handled = asyncio.run(
                run_pass(engine, provider, clock, concurrency=args.concurrency, report=say)
            )
            if not args.follow:
                print(f"processed: {handled}")
                return 0
            if not handled:
                time.sleep(args.poll_seconds)
    except KeyboardInterrupt:
        print("status: ai_worker_stopped", flush=True)
        return 0
    except Exception:  # noqa: BLE001 - never echo DSNs or provider detail
        print("error: ai_worker_failed")
        return 1
    finally:
        if engine is not None:
            engine.dispose()


if __name__ == "__main__":
    raise SystemExit(main())
