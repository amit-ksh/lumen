from datetime import timedelta
from uuid import UUID

import pytest
from mediguard_api.auth.models import AuthRateBucket
from mediguard_api.auth.rate_limits import consume_budgets
from mediguard_api.db import transaction
from mediguard_api.detection.__main__ import run_batch
from sqlalchemy import func, select

from tests.integration.auth_support import AuthEnvironment, signin

pytestmark = pytest.mark.postgres


def test_worker_reclaims_expired_login_buckets_without_another_request(
    auth_env: AuthEnvironment,
):
    env = auth_env
    signin(env)

    def bucket_count():
        with transaction(env.engine) as session:
            return session.scalar(select(func.count()).select_from(AuthRateBucket))

    assert bucket_count() == 3

    # The worker can run even when this traversal has no further tenant pages.
    after = UUID(int=2**128 - 1)
    env.clock.now += timedelta(minutes=15)
    assert run_batch(env.engine, env.clock, after=after).expired_rate_buckets == 0
    assert bucket_count() == 3

    env.clock.now += timedelta(microseconds=1)
    result = run_batch(env.engine, env.clock, after=after)
    assert result.expired_rate_buckets == 3 and result.actions == 0
    assert bucket_count() == 0
    assert env.client.get("/api/v1/auth/me").status_code == 200


def test_prune_is_bounded_and_preserves_locked_or_current_buckets(auth_env: AuthEnvironment):
    env = auth_env
    now = env.clock()
    keys = [f"{index:064x}" for index in range(1, 102)]
    active_key = f"{102:064x}"
    with transaction(env.engine) as session:
        session.add_all(
            AuthRateBucket(
                key_hash=key,
                attempts=1,
                window_start=now - timedelta(minutes=20),
                expires_at=now - timedelta(minutes=5),
            )
            for key in keys
        )
        session.add(
            AuthRateBucket(
                key_hash=active_key,
                attempts=2,
                window_start=now - timedelta(seconds=30),
                expires_at=now - timedelta(microseconds=1),
            )
        )
    after = UUID(int=2**128 - 1)
    with transaction(env.engine) as held:
        assert held.get(AuthRateBucket, keys[0], with_for_update=True) is not None
        assert run_batch(env.engine, env.clock, after=after).expired_rate_buckets == 100
        with transaction(env.engine) as session:
            remaining = set(session.scalars(select(AuthRateBucket.key_hash)))
            assert remaining == {keys[0], active_key}

    assert run_batch(env.engine, env.clock, after=after).expired_rate_buckets == 1
    assert run_batch(env.engine, env.clock, after=after).expired_rate_buckets == 0
    with transaction(env.engine) as session:
        active = session.get(AuthRateBucket, active_key)
        assert active is not None and active.attempts == 2


def test_older_budget_activity_cannot_shorten_the_committed_expiry(auth_env: AuthEnvironment):
    env = auth_env
    proofs = env.app.state.auth.proofs
    label = "synthetic-retention-check"
    now = env.clock()
    budgets = [(label, 5)]
    consume_budgets(env.engine, proofs, budgets, now)
    consume_budgets(env.engine, proofs, budgets, now - timedelta(seconds=30))
    with transaction(env.engine) as session:
        bucket = session.get(AuthRateBucket, proofs.budget_key(label))
        assert bucket is not None and bucket.attempts == 2
        assert bucket.window_start == now
        assert bucket.expires_at == now + timedelta(minutes=15)
