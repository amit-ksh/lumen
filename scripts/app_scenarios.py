"""Reviewed fixture/worker preparation for owned disposable application tests only."""

import re
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta
from importlib.resources import files
from typing import cast
from uuid import UUID, uuid4

from fastapi import FastAPI
from fastapi.testclient import TestClient
from mediguard_api.audit.service import AuditActor
from mediguard_api.auth.dependencies import AuthRuntime
from mediguard_api.auth.models import BrowserSession, Role, User
from mediguard_api.auth.service import provision_user
from mediguard_api.baselines.models import BaselineRevision
from mediguard_api.baselines.schemas import BaselinePublish
from mediguard_api.baselines.service import publish_baseline, snapshot_view
from mediguard_api.db import transaction
from mediguard_api.demo.bundle import (
    SEGMENT_ID,
    SYNTHETIC_EPOCH,
    TENANT_ID,
    TENANT_SLUG,
    SeedBundle,
    resource_id,
)
from mediguard_api.detection.__main__ import run_batch
from mediguard_api.inventory.models import DeviceProfile, IdentityConfidence, MappingState
from mediguard_api.inventory.schemas import (
    DeviceArchive,
    DeviceCreate,
    MappingCreate,
    MappingPublish,
)
from mediguard_api.inventory.service import (
    archive_device,
    create_device,
    create_mapping,
    publish_mapping,
)
from mediguard_api.retention import purge
from mediguard_api.retention.models import RetentionRun
from mediguard_api.saved_filters.models import SavedFilter
from mediguard_api.sensors.models import SensorCredential
from mediguard_api.tenancy.repository import TenantScope
from mediguard_contracts.fixture_catalog import MAX_FIXTURE_BYTES, reviewed_input
from pydantic import SecretStr
from sqlalchemy import select, text
from sqlalchemy.engine import Engine


@dataclass(frozen=True)
class BrowserAuthority:
    username: str
    password: SecretStr


@dataclass(frozen=True)
class ScenarioPreparation:
    events: int
    replayed: int
    completed_sources: int
    worker_actions: int
    authorities: dict[str, BrowserAuthority]
    retention_sources: tuple[str, ...]


def _owned_runtime(app: FastAPI, engine: Engine) -> AuthRuntime:
    target = engine.url
    runtime = cast(AuthRuntime, app.state.auth)
    now = runtime.clock()
    if (
        target.drivername != "postgresql+psycopg"
        or target.database != "mediguard_test"
        or target.username != "mediguard_test"
        or target.host not in {"127.0.0.1", "localhost"}
        or target.query
        or app.state.owns_engine
        or app.state.engine is not engine
        or app.state.auth.settings.app_env != "test"
        or app.state.auth.settings.ai_enabled
        or now.tzinfo is None
    ):
        raise ValueError("owned_application_test_required")
    with engine.connect() as connection:
        schema = connection.scalar(text("SELECT current_schema()"))
        if not isinstance(schema, str) or not re.fullmatch(
            r"mg_(?:app_e2e|test)_[a-f0-9]{32}", schema
        ):
            raise ValueError("owned_application_schema_required")
    return runtime


