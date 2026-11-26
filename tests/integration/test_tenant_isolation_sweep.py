"""Cross-tenant sweep generated from the OpenAPI operation list (F5; ADR-0051).

Tenant A is populated through the real pipeline (events, alerts, incidents, baselines, sensors,
filters, imports). A valid administrator session in tenant B then calls every session-authenticated
operation with tenant A's real ids, cursors and filters. Path-identified operations must answer 404
or 403; nothing may answer 2xx with A data; no response may contain any A row id; and A's rows must
be byte-identical afterwards. The operation list is generated, not hand-written: a new operation
with an unmapped path parameter fails the test.
"""

import itertools
import json
from datetime import timedelta
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from tests.integration.auth_support import mutation_headers, signin
from tests.integration.identity_support import (
    BOUND_MAC,
    STATIC_ADDRESS,
    body,
    configure,
    enable,
    row_for,
    send,
)
from tests.integration.import_support import apply, cmms, nac, upload
from tests.integration.isolation_support import (
    ENUM_PATH_PARAMS,
    PATH_TABLES,
    Forge,
    all_row_ids,
    harvest,
    operations,
    resolve,
    sensor_operations,
    tenant_digest,
)
from tests.integration.mfa_support import arm
from tests.integration.test_investigation_reads import prepare
from tests.integration.test_investigation_workflow import create as create_manual

pytestmark = pytest.mark.postgres

QUERY_TABLES = {
    "device_id": ("devices",),
    "sensor_id": ("sensors",),
    "capture_segment_id": ("capture_segments",),
    "source_session_id": ("source_sessions",),
    "actor_id": ("users",),
    "resource_id": ("audit_events", "devices"),
}
# Path parameters whose tenant-A rows need subsystems this sweep does not run (retention
# executions, approvals and holds). Their cross-tenant behavior is covered by the existing
# per-resource suites (tests/integration/test_retention_*.py, test_positive_*.py).
UNSEEDED_ALLOWED = {"operation_id", "run_id", "expiry_id"}
# The provider PATCH body has format-checked fields (domains, secret reference) that the generic
# forger cannot satisfy; B's PATCH of A's provider is covered with a valid body in
# tests/integration/test_oidc.py::test_foreign_tenant_cannot_see_or_change_providers.
NOT_REACHED_ALLOWED = {
    ("POST", "/api/v1/retention-runs/{run_id}/retry"),
    ("PATCH", "/api/v1/oidc-providers/{provider_id}"),
}
SENSOR_TOKEN_OPERATIONS = [
    ("GET", "/api/v1/sensor/source-inputs"),
    ("GET", "/api/v1/sensor/source-sessions/{source_id}"),
    ("GET", "/api/v1/sensor/source-sessions/{source_id}/completion"),
    ("POST", "/api/v1/ingest/zeek/connections"),
    ("POST", "/api/v1/ingest/zeek/dns"),
    ("POST", "/api/v1/ingest/zeek/identity"),
    ("POST", "/api/v1/sensor/heartbeat"),
    ("POST", "/api/v1/sensor/source-sessions"),
    ("POST", "/api/v1/sensor/source-sessions/{source_id}/complete"),
]


def test_sensor_token_operations_are_exactly_the_reviewed_set(sensor_env):
    spec = sensor_env.auth.app.openapi()
    assert sorted(sensor_operations(spec)) == sorted(SENSOR_TOKEN_OPERATIONS)


def seed_oidc(env, headers) -> None:
    """An OIDC provider and a linked external identity, so the sweep reaches both resources."""
    provider = env.auth.client.post(
        "/api/v1/oidc-providers",
        headers=headers,
        json={
            "name": "Sweep lab IdP",
            "issuer": "http://127.0.0.1:9/lab-idp",
            "client_id": "sweep-client",
            "client_secret_ref": "env:MEDIGUARD_SWEEP_UNSET",  # pragma: allowlist secret
            "allowed_domains": ["lab.example"],
            "role_mapping": {"lab-viewers": "viewer"},
        },
    )
    assert provider.status_code == 201, provider.text
    linked = env.auth.client.post(
        f"/api/v1/oidc-providers/{provider.json()['id']}/identities",
        headers=headers,
        json={"user_id": str(env.auth.ids["viewer"]), "subject": "sweep-subject"},
    )
    assert linked.status_code == 201, linked.text


def seed_certificate(env) -> None:
    """One synthetic certificate row for tenant A, so certificate routes have a real id to probe."""
    from datetime import UTC, datetime

    from mediguard_api.db import transaction
    from mediguard_api.sensors.certificate_models import SensorCertificate
    from mediguard_api.sensors.models import Sensor
    from sqlalchemy import select

    with transaction(env.auth.engine) as session:
        sensor = session.scalar(
            select(Sensor).where(Sensor.tenant_id == env.auth.scope.tenant_id).limit(1)
        )
        assert sensor is not None
        now = datetime(2026, 11, 5, tzinfo=UTC)
        session.add(
            SensorCertificate(
                tenant_id=sensor.tenant_id,
                sensor_id=sensor.id,
                fingerprint="a1" * 32,
                serial="1a2b3c",
                key_algorithm="ec-p256",
                not_before=now,
                not_after=now.replace(year=2027),
                state="active",
                created_at=now,
                issued_by_user_id=env.auth.ids["admin"],
            )
        )


