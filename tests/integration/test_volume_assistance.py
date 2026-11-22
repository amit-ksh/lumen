"""Verified original NET-004 evidence reaches local assistance without counter disclosure."""

from uuid import UUID

import pytest
from mediguard_api.ai.aliases import scoped_aliases
from mediguard_api.ai.schemas import EvidenceBundle
from mediguard_api.ai.workflow import Assistance
from mediguard_api.audit.service import verify_chain
from mediguard_api.db import transaction
from mediguard_api.ingestion.models import NetworkEvent
from sqlalchemy import update

from tests.integration.auth_support import mutation_headers, signin
from tests.integration.test_connection_volume import prepare
from tests.integration.test_failure_windows import drain
from tests.integration.test_ingestion import send

pytestmark = pytest.mark.postgres


def target(env):
    _, policy, payload = prepare(env)
    assert send(env, payload).status_code == 200
    drain(env)
    signin(env.auth)
    response = env.auth.client.get("/api/v1/incidents", params={"rule_id": "NET-004"})
    assert response.status_code == 200
    assert len(response.json()["items"]) == 1
    identifier = response.json()["items"][0]["id"]
    return "/api/v1/incidents/" + identifier, policy


@pytest.mark.parametrize("role", ["admin", "analyst", "viewer", "foreign"])
def test_original_volume_bundle_and_local_assistance_keep_role_scope(sensor_env, role):
    env = sensor_env
    path, policy = target(env)
    info = signin(env.auth, role, **({"tenant": "lab-b"} if role == "foreign" else {}))
    query = {"kind": "network"}
    before = env.auth.client.get(path, params=query)
    with transaction(env.auth.engine) as session:
        chain = verify_chain(session, env.auth.scope)
    response = env.auth.client.get(path + "/evidence-bundle", params=query)
    if role == "foreign":
        assert response.status_code == 404
    else:
        assert response.status_code == 200, response.text
        bundle = EvidenceBundle.model_validate_json(response.content)
        facts = bundle.minimized_evidence
        assert len(facts.alerts) == 1 and facts.alerts[0].rule_id == "NET-004"
        assert len(facts.matches) == 2 and not facts.windows
        aliases = scoped_aliases(
            env.auth.app.state.auth.proofs,
            env.auth.scope.tenant_id,
            "network",
            UUID(path.rsplit("/", 1)[1]),
        )
        assert {item.baseline_revision_ref for item in facts.events} == {
            aliases("baseline_revision", policy.id)
        }
        assert {item.reason for item in facts.matches} == {"connection_byte_limit_exceeded"}
        for name in ("origin_bytes", "response_bytes", "connection_byte_limit", "total_bytes"):
            assert '"' + name + '"' not in facts.model_dump_json()
        assert "9223372036854775807" not in response.text
        assert "18446744073709551614" not in response.text
        assert response.headers["cache-control"] == "no-store"
    result = env.auth.client.post(
        path + "/assistance", params=query, headers=mutation_headers(info)
    )
    assert result.status_code == (404 if role == "foreign" else 403 if role == "viewer" else 200), (
        result.text
    )
    if role in {"admin", "analyst"}:
        analysis = Assistance.model_validate_json(result.content).analysis
        assert analysis.mode == "deterministic" and analysis.reason == "disabled"
        assert analysis.model_version is None
        assert "connection_byte_limit_exceeded" in analysis.summary
        assert "Counter values and the numeric limit are omitted" in analysis.summary
        assert "NET-002" not in analysis.summary
        assert "18446744073709551614" not in analysis.summary
        assert len(analysis.explanations[0].references) == 3
        assert env.auth.client.get(path + "/notes", params=query).json()["items"] == []
        assert env.auth.client.get(path, params=query).json() == before.json()
    with transaction(env.auth.engine) as session:
        assert verify_chain(session, env.auth.scope) == chain


@pytest.mark.parametrize("counter", [None, 299, 300])
def test_invalid_positive_volume_cannot_become_assistance(sensor_env, counter):
    env = sensor_env
    path, _ = target(env)
    info = signin(env.auth)
    with transaction(env.auth.engine) as session:
        session.execute(
            update(NetworkEvent)
            .where(
                NetworkEvent.tenant_id == env.auth.scope.tenant_id,
                NetworkEvent.stable_record_key == "volume-004",
            )
            .values(response_bytes=counter)
        )
    bundle = env.auth.client.get(path + "/evidence-bundle", params={"kind": "network"})
    result = env.auth.client.post(
        path + "/assistance", params={"kind": "network"}, headers=mutation_headers(info)
    )
    assert bundle.status_code == result.status_code == 503
    assert "minimized_evidence" not in bundle.json() and "analysis" not in result.json()