def prepare(
    app: FastAPI,
    engine: Engine,
    bundle: SeedBundle,
    *,
    retention: bool = False,
    volume: bool = False,
    identity_approval: bool = False,
) -> ScenarioPreparation:
    """Actual machine API admission/replay/completion and actual fenced rule work."""
    runtime = _owned_runtime(app, engine)
    events = replayed = completions = 0
    retention_sources: list[str] = []
    scenarios: tuple[str, ...] = ("failures", "peer-edges")
    if retention:
        scenarios += ("normal",) * 4
    if identity_approval:
        scenarios += ("normal",) * 2
    if volume:
        scenarios += ("volume",)
    with TestClient(app, base_url="http://127.0.0.1") as client:
        headers = {"Authorization": "Bearer " + bundle.sensor_token.get_secret_value()}
        for name in scenarios:
            if name == "volume":
                scope = TenantScope(TENANT_ID)
                with transaction(engine) as session:
                    original = session.scalar(
                        select(BaselineRevision).where(
                            BaselineRevision.tenant_id == TENANT_ID,
                            BaselineRevision.id == resource_id("baseline-revision:DEV-PM-01"),
                        )
                    )
                    if original is None or original.connection_byte_limit is not None:
                        raise ValueError("owned_volume_original_policy_required")
                    policy = snapshot_view(session, scope, original)
                    publish_baseline(
                        session,
                        scope,
                        resource_id("user:admin"),
                        resource_id("device:DEV-PM-01"),
                        SEGMENT_ID,
                        BaselinePublish.model_validate(
                            {
                                "expected_version": 1,
                                "peers": [item.model_dump(exclude={"id"}) for item in policy.peers],
                                "services": [
                                    item.model_dump(exclude={"id"}) for item in policy.services
                                ],
                                "connection_byte_limit": "500",
                                "rationale": "Approved fictional connection-byte boundary scenario",
                            }
                        ),
                        SYNTHETIC_EPOCH + timedelta(seconds=1),
                        uuid4(),
                    )
            descriptor, reviewed = reviewed_input("metadata-v1-" + name)
            resource = files("mediguard_contracts").joinpath(
                "fixtures", "metadata-v1", name + ".jsonl"
            )
            with resource.open("rb") as handle:
                content = handle.read(MAX_FIXTURE_BYTES + 1)
            if len(content) > MAX_FIXTURE_BYTES:
                raise ValueError("packaged_scenario_bounds")
            records = [
                {"stable_record_key": key, "zeek_json": raw.decode("utf-8")}
                for (key, _), raw in zip(reviewed, content.splitlines(), strict=True)
            ]
            source_options = {"simulation_run_id": str(uuid4())} if name == "normal" else {}
            registered = client.post(
                "/api/v1/sensor/source-sessions",
                headers=headers,
                json={
                    "mode": "fixture",
                    "fixture_id": descriptor.fixture_id,
                    "manifest_sha256": descriptor.manifest_sha256,
                    "content_sha256": descriptor.content_sha256,
                    **source_options,
                },
            )
            if registered.status_code != 200:
                raise ValueError("application_scenario_registration_failed")
            identifier = registered.json()["source"]["id"]
            if name == "normal":
                retention_sources.append(identifier)
            for repetition in range(2):
                response = client.post(
                    "/api/v1/ingest/zeek/connections",
                    headers=headers,
                    json={
                        "source_session_id": identifier,
                        "batch_id": str(uuid4()),
                        "records": records,
                    },
                )
                if response.status_code != 200:
                    raise ValueError("application_scenario_ingestion_failed")
                ack = response.json()
                expected = "duplicate_count" if repetition else "accepted_count"
                unexpected = "accepted_count" if repetition else "duplicate_count"
                if (ack[expected], ack[unexpected], ack["rejected_count"]) != (len(records), 0, 0):
                    raise ValueError("application_scenario_receipt_mismatch")
                if repetition:
                    replayed += ack[expected]
                else:
                    events += ack[expected]
            completion = client.post(
                "/api/v1/sensor/source-sessions/" + identifier + "/complete",
                headers=headers,
                json={"completion_key": str(uuid4())},
            )
            if completion.status_code != 200:
                raise ValueError("application_scenario_completion_failed")
            completions += 1
    result = run_batch(engine, runtime.clock, max_jobs=1000, max_tenants=100)
    if (
        result.status != "idle_supported"
        or result.failed
        or result.unsupported_pending
        or result.supported_outstanding
    ):
        raise ValueError("application_scenario_worker_not_drained")
    authorities: dict[str, BrowserAuthority] = {}
    with transaction(engine) as session:
        for project in ("desktop", "mobile"):
            accounts = [(project, Role.ADMIN)]
            if retention:
                accounts += [
                    (project + "-owner", Role.VIEWER),
                    (project + "-receipt", Role.ANALYST),
                ]
            for key, role in accounts:
                authority = BrowserAuthority(
                    username="e2e-authority-" + key,
                    password=SecretStr(secrets.token_urlsafe(32)),
                )
                user_id = uuid4()
                provision_user(
                    session,
                    TenantScope(TENANT_ID),
                    actor=AuditActor(actor_type="system"),
                    user_id=user_id,
                    username=authority.username,
                    display_name="Fictional browser setup " + key,
                    password_hash=runtime.passwords.hash(authority.password.get_secret_value()),
                    role=role,
                    request_id=uuid4(),
                )
                authorities[key] = authority
                if role != Role.ADMIN:
                    now = runtime.clock()
                    for filter_name, filter_resource, saved_at in (
                        ("Fictional old alert filter", "alerts", now),
                        ("Fictional old incident filter", "incidents", now),
                        ("Fictional recent alert filter", "alerts", now + timedelta(days=3)),
                    ):
                        session.add(
                            SavedFilter(
                                id=uuid4(),
                                tenant_id=TENANT_ID,
                                owner_id=user_id,
                                name=filter_name,
                                resource=filter_resource,
                                filters={},
                                schema_version=1,
                                version=1,
                                created_at=saved_at,
                                updated_at=saved_at,
                            )
                        )

    if retention:
        # Close the cases through the human workflow while the disposable clock is historical.
        with TestClient(app, base_url="http://127.0.0.1") as client:
            origin = {"Origin": runtime.settings.web_origin}
            signed = client.post(
                "/api/v1/auth/login",
                headers=origin,
                json={
                    "tenant_slug": TENANT_SLUG,
                    "username": "admin",
                    "password": bundle.passwords[Role.ADMIN].get_secret_value(),
                },
            )
            if signed.status_code != 200:
                raise ValueError("owned_investigation_setup_login_failed")
            headers = {**origin, "X-CSRF-Token": signed.json()["csrf_token"]}
            for project in ("desktop", "mobile"):
                opened = client.post(
                    "/api/v1/incidents",
                    headers=headers,
                    json={
                        "operation_id": str(uuid4()),
                        "title": f"Fictional {project} retirement review",
                        "summary": "Synthetic human-authored investigation content.",
                    },
                )
                if opened.status_code != 200:
                    raise ValueError("owned_retirement_case_required")
                receipt = opened.json()
                closed = client.patch(
                    f"/api/v1/incidents/{receipt['incident_id']}/status",
                    params={"kind": "manual"},
                    headers=headers,
                    json={
                        "operation_id": str(uuid4()),
                        "expected_version": receipt["resulting_version"],
                        "status": "resolved",
                        "rationale": "Completed fictional human review.",
                    },
                )
                if closed.status_code != 200:
                    raise ValueError("owned_retirement_closure_required")
    return ScenarioPreparation(
        events, replayed, completions, result.actions, authorities, tuple(retention_sources)
    )