def seed_extras(env) -> None:
    session = signin(env.auth)
    headers = mutation_headers(session)
    saved = env.auth.client.post(
        "/api/v1/saved-filters",
        headers=headers,
        json={
            "name": "Fictional sweep filter",
            "selection": {"resource": "events", "filters": {"transport": "tcp"}},
        },
    )
    assert saved.status_code == 201, saved.text
    create_manual(env, session)
    env.info = session
    seed_oidc(env, headers)
    seed_certificate(env)
    assert upload(env, "cmms_assets", cmms(("SWEEP-1", "Model Q", "Lab bay 3"))).status_code == 200
    # A hardware binding, an identity observation and a pending NAC binding suggestion.
    configure(env, bind=True, tag="SWEEP-ID", mac=BOUND_MAC, address=STATIC_ADDRESS)
    configure(env, bind=False, tag="SWEEP-ID2", address="192.0.2.22")
    enable(env)
    sent = send(env, body([row_for(1, "dhcp_lease", BOUND_MAC, STATIC_ADDRESS)]))
    assert sent.status_code == 200, sent.text
    batch = upload(env, "nac_endpoints", nac(env, mac="02:00:5e:20:00:09", ip="192.0.2.22"))
    assert batch.status_code == 200, batch.text
    assert apply(env, batch.json()["id"]).status_code == 200


def expand(spec, operation, ids: dict[str, list[str]], unseeded: set[str]):
    """Yield (path, params) combinations; path parameters take A's real ids."""
    names, pools = [], []
    for parameter in operation.get("parameters", []):
        resolved = resolve(spec, parameter) if "$ref" in parameter else parameter
        if resolved["in"] != "path":
            continue
        name = resolved["name"]
        names.append(name)
        if name in ENUM_PATH_PARAMS:
            pools.append(list(resolve(spec, resolved["schema"]).get("enum", ["x"])))
            continue
        assert name in PATH_TABLES, f"unmapped path parameter {name}: add it to PATH_TABLES"
        pool = [value for table in PATH_TABLES[name] for value in ids[table][:2]]
        if not pool:
            unseeded.add(name)
            pool = [str(uuid4())]
        pools.append(pool[:4])
    for combination in itertools.islice(itertools.product(*pools), 16):
        yield dict(zip(names, combination, strict=True))


def query_variants(spec, operation, ids):
    """Cross-tenant filters; `kind` iterates its enum, id filters carry A's ids."""
    base: dict[str, str] = {}
    kinds: list[str | None] = [None]
    for parameter in operation.get("parameters", []):
        resolved = resolve(spec, parameter) if "$ref" in parameter else parameter
        if resolved["in"] != "query":
            continue
        name = resolved["name"]
        if name == "kind":
            enum = resolve(spec, resolved["schema"]).get("enum")
            if not enum:
                for option in resolve(spec, resolved["schema"]).get("anyOf", []):
                    enum = resolve(spec, option).get("enum") or enum
            kinds = list(enum or ["network"])
        elif name in QUERY_TABLES:
            pool = [v for table in QUERY_TABLES[name] for v in ids.get(table, [])[:1]]
            if pool:
                base[name] = pool[0]
    for kind in kinds:
        yield {**base, **({"kind": kind} if kind else {})}


