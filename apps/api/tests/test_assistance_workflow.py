"""Local assistance needs current authority and an exact bounded evidence graph."""

import asyncio
from types import SimpleNamespace
from uuid import UUID

import pytest
from mediguard_api.ai.assembly import assemble
from mediguard_api.ai.assistant import assist
from pydantic import ValidationError
from test_evidence_assembly import AT, aliases, case

from scripts.export_openapi import schema_bytes


def test_assistance_post_has_reviewed_cookie_csrf_policy_without_submitted_evidence():
    import json

    schema = json.loads(schema_bytes())
    operation = schema["paths"]["/api/v1/incidents/{incident_id}/assistance"]["post"]
    assert operation["x-mediguard-client"] == {
        "browser": True,
        "csrf": True,
        "session": "none",
    }
    assert "requestBody" not in operation


def test_assistance_envelope_rejects_a_candidate_from_other_facts():
    from mediguard_api.ai.workflow import Assistance, Generation

    bundle = assemble(case(), (), aliases(), AT)
    analysis = asyncio.run(assist(bundle.minimized_evidence))
    off = Generation(state="disabled", reason=None, ai_analysis=None)
    view = Assistance(bundle=bundle, analysis=analysis, generation=off)
    assert view.analysis.mode == "deterministic" and view.schema_version == 2
    foreign = analysis.model_copy(update={"facts_sha256": "f" * 64})
    with pytest.raises(ValidationError):
        Assistance(bundle=bundle, analysis=foreign, generation=off)


def test_assistance_envelope_rejects_dangling_citations_and_misleading_mode():
    from mediguard_api.ai.assistant import CitedText
    from mediguard_api.ai.workflow import Assistance, Generation

    bundle = assemble(case(), (), aliases(), AT)
    analysis = asyncio.run(assist(bundle.minimized_evidence))
    off = Generation(state="disabled", reason=None, ai_analysis=None)
    for change in (
        {"reason": None},
        {"model_version": "not-a-reviewed-provider"},
        {"mode": "ai_assisted"},
        {
            "observed_facts": (
                CitedText(text="Unsupported citation", references=("case:" + "a" * 64,)),
            )
        },
        {"summary": "\U0001f600" * 65536, "draft": "\U0001f600" * 65536},
    ):
        with pytest.raises(ValidationError):
            Assistance(bundle=bundle, analysis=analysis.model_copy(update=change), generation=off)


@pytest.fixture
def workflow_env(monkeypatch):
    """Exercise actual HTTP/phase orchestration; real authority needs native tests."""
    import secrets

    from fastapi.testclient import TestClient
    from mediguard_api.ai import workflow
    from mediguard_api.auth.dependencies import AuthContext, AuthRuntime
    from mediguard_api.auth.models import Role, User
    from mediguard_api.auth.passwords import Passwords
    from mediguard_api.auth.proofs import SessionProofs
    from mediguard_api.auth.session_service import Identity
    from mediguard_api.factory import create_app
    from mediguard_api.tenancy.repository import TenantScope
    from pydantic import SecretStr
    from sqlalchemy.orm import Session

    from scripts.export_openapi import SchemaSettings

    settings = SchemaSettings(app_env="test", api_allowed_hosts=["testserver"])
    runtime = AuthRuntime(settings, Passwords(), SessionProofs(secrets.token_urlsafe(48)))
    state = {
        "active": False,
        "opened": 0,
        "closed": 0,
        "bundle": assemble(case(), (), aliases(), AT),
        "role": Role.ANALYST,
        "tenant_id": UUID(int=100),
        "user_id": UUID(int=101),
        "error": None,
        "commit_error": None,
        "budgets": [],
    }

    def authentication(request):
        if state["error"]:
            raise state["error"]
        assert not state["active"]
        state["opened"] += 1
        state["active"] = True
        user = User(id=state["user_id"], tenant_id=state["tenant_id"], role=state["role"])
        identity = Identity(
            TenantScope(state["tenant_id"]), user, None, SecretStr("fictional-session-token")
        )
        try:
            with Session() as session, session.begin():
                yield AuthContext(session, identity, runtime)
                if state["commit_error"]:
                    raise state["commit_error"]
        finally:
            state["active"] = False
            state["closed"] += 1

    def prepare(context, kind, identifier):
        assert state["active"] and context.session.in_transaction()
        assert kind == "manual" and identifier == UUID(int=500)
        return state["bundle"]

    def budget(engine, proofs, budgets, now):
        assert state["active"]
        state["budgets"].append(budgets)

    monkeypatch.setattr(workflow, "authenticated", authentication)
    monkeypatch.setattr(workflow.service, "prepare", prepare)
    monkeypatch.setattr(workflow, "consume_budgets", budget)
    with TestClient(create_app(settings)) as client:
        yield SimpleNamespace(
            client=client,
            state=state,
            path="/api/v1/incidents/" + str(UUID(int=500)) + "/assistance?kind=manual",
        )