def prepare_configuration_retention(app: FastAPI, engine: Engine, bundle: SeedBundle) -> None:
    """Give each owned browser viewport its own superseded publications."""
    runtime = _owned_runtime(app, engine)
    now = runtime.clock()
    scope = TenantScope(TENANT_ID)
    actor = resource_id("user:admin")
    with transaction(engine) as session:
        for project, address in (("DESKTOP", "192.0.2.91"), ("MOBILE", "192.0.2.92")):
            device = create_device(
                session,
                scope,
                actor,
                DeviceCreate(
                    asset_tag=f"CFG-{project}",
                    name="Fictional configuration monitor",
                    profile=DeviceProfile.PATIENT_MONITOR,
                ),
                now,
                uuid4(),
            )
            mapping = create_mapping(
                session,
                scope,
                actor,
                MappingCreate.model_validate(
                    {
                        "device_id": device.id,
                        "capture_segment_id": SEGMENT_ID,
                        "address": address,
                        "identity_confidence": IdentityConfidence.HIGH,
                        "rationale": "Original fictional mapping publication",
                    }
                ),
                now,
                uuid4(),
            )
            publish_mapping(
                session,
                scope,
                actor,
                mapping.id,
                MappingPublish.model_validate(
                    {
                        "version": 1,
                        "state": MappingState.ACTIVE,
                        "address": address,
                        "identity_confidence": IdentityConfidence.HIGH,
                        "rationale": "Supersede fictional mapping at the same instant",
                    }
                ),
                now,
                uuid4(),
            )
            for version in (0, 1):
                publish_baseline(
                    session,
                    scope,
                    actor,
                    device.id,
                    SEGMENT_ID,
                    BaselinePublish(
                        expected_version=version,
                        peers=[],
                        services=[],
                        rationale=(
                            "Original fictional baseline publication"
                            if version == 0
                            else "Supersede fictional baseline at the same instant"
                        ),
                    ),
                    now,
                    uuid4(),
                )

    with TestClient(app, base_url="http://127.0.0.1") as client:
        origin = {"Origin": runtime.settings.web_origin}
        login = client.post(
            "/api/v1/auth/login",
            headers=origin,
            json={
                "tenant_slug": TENANT_SLUG,
                "username": "admin",
                "password": bundle.passwords[Role.ADMIN].get_secret_value(),
            },
        )
        login.raise_for_status()
        policy = client.patch(
            "/api/v1/retention-policy",
            headers={**origin, "X-CSRF-Token": login.json()["csrf_token"]},
            json={
                "version": 0,
                "configuration_revision_days": 1,
                "rationale": "Synthetic configuration retention browser fixture",
            },
        )
        policy.raise_for_status()


