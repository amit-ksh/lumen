"""Reviewed fixture/worker preparation for owned disposable application tests only."""

import re
import secrets
from dataclasses import dataclass
from importlib.resources import files
from typing import cast
from uuid import uuid4

from fastapi import FastAPI
from fastapi.testclient import TestClient
from mediguard_api.audit.service import AuditActor
from mediguard_api.auth.dependencies import AuthRuntime
from mediguard_api.auth.models import Role
from mediguard_api.auth.service import provision_user
from mediguard_api.db import transaction
from mediguard_api.demo.bundle import TENANT_ID, SeedBundle
from mediguard_api.detection.__main__ import run_batch
from mediguard_api.tenancy.repository import TenantScope
from mediguard_contracts.fixture_catalog import MAX_FIXTURE_BYTES, reviewed_input
from pydantic import SecretStr
from sqlalchemy import text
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


def prepare(app: FastAPI, engine: Engine, bundle: SeedBundle) -> ScenarioPreparation:
    """Actual machine API admission/replay/completion and actual fenced rule work."""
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
    events = replayed = completions = 0
    with TestClient(app, base_url="http://127.0.0.1") as client:
        headers = {"Authorization": "Bearer " + bundle.sensor_token.get_secret_value()}
        for name in ("failures", "peer-edges"):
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
            registered = client.post(
                "/api/v1/sensor/source-sessions",
                headers=headers,
                json={
                    "mode": "fixture",
                    "fixture_id": descriptor.fixture_id,
                    "manifest_sha256": descriptor.manifest_sha256,
                    "content_sha256": descriptor.content_sha256,
                },
            )
            if registered.status_code != 200:
                raise ValueError("application_scenario_registration_failed")
            identifier = registered.json()["source"]["id"]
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
            authority = BrowserAuthority(
                username="e2e-authority-" + project,
                password=SecretStr(secrets.token_urlsafe(32)),
            )
            provision_user(
                session,
                TenantScope(TENANT_ID),
                actor=AuditActor(actor_type="system"),
                user_id=uuid4(),
                username=authority.username,
                display_name="Fictional browser setup " + project,
                password_hash=runtime.passwords.hash(authority.password.get_secret_value()),
                role=Role.ADMIN,
                request_id=uuid4(),
            )
            authorities[project] = authority
    return ScenarioPreparation(events, replayed, completions, result.actions, authorities)