def test_http_preparation_closes_before_assistance_and_finishes_under_fresh_phase(
    workflow_env, monkeypatch
):
    from mediguard_api.ai import assistant

    env = workflow_env
    original = assistant.assist
    calls = []

    async def local_only(facts, **options):
        assert not env.state["active"] and env.state["closed"] == 1
        assert options == {}
        calls.append(facts)
        return await original(facts)

    def no_client(*args, **kwargs):
        raise AssertionError("Local preparation must never construct a provider client")

    monkeypatch.setattr(assistant, "assist", local_only)
    monkeypatch.setattr("httpx.AsyncClient", no_client)
    response = env.client.post(env.path)
    assert response.status_code == 200, response.text
    assert response.headers["cache-control"] == "no-store"
    assert len(response.content) <= 524288
    data = response.json()
    assert data["analysis"]["mode"] == "deterministic"
    assert data["analysis"]["reason"] == "disabled"
    assert data["bundle"]["facts_sha256"] == data["analysis"]["facts_sha256"]
    assert data["schema_version"] == 2
    assert data["generation"] == {"state": "disabled", "reason": None, "ai_analysis": None}
    assert len(calls) == 1 and env.state["opened"] == env.state["closed"] == 2
    assert not env.state["active"]
    assert env.state["budgets"] == [
        [
            (f"assistance-user:{UUID(int=100)}:{UUID(int=101)}", 5),
            (f"assistance-tenant:{UUID(int=100)}", 50),
        ]
    ]


@pytest.mark.parametrize("change", ["case", "local_map", "tenant", "user", "role", "session"])
def test_http_changed_evidence_or_authority_after_assistance_returns_no_candidate(
    workflow_env, monkeypatch, change
):
    from mediguard_api.ai import assistant
    from mediguard_api.auth.models import Role
    from mediguard_api.errors import ApiError

    env = workflow_env
    original = assistant.assist

    async def change_during_wait(facts):
        assert not env.state["active"]
        result = await original(facts)
        if change == "case":
            env.state["bundle"] = assemble(
                case().model_copy(update={"version": 2}), (), aliases(), AT
            )
        elif change == "local_map":
            bundle = env.state["bundle"]
            ref = bundle.local_references[0].model_copy(update={"record_id": UUID(int=999)})
            env.state["bundle"] = bundle.model_copy(update={"local_references": (ref,)})
        elif change in {"tenant", "user"}:
            env.state[change + "_id"] = UUID(int=999)
        elif change == "role":
            env.state["role"] = Role.VIEWER
        else:
            env.state["error"] = ApiError(401, "unauthenticated", "Authentication required")
        return result

    monkeypatch.setattr(assistant, "assist", change_during_wait)
    response = env.client.post(env.path)
    expected = 409 if change in {"case", "local_map"} else 401 if change == "session" else 403
    assert response.status_code == expected, response.text
    assert "analysis" not in response.json() and "bundle" not in response.json()
    assert not env.state["active"]


def test_http_final_transaction_failure_cannot_publish_prepared_result(workflow_env, monkeypatch):
    from mediguard_api.ai import assistant
    from sqlalchemy.exc import SQLAlchemyError

    env = workflow_env
    original = assistant.assist

    async def failed_commit(facts):
        result = await original(facts)
        env.state["commit_error"] = SQLAlchemyError("fictional private failure")
        return result

    monkeypatch.setattr(assistant, "assist", failed_commit)
    response = env.client.post(env.path)
    assert response.status_code == 503
    assert "fictional private" not in response.text and "analysis" not in response.json()
    assert env.state["closed"] == 2 and not env.state["active"]


@pytest.mark.parametrize(
    "suffix,body",
    [
        ("&kind=manual", None),
        ("&tenant_id=foreign", None),
        ("", b"{}"),
        ("", b'{"provider":"unreviewed"}'),
    ],
)
def test_http_rejects_submitted_context_before_any_preparation(workflow_env, suffix, body):
    env = workflow_env
    response = env.client.post(
        env.path + suffix,
        content=body,
        headers={"content-type": "application/json"} if body else None,
    )
    assert response.status_code == 422
    assert env.state["opened"] == 0 and not env.state["budgets"]


def test_http_unsupported_body_type_is_rejected_at_the_existing_boundary(workflow_env):
    env = workflow_env
    response = env.client.post(env.path, content=b"{}")
    assert response.status_code == 415
    assert env.state["opened"] == 0 and not env.state["budgets"]


def test_invalid_assistance_fails_closed_without_reauthorization_or_private_echo(
    workflow_env, monkeypatch
):
    from mediguard_api.ai import assistant
    from mediguard_api.ai.claims import ClaimError

    env = workflow_env

    async def invalid(facts):
        assert not env.state["active"]
        raise ClaimError("invalid_evidence")

    monkeypatch.setattr(assistant, "assist", invalid)
    response = env.client.post(env.path)
    assert response.status_code == 503 and "analysis" not in response.json()
    assert env.state["opened"] == env.state["closed"] == 1


def test_caller_cancellation_never_finishes_or_returns_an_assistance_candidate(monkeypatch):
    from mediguard_api.ai import assistant, router
    from mediguard_api.ai.workflow import Prepared

    prepared = Prepared(
        UUID(int=500), UUID(int=100), UUID(int=101), assemble(case(), (), aliases(), AT)
    )

    async def cancelled(facts):
        raise asyncio.CancelledError

    def unexpected(*args):
        raise AssertionError("A cancelled candidate must not proceed to completion")

    monkeypatch.setattr(assistant, "assist", cancelled)
    monkeypatch.setattr(router, "finish_assistance", unexpected)
    with pytest.raises(asyncio.CancelledError):
        asyncio.run(router.investigation_assistance(None, prepared))