def prepare_positive_expiry(
    app: FastAPI, engine: Engine, bundle: SeedBundle, lab_time: datetime
) -> None:
    """Leave the owned lab's actual retired network cases ready for evidence approval."""
    runtime = _owned_runtime(app, engine)
    with TestClient(app, base_url="http://127.0.0.1") as client:
        origin = {"Origin": runtime.settings.web_origin}
        credentials = {
            "tenant_slug": TENANT_SLUG,
            "username": "admin",
            "password": bundle.passwords[Role.ADMIN].get_secret_value(),
        }
        login = client.post("/api/v1/auth/login", headers=origin, json=credentials)
        login.raise_for_status()
        headers = {**origin, "X-CSRF-Token": login.json()["csrf_token"]}
        policy = client.patch(
            "/api/v1/retention-policy",
            headers=headers,
            json={
                "version": 0,
                "closed_investigation_days": 1,
                "positive_evidence_days": 1,
                "rationale": "Synthetic evidence expiry browser fixture",
            },
        )
        policy.raise_for_status()
        kind = {"kind": "network"}
        listed = client.get("/api/v1/incidents", params={**kind, "limit": 100})
        listed.raise_for_status()
        cases = listed.json()
        if not cases["items"] or cases["next_cursor"] is not None:
            raise ValueError("owned_positive_expiry_cases_required")
        for case in cases["items"]:
            response = client.patch(
                f"/api/v1/incidents/{case['id']}/status",
                params=kind,
                headers=headers,
                json={
                    "operation_id": str(uuid4()),
                    "expected_version": case["version"],
                    "status": "resolved",
                    "rationale": "Completed fictional human review.",
                },
            )
            response.raise_for_status()
        runtime.clock = lambda: lab_time + timedelta(days=1)
        login = client.post("/api/v1/auth/login", headers=origin, json=credentials)
        login.raise_for_status()
        headers = {**origin, "X-CSRF-Token": login.json()["csrf_token"]}
        for case in cases["items"]:
            path = f"/api/v1/incidents/{case['id']}/retention-expiry"
            preview = client.get(path, params=kind)
            preview.raise_for_status()
            review = preview.json()
            if review["timing"] != "age_reached":
                raise ValueError("owned_positive_expiry_retirement_timing_required")
            retirement = client.post(
                path,
                params=kind,
                headers=headers,
                json={
                    "operation_id": str(uuid4()),
                    "confirm_content_retirement": True,
                    "policy_version": review["policy_version"],
                    "investigation_version": review["investigation_version"],
                    "hold_version": review["hold_version"],
                    "age_basis_at": review["retention_age_basis_at"],
                },
            )
            retirement.raise_for_status()