def test_cross_tenant_sweep(sensor_env):
    env = sensor_env
    prepare(env)
    arm(env.auth)
    seed_extras(env)
    engine = env.auth.engine
    a_tenant = env.auth.scope.tenant_id
    spec = env.auth.app.openapi()

    tables = {t for pool in PATH_TABLES.values() for t in pool}
    ids = harvest(engine, a_tenant)
    assert tables <= set(ids)
    a_ids = all_row_ids(engine, a_tenant)
    assert len(a_ids) > 50
    # Cursors minted for tenant A's administrator, for the replay check below.
    a_cursors: dict[str, str] = {}
    for method, path, operation in operations(spec):
        names = {p["name"] for p in operation.get("parameters", [])}
        if method == "GET" and "{" not in path and {"after", "limit"} <= names:
            query = {"limit": 1}
            if "kind" in names:
                query["kind"] = "network"
            first = env.auth.client.get(path, params=query)
            if first.status_code == 200 and first.json().get("next_cursor"):
                a_cursors[path] = first.json()["next_cursor"]
    assert len(a_cursors) >= 4, sorted(a_cursors)

    before = tenant_digest(engine, a_tenant)

    clock = env.auth.clock
    with TestClient(env.auth.app) as b_client:
        b_session = {}

        def login_b():
            nonlocal b_session
            b_session = signin(env.auth, "foreign", client=b_client, tenant="lab-b")

        login_b()
        calls = 0
        reached: dict[str, int] = {"path_404_403": 0, "list_clean": 0, "body_refused": 0}
        unseeded: set[str] = set()
        failures: list[str] = []
        not_reached: set[tuple[str, str, int]] = set()
        b_session_start = [clock.now]

        def send(method, url, query, body):
            for _ in range(3):
                clock.now += timedelta(seconds=3)
                response = b_client.request(
                    method,
                    url,
                    params=query or None,
                    headers=mutation_headers(b_session) if method != "GET" else {},
                    **({"json": body} if body is not None else {}),
                )
                if response.status_code == 401:
                    login_b()
                    b_session_start[0] = clock.now
                elif response.status_code == 429:
                    # Budget windows are minutes to an hour; the injected clock jumps past them.
                    clock.now += timedelta(seconds=int(response.headers.get("retry-after", 60)) + 1)
                else:
                    break
            return response

        for method, path, operation in operations(spec):
            if path == "/api/v1/tenant" and method == "PATCH":
                continue  # B renaming B's own tenant is B's own state, tested separately
            schema = (
                operation.get("requestBody", {})
                .get("content", {})
                .get("application/json", {})
                .get("schema")
            )
            for params in expand(spec, operation, ids, unseeded):
                for query in query_variants(spec, operation, ids):
                    url = path.format(**params)
                    body = pool_body(spec, schema, ids) if schema is not None else None
                    response = send(method, url, query, body)
                    if response.status_code == 422 and schema is not None:
                        body = pool_body(spec, schema, ids, full=True)
                        response = send(method, url, query, body)
                    calls += 1
                    label = f"{method} {url} {query}"
                    if any(i in response.text for i in a_ids):
                        failures.append(f"LEAK {label} -> {response.status_code}")
                    if params:
                        if response.status_code in (403, 404):
                            reached["path_404_403"] += 1
                        elif response.status_code in (400, 405, 409, 413, 415, 422, 429):
                            not_reached.add((method, path, response.status_code))
                        else:
                            failures.append(f"NOT-ISOLATED {label} -> {response.status_code}")
                    elif body is not None and any(i in json.dumps(body) for i in a_ids):
                        if 200 <= response.status_code < 300:
                            failures.append(f"BODY-ACCEPTED {label} -> {response.status_code}")
                        else:
                            reached["body_refused"] += 1
                    elif method == "GET" and response.status_code == 200:
                        reached["list_clean"] += 1
                    if response.status_code >= 500:
                        failures.append(f"SERVER-ERROR {label} -> {response.status_code}")

        # Replay A's signed cursors from B: every one is refused or returns no A data.
        replayed = 0
        for path, cursor in a_cursors.items():
            clock.now += timedelta(seconds=3)
            query = {"after": cursor, "limit": 1}
            if "kind" in {p["name"] for p in spec["paths"][path]["get"].get("parameters", [])}:
                query["kind"] = "network"
            response = b_client.get(path, params=query)
            if response.status_code == 401:
                login_b()
                response = b_client.get(path, params=query)
            replayed += 1
            if any(i in response.text for i in a_ids) or response.status_code not in (
                200,
                400,
                422,
            ):
                failures.append(f"CURSOR {path} -> {response.status_code}")
            # A 200 may list tenant B's own rows (plain UUID cursors); the leak check above
            # proves no tenant A id appears in it.

    after = tenant_digest(engine, a_tenant)
    assert after == before, [t for t in before if before[t] != after[t]]
    print(
        f"sweep: {calls} calls, reached={reached}, cursors={replayed}, "
        f"unseeded={sorted(unseeded)}, not_reached={len(not_reached)}"
    )
    for item in sorted(not_reached):
        print("not reached:", *item)
    assert not failures, failures
    assert unseeded <= UNSEEDED_ALLOWED, sorted(unseeded - UNSEEDED_ALLOWED)
    assert {(m, p) for m, p, _ in not_reached} <= NOT_REACHED_ALLOWED, sorted(not_reached)
    assert reached["path_404_403"] >= 60 and reached["list_clean"] >= 15
    assert calls > 150 and replayed >= 4


def pool_body(spec, schema, ids, full=False):
    return Forge(
        spec,
        {
            "device_id": ids["devices"],
            "sensor_id": ids["sensors"],
            "capture_segment_id": ids["capture_segments"],
            "mapping_id": ids["device_mappings"],
            "baseline_id": ids["baselines"],
            "alert_id": ids["network_alerts"],
            "incident_id": ids["network_incidents"],
            "user_id": ids["users"],
            "binding_id": ids["device_hardware_bindings"],
            "batch_id": ids["import_batches"],
            "source_id": ids["source_sessions"],
        },
        full=full,
    ).value(schema)
