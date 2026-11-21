from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from uuid import uuid4

import pytest
from mediguard_api.audit.models import AuditEvent
from mediguard_api.audit.service import verify_chain
from mediguard_api.baselines.models import Baseline, BaselinePeer, BaselineRevision, BaselineService
from mediguard_api.db import transaction
from sqlalchemy import event, func, select

from tests.integration.auth_support import ORIGIN, mutation_headers, signin
from tests.integration.baseline_support import body, path, publish
from tests.integration.inventory_support import InventoryEnvironment

pytestmark = pytest.mark.postgres


def operations(env, revision):
    return [
        ("GET", "/api/v1/baselines", None),
        ("GET", path(env), None),
        ("GET", path(env, history=True), None),
        ("GET", f"/api/v1/baselines/{revision['baseline_id']}/revisions/{revision['id']}", None),
        ("POST", path(env, history=True), body(expected_version=1)),
    ]


def test_all_baseline_endpoints_require_session(inventory_env: InventoryEnvironment) -> None:
    env = inventory_env
    revision = publish(env)
    env.auth.client.cookies.clear()
    for method, target, payload in operations(env, revision):
        assert (
            env.auth.client.request(
                method, target, json=payload, headers={"Origin": ORIGIN}
            ).status_code
            == 401
        )


@pytest.mark.parametrize("role", ["viewer", "analyst", "admin"])
def test_each_role_reads_and_only_admin_publishes(inventory_env, role) -> None:
    env = inventory_env
    revision = publish(env)
    env.auth.client.cookies.clear()
    info = signin(env.auth, role)
    for method, target, payload in operations(env, revision):
        response = env.auth.client.request(
            method, target, json=payload, headers=mutation_headers(info)
        )
        expected = 200 if method == "GET" else 201 if role == "admin" else 403
        assert response.status_code == expected, response.text
        assert response.headers["cache-control"] == "no-store"


@pytest.mark.parametrize("missing", ["Origin", "X-CSRF-Token"])
def test_publish_and_retire_require_origin_and_csrf(inventory_env, missing) -> None:
    env = inventory_env
    publish(env)
    headers = mutation_headers(env.info)
    del headers[missing]
    for state in ["active", "retired"]:
        assert (
            env.auth.client.post(
                path(env, history=True),
                headers=headers,
                json=body(expected_version=1, state=state, peers=[], services=[]),
            ).status_code
            == 403
        )


def test_foreign_tenant_and_nested_parent_cannot_read_or_publish(inventory_env) -> None:
    env = inventory_env
    revision = publish(env)
    headers = mutation_headers(env.info)
    another = env.auth.client.post(
        "/api/v1/devices",
        headers=headers,
        json={"asset_tag": "OTHER-01", "name": "Fictional other", "profile": "other"},
    ).json()
    second = env.auth.client.post(
        f"/api/v1/devices/{another['id']}/baseline/revisions?capture_segment_id={env.segment['id']}",
        headers=headers,
        json=body(),
    )
    assert second.status_code == 201
    assert (
        env.auth.client.get(
            f"/api/v1/baselines/{second.json()['baseline_id']}/revisions/{revision['id']}"
        ).status_code
        == 404
    )
    env.auth.client.cookies.clear()
    info = signin(env.auth, "foreign", tenant="lab-b")
    for method, target, payload in operations(env, revision):
        result = env.auth.client.request(
            method, target, json=payload, headers=mutation_headers(info)
        )
        if target == "/api/v1/baselines":
            assert result.status_code == 200 and result.json()["items"] == []
        else:
            assert result.status_code == 404, result.text
    for field, value in [
        ("device_id", env.device["id"]),
        ("capture_segment_id", env.segment["id"]),
    ]:
        assert env.auth.client.get("/api/v1/baselines", params={field: value}).status_code == 404
    assert (
        env.auth.client.get("/api/v1/baselines", params={"after": revision["baseline_id"]}).json()[
            "items"
        ]
        == []
    )
    # A same-tenant device cannot use a foreign segment.
    own = env.auth.client.post(
        "/api/v1/devices",
        headers=mutation_headers(info),
        json={"asset_tag": "LOCAL-01", "name": "Fictional", "profile": "other"},
    ).json()
    assert (
        env.auth.client.post(
            f"/api/v1/devices/{own['id']}/baseline/revisions?capture_segment_id={env.segment['id']}",
            headers=mutation_headers(info),
            json=body(),
        ).status_code
        == 404
    )


@pytest.mark.parametrize("reference", ["owner", "peer"])
def test_foreign_owner_and_peer_inventory_annotations_rejected(inventory_env, reference) -> None:
    env = inventory_env
    if reference == "owner":
        payload = body(owner_user_id=str(env.auth.ids["foreign"]))
    else:
        env.auth.client.cookies.clear()
        foreign = signin(env.auth, "foreign", tenant="lab-b")
        peer = env.auth.client.post(
            "/api/v1/devices",
            headers=mutation_headers(foreign),
            json={"asset_tag": "PEER-01", "name": "Fictional peer", "profile": "other"},
        ).json()
        env.auth.client.cookies.clear()
        env.info = signin(env.auth)
        payload = body(peers=[{"address": "198.51.100.20", "peer_device_id": peer["id"]}])
    result = env.auth.client.post(
        path(env, history=True), headers=mutation_headers(env.info), json=payload
    )
    assert result.status_code == 404
    assert env.auth.client.get("/api/v1/baselines").json()["items"] == []