def prepare_retention(
    app: FastAPI,
    engine: Engine,
    bundle: SeedBundle,
    scenario: ScenarioPreparation,
    heartbeat_time: datetime,
) -> dict[str, dict[str, str]]:
    """Prepare exact failed runs in the already-validated owned browser schema."""
    if len(scenario.retention_sources) != 4:
        raise ValueError("owned_retention_sources_required")
    scope = TenantScope(TENANT_ID)
    runtime = _owned_runtime(app, engine)
    origin = runtime.settings.web_origin
    if origin != "http://127.0.0.1:3100":
        raise ValueError("owned_retention_origin_required")
    cases: dict[str, dict[str, str]] = {}
    with TestClient(app, base_url="http://127.0.0.1") as client:
        _prepare_heartbeat_history(client, engine, bundle, runtime, heartbeat_time)
        login = client.post(
            "/api/v1/auth/login",
            headers={"Origin": origin},
            json={
                "tenant_slug": TENANT_SLUG,
                "username": "admin",
                "password": bundle.passwords[Role.ADMIN].get_secret_value(),
            },
        )
        if login.status_code != 200:
            raise ValueError("owned_retention_signin_failed")
        headers = {"Origin": origin, "X-CSRF-Token": login.json()["csrf_token"]}
        policy = client.patch(
            "/api/v1/retention-policy",
            headers=headers,
            json={
                "version": 0,
                "completed_source_days": 1,
                "rationale": "Synthetic browser retention fixture setup",
            },
        )
        if policy.status_code != 200 or policy.json()["version"] != 1:
            raise ValueError("owned_retention_policy_failed")
        identifiers = iter(scenario.retention_sources)
        for project in ("desktop", "mobile"):
            available, failed = next(identifiers), next(identifiers)
            run_id = uuid4()
            initiated = client.post(
                "/api/v1/retention-runs",
                headers=headers,
                json={
                    "operation_id": str(run_id),
                    "source_session_id": failed,
                    "policy_version": 1,
                },
            )
            if initiated.status_code != 200:
                raise ValueError("owned_retention_approval_failed")
            with transaction(engine) as session:
                row = session.get(RetentionRun, (scope.tenant_id, run_id))
                if row is None or row.source_session_id != UUID(failed):
                    raise ValueError("owned_retention_run_required")
                row.attempts = purge.ATTEMPT_LIMIT
            if purge.run_one(engine, scope, runtime.clock) != "attempts_exhausted":
                raise ValueError("owned_retention_failure_required")
            cases[project] = {"eligible": available, "failed": failed, "run": str(run_id)}
        with transaction(engine) as session:
            viewer = session.scalar(
                select(User)
                .where(
                    User.tenant_id == scope.tenant_id,
                    User.role == Role.VIEWER,
                    User.username == "viewer",
                )
                .order_by(User.id)
                .limit(1)
            )
            if viewer is None:
                raise ValueError("owned_retention_viewer_required")
            expires = runtime.clock() - timedelta(days=2)
            login_time = expires - timedelta(minutes=30)
            session.add_all(
                BrowserSession(
                    tenant_id=scope.tenant_id,
                    user_id=viewer.id,
                    token_hash=secrets.token_hex(32),
                    user_version=viewer.version,
                    created_at=login_time,
                    authenticated_at=login_time,
                    expires_at=expires,
                )
                for _ in range(101)
            )
            current = session.scalar(
                select(SensorCredential)
                .where(
                    SensorCredential.tenant_id == scope.tenant_id,
                    SensorCredential.revoked_at.is_(None),
                )
                .order_by(SensorCredential.id)
                .limit(1)
            )
            if current is None:
                raise ValueError("owned_retention_sensor_required")
            session.add_all(
                SensorCredential(
                    tenant_id=scope.tenant_id,
                    sensor_id=current.sensor_id,
                    token_hash=secrets.token_hex(32),
                    key_id=secrets.token_hex(32),
                    created_at=login_time,
                    created_by_user_id=current.created_by_user_id,
                    revoked_at=expires,
                    revoked_by_user_id=current.created_by_user_id,
                    revocation_reason="Fictional browser retention fixture",
                )
                for _ in range(101)
            )
    return cases


