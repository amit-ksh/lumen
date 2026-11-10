"""A user's protected mutation must not wait indefinitely before reaching its route."""

from concurrent.futures import ThreadPoolExecutor, TimeoutError
from time import monotonic

import pytest
from mediguard_api.audit.models import AuditHead
from mediguard_api.audit.service import verify_chain
from mediguard_api.auth.models import BrowserSession, User
from mediguard_api.db import transaction
from mediguard_api.workspace.models import WorkspaceSettings
from sqlalchemy import select

from tests.integration.auth_support import AuthEnvironment, mutation_headers, signin

pytestmark = pytest.mark.postgres


@pytest.mark.parametrize("resource", ["head", "session", "user"])
@pytest.mark.parametrize("operation", ["settings", "rotate"])
def test_mutation_authorization_lock_timeout_precedes_route_and_preserves_state(
    auth_env: AuthEnvironment, resource: str, operation: str
) -> None:
    env = auth_env
    info = signin(env)
    with transaction(env.engine) as session:
        before = session.get(AuditHead, env.scope.tenant_id).last_sequence

    def submit():
        if operation == "settings":
            return env.client.patch(
                "/api/v1/settings",
                headers=mutation_headers(info),
                json={"version": 0, "display_label": "Fictional bounded approval"},
            )
        return env.client.post("/api/v1/auth/rotate-session", headers=mutation_headers(info))

    # Executor is outside the held transaction: release the owned lock before
    # joining a delayed response, including when the uncorrected API waits.
    with ThreadPoolExecutor(max_workers=1) as pool:
        with transaction(env.engine) as holder:
            if resource == "head":
                statement = select(AuditHead).where(AuditHead.tenant_id == env.scope.tenant_id)
            elif resource == "session":
                statement = select(BrowserSession).where(
                    BrowserSession.tenant_id == env.scope.tenant_id,
                    BrowserSession.user_id == env.ids["admin"],
                )
            else:
                statement = select(User).where(
                    User.tenant_id == env.scope.tenant_id, User.id == env.ids["admin"]
                )
            assert holder.scalar(statement.with_for_update()) is not None
            started = monotonic()
            pending = pool.submit(submit)
            try:
                response = pending.result(timeout=2.25)
                elapsed = monotonic() - started
            except TimeoutError:
                response, elapsed = None, monotonic() - started
        if response is None:
            response = pending.result(timeout=5)
    assert response.status_code == 503, (
        f"Mutation reached HTTP{response.status_code} after held authorization lock; "
        f"observed wait {elapsed:.2f}s"
    )
    assert elapsed < 2, "Authorization exceeded the existing one-second lock deadline"
    assert response.json()["error"]["code"] == "unavailable"
    assert "SELECT" not in response.text and "lock" not in response.text
    assert env.client.get("/api/v1/auth/me").status_code == 200
    with transaction(env.engine) as session:
        assert session.get(AuditHead, env.scope.tenant_id).last_sequence == before
        assert session.get(WorkspaceSettings, env.scope.tenant_id) is None
        assert verify_chain(session, env.scope).valid