def test_full_snapshots_history_pagination_and_retirement_are_audited(inventory_env) -> None:
    env = inventory_env
    assert env.auth.client.get(path(env)).json()["reason"] == "missing"
    assert env.auth.client.get(path(env, history=True)).json()["items"] == []
    first = publish(env, owner_user_id=str(env.auth.ids["analyst"]))
    assert first["peer_count"] == first["service_count"] == 1
    assert first["approved_by_user_id"] == str(env.auth.ids["admin"])
    env.auth.clock.now += timedelta(seconds=1)
    second = publish(env, expected_version=1, peers=[], services=[])
    assert second["version"] == 2
    current = env.auth.client.get(path(env)).json()
    assert current["status"] == "active" and current["selected"]["peers"] == []
    env.auth.clock.now += timedelta(seconds=1)
    third = publish(env, expected_version=2, state="retired", peers=[], services=[])
    assert env.auth.client.get(path(env)).json()["reason"] == "retired"
    assert (
        env.auth.client.get(
            f"/api/v1/baselines/{first['baseline_id']}/revisions/{first['id']}"
        ).json()
        == first
    )
    history = path(env, history=True)
    page = env.auth.client.get(history + "&limit=2").json()
    assert [item["version"] for item in page["items"]] == [1, 2]
    assert page["next_version"] == 2 and "peers" not in page["items"][0]
    assert env.auth.client.get(history + "&after_version=2").json()["items"][0]["id"] == third["id"]
    for target in ["/api/v1/baselines", history]:
        for limit in [0, 101]:
            assert env.auth.client.get(target, params={"limit": limit}).status_code == 422
    for method in ["PATCH", "DELETE"]:
        assert (
            env.auth.client.request(
                method,
                f"/api/v1/baselines/{first['baseline_id']}/revisions/{first['id']}",
                headers=mutation_headers(env.info),
                json={},
            ).status_code
            == 405
        )
    with transaction(env.auth.engine) as session:
        assert verify_chain(session, env.auth.scope).valid
        actions = list(
            session.scalars(
                select(AuditEvent.action)
                .where(
                    AuditEvent.tenant_id == env.auth.scope.tenant_id,
                    AuditEvent.resource_type == "baseline",
                )
                .order_by(AuditEvent.sequence)
            )
        )
        assert actions == ["baseline.published", "baseline.published", "baseline.retired"]


@pytest.mark.parametrize("initial", [True, False])
def test_competing_publications_have_one_winner(inventory_env, initial) -> None:
    env = inventory_env
    if not initial:
        publish(env)
    with ThreadPoolExecutor(max_workers=2) as pool:
        statuses = list(
            pool.map(
                lambda _: (
                    env.auth.client.post(
                        path(env, history=True),
                        headers=mutation_headers(env.info),
                        json=body(expected_version=0 if initial else 1),
                    ).status_code
                ),
                range(2),
            )
        )
    assert sorted(statuses) == [201, 409]
    with transaction(env.auth.engine) as session:
        assert verify_chain(session, env.auth.scope).valid
        assert session.scalar(
            select(func.count())
            .select_from(BaselineRevision)
            .where(BaselineRevision.tenant_id == env.auth.scope.tenant_id)
        ) == (1 if initial else 2)


@pytest.mark.parametrize("initial", [True, False])
def test_failed_commit_leaves_no_snapshot_version_or_audit_change(inventory_env, initial, caplog):
    env = inventory_env
    if not initial:
        publish(env)
    models = [Baseline, BaselineRevision, BaselinePeer, BaselineService]
    with transaction(env.auth.engine) as session:
        before = verify_chain(session, env.auth.scope).checked_count
        counts = [
            session.scalar(
                select(func.count())
                .select_from(model)
                .where(model.tenant_id == env.auth.scope.tenant_id)
            )
            for model in models
        ]

    def fail_commit(session):
        raise RuntimeError("untrusted-baseline-commit-detail")

    factory = env.auth.app.state.session_factory
    event.listen(factory, "before_commit", fail_commit)
    try:
        result = env.auth.client.post(
            path(env, history=True),
            headers=mutation_headers(env.info),
            json=body(expected_version=0 if initial else 1),
        )
    finally:
        event.remove(factory, "before_commit", fail_commit)
    assert result.status_code == 500 and "set-cookie" not in result.headers
    assert "untrusted-baseline-commit-detail" not in result.text + caplog.text
    with transaction(env.auth.engine) as session:
        assert verify_chain(session, env.auth.scope).checked_count == before
        assert [
            session.scalar(
                select(func.count())
                .select_from(model)
                .where(model.tenant_id == env.auth.scope.tenant_id)
            )
            for model in models
        ] == counts
        if not initial:
            assert (
                session.scalar(
                    select(Baseline.version).where(Baseline.tenant_id == env.auth.scope.tenant_id)
                )
                == 1
            )