def prepare_identity_approval(
    app: FastAPI,
    engine: Engine,
    bundle: SeedBundle,
    scenario: ScenarioPreparation,
    archive_at: datetime,
) -> dict[str, dict[str, str]]:
    """Create independent archived identities and real completed cleanup for both viewports."""
    runtime = _owned_runtime(app, engine)
    if len(scenario.retention_sources) != 2 or runtime.clock() - archive_at < timedelta(days=1):
        raise ValueError("owned_aged_identity_approval_fixtures_required")
    scope = TenantScope(TENANT_ID)
    actor = resource_id("user:admin")
    cases: dict[str, dict[str, str]] = {}
    with transaction(engine) as session:
        for project, source in zip(("desktop", "mobile"), scenario.retention_sources, strict=True):
            tag = f"IDENTITY-ARCHIVE-{project.upper()}"
            device = create_device(
                session,
                scope,
                actor,
                DeviceCreate(
                    asset_tag=tag,
                    name=f"Fictional archived {project} device",
                    profile=DeviceProfile.OTHER,
                ),
                archive_at,
                uuid4(),
            )
            archive_device(
                session,
                scope,
                actor,
                device.id,
                DeviceArchive(
                    version=device.version, rationale="Synthetic identity approval fixture"
                ),
                archive_at,
                uuid4(),
            )
            cases[project] = {"device": str(device.id), "tag": tag, "source": source}
    with TestClient(app, base_url="http://127.0.0.1") as client:
        origin = {"Origin": runtime.settings.web_origin}
        login = client.post(
            "/api/v1/auth/login",
            headers=origin,
            json={
                "tenant_slug": TENANT_SLUG,
                "username": "admin",
                "password": bundle.passwords[Role.ADMIN].get_secret_value(),
            },
        )
        if login.status_code != 200:
            raise ValueError("owned_identity_approval_signin_failed")
        headers = {**origin, "X-CSRF-Token": login.json()["csrf_token"]}
        policy = client.patch(
            "/api/v1/retention-policy",
            headers=headers,
            json={
                "version": 0,
                "completed_source_days": 1,
                "archived_device_days": 1,
                "completed_source_identity_days": 1,
                "rationale": "Prepare aged fictional identity approval cases",
            },
        )
        if policy.status_code != 200:
            raise ValueError("owned_identity_approval_policy_failed")
        for case in cases.values():
            run_id = str(uuid4())
            run = client.post(
                "/api/v1/retention-runs",
                headers=headers,
                json={
                    "operation_id": run_id,
                    "source_session_id": case["source"],
                    "policy_version": policy.json()["version"],
                },
            )
            if run.status_code != 200:
                raise ValueError("owned_identity_source_cleanup_failed")
            case["run"] = run_id
            for _ in purge.PHASES:
                if purge.run_one(engine, scope, runtime.clock) != "progressed":
                    raise ValueError("owned_identity_source_cleanup_progress_required")
            result = client.get(f"/api/v1/retention-runs/{run_id}")
            if result.status_code != 200 or result.json()["state"] != "done":
                raise ValueError("owned_identity_source_cleanup_completion_required")
    return cases


def _prepare_heartbeat_history(
    client: TestClient, engine: Engine, bundle: SeedBundle, runtime: AuthRuntime, start: datetime
) -> None:
    # Both browser projects need a batch of eligible receipts in the same synthetic tenant.
    clock = runtime.clock
    now = start
    runtime.clock = lambda: now
    try:
        bearer = {"Authorization": "Bearer " + bundle.sensor_token.get_secret_value()}
        for index in range(103):
            now = start + timedelta(seconds=10 * index)
            result = client.post(
                "/api/v1/sensor/heartbeat",
                headers=bearer,
                json={
                    "heartbeat_id": str(uuid4()),
                    "forwarder_version": "1.0",
                    "reported_capture_state": "running",
                    "pending_records": 1,
                },
            )
            if result.status_code != 200 or result.json()["outcome"] != "accepted":
                raise ValueError("owned_heartbeat_fixture_not_accepted")
        state = run_batch(engine, runtime.clock, max_jobs=250)
        if state.status != "idle_supported":
            raise ValueError("owned_heartbeat_fixture_not_drained")
    finally:
        runtime.clock = clock