def test_safe_errors_bounds_versions_and_authority_overrides(inventory_env) -> None:
    env = inventory_env
    target = path(env, history=True)
    headers = mutation_headers(env.info)
    assert (
        env.auth.client.post(target, headers=headers, json=body(expected_version=1)).status_code
        == 409
    )
    assert (
        env.auth.client.post(
            target, headers=headers, json=body(state="retired", peers=[], services=[])
        ).status_code
        == 409
    )
    bad = env.auth.client.post(
        target, headers=headers, json=body(tenant_id=str(env.auth.foreign_scope.tenant_id))
    )
    assert bad.status_code == 422 and str(env.auth.foreign_scope.tenant_id) not in bad.text
    assert (
        env.auth.client.post(
            target,
            headers={**headers, "Content-Type": "application/json"},
            content=b"x" * 262145,
        ).status_code
        == 413
    )
    # Largest approved snapshot is accepted, not trapped by the inventory 4 KiB limit.
    large = publish(
        env,
        peers=[
            {"address": f"198.51.100.{i}", "label": "Fictional peer " + "x" * 70}
            for i in range(100)
        ],
        services=[
            {"peer_address": f"198.51.100.{i}", "transport": "tcp", "port": 443} for i in range(100)
        ],
    )
    assert large["peer_count"] == large["service_count"] == 100
    assert (
        env.auth.client.get(f"/api/v1/baselines/{uuid4()}/revisions/{large['id']}").status_code
        == 404
    )


def test_admin_publication_budget_is_shared(inventory_env) -> None:
    env = inventory_env
    # Inventory setup consumed three mutations from the same 30/min admin budget.
    for version in range(27):
        publish(env, expected_version=version)
    assert (
        env.auth.client.post(
            path(env, history=True),
            headers=mutation_headers(env.info),
            json=body(expected_version=27),
        ).status_code
        == 429
    )


def test_connection_limit_uses_exact_original_revision_and_explicit_disable(inventory_env):
    env = inventory_env
    exact = str(2**53 + 1)
    first = publish(env, connection_byte_limit=exact)
    assert first["connection_byte_limit"] == exact
    second = publish(env, expected_version=1, peers=[], services=[])
    assert second["connection_byte_limit"] == exact
    disabled = publish(env, expected_version=2, connection_byte_limit=None)
    assert disabled["connection_byte_limit"] is None
    for revision, limit in ((first, exact), (second, exact), (disabled, None)):
        item = env.auth.client.get(
            f"/api/v1/baselines/{revision['baseline_id']}/revisions/{revision['id']}"
        )
        assert item.status_code == 200 and item.json()["connection_byte_limit"] == limit
    stale = env.auth.client.post(
        path(env, history=True),
        headers=mutation_headers(env.info),
        json=body(expected_version=1, connection_byte_limit="10"),
    )
    assert stale.status_code == 409
    assert env.auth.client.get(path(env)).json()["selected"]["connection_byte_limit"] is None
    retired = publish(env, expected_version=3, state="retired", peers=[], services=[])
    assert retired["connection_byte_limit"] is None


def test_connection_limit_rejects_ambiguous_or_invalid_wire_values(inventory_env):
    env = inventory_env
    for value in (
        0,
        1,
        True,
        "0",
        "01",
        "-1",
        "1.5",
        "1e6",
        " 10",
        "１０",
        "1\n",
        "1\r",
        "1\r\n",
        "1\u2028",
        "1\u2029",
        str(2**63),
    ):
        response = env.auth.client.post(
            path(env, history=True),
            headers=mutation_headers(env.info),
            json=body(connection_byte_limit=value),
        )
        assert response.status_code == 422
    invalid = env.auth.client.post(
        path(env, history=True),
        headers=mutation_headers(env.info),
        json=body(state="retired", peers=[], services=[], connection_byte_limit="10"),
    )
    assert invalid.status_code == 422
    assert env.auth.client.get("/api/v1/baselines").json()["items"] == []
    first = publish(env, connection_byte_limit=str(2**63 - 1))
    assert first["connection_byte_limit"] == str(2**63 - 1)
    with transaction(env.auth.engine) as session:
        assert verify_chain(session, env.auth.scope).valid


@pytest.mark.parametrize("role", ["analyst", "viewer", "foreign"])
def test_connection_limit_publication_obeys_current_authority(inventory_env, role):
    env = inventory_env
    first = publish(env, connection_byte_limit="1000")
    env.auth.client.cookies.clear()
    info = signin(env.auth, role, tenant="lab-b" if role == "foreign" else "lab-a")
    response = env.auth.client.post(
        path(env, history=True),
        headers=mutation_headers(info),
        json=body(expected_version=1, connection_byte_limit="2000"),
    )
    assert response.status_code == (404 if role == "foreign" else 403)
    if role == "foreign":
        response = env.auth.client.get(
            f"/api/v1/baselines/{first['baseline_id']}/revisions/{first['id']}"
        )
        assert response.status_code == 404
    else:
        assert env.auth.client.get(path(env)).json()["selected"]["connection_byte_limit"] == "1000"
