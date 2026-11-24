"""Shared helpers for synthetic passive identity tests (ADR-0048)."""

import json
from datetime import UTC, datetime
from uuid import UUID, uuid4

from mediguard_api.audit.models import AuditEvent
from mediguard_api.db import transaction
from mediguard_api.identity.models import (
    DeviceHardwareBinding,
    IdentityObservation,
    IdentityRuleEvaluation,
)
from mediguard_api.identity.schemas import BindingCreate
from mediguard_api.identity.service import create_binding
from mediguard_api.inventory.schemas import DeviceCreate, MappingCreate
from mediguard_api.inventory.service import create_device, create_mapping
from mediguard_api.signals.models import SignalAlert, SignalAlertEvidence
from mediguard_contracts.identity_catalog import reviewed_identity_input
from sqlalchemy import func, select

from tests.integration.auth_support import mutation_headers
from tests.integration.sensor_support import bearer, sensor_body

PATH = "/api/v1/ingest/zeek/identity"
BOUND_MAC = "02:00:5e:10:00:01"
STATIC_ADDRESS = "192.0.2.21"
BASE_TS = 1793860200  # 2026-11-05T06:30:00Z, matching the packaged fixtures
CONFIGURED_AT = datetime(2026, 11, 5, 5, 0, tzinfo=UTC)


def row_for(index, kind, mac, ip, *, ts=None, lease=3600, **extra):
    record = {
        "ts": ts if ts is not None else BASE_TS + 100 + index,
        "uid": f"CustomI{index:03d}",
        "kind": kind,
        "mac": mac,
        "ip": ip,
        **({"lease_seconds": lease} if kind == "dhcp_lease" else {}),
        **extra,
    }
    return {
        "stable_record_key": f"custom-{index:04d}-{uuid4().hex[:8]}",
        "zeek_json": json.dumps(record),
    }


def fixture_rows(fixture_id):
    return [
        {"stable_record_key": key, "zeek_json": raw}
        for key, raw, _ in reviewed_identity_input(fixture_id)[1]
    ]


def body(rows, **overrides):
    return {"batch_id": str(uuid4()), "records": rows, **overrides}


def send(env, payload, token=None):
    return env.auth.client.post(PATH, headers=bearer(env, token), json=payload)


def enable(env, *, workspace=True, sensor=True, sensor_id=None):
    headers = mutation_headers(env.info)
    if workspace:
        response = env.auth.client.patch(
            "/api/v1/identity/settings",
            headers=headers,
            json={"workspace_version": 0, "enabled": True},
        )
        assert response.status_code == 200, response.text
    if sensor:
        response = env.auth.client.patch(
            f"/api/v1/identity/sensors/{sensor_id or env.sensor['id']}",
            headers=headers,
            json={"version": 1, "opted_in": True},
        )
        assert response.status_code == 200, response.text


def configure(env, *, bind=True, mac=BOUND_MAC, address=STATIC_ADDRESS, tag="ID-1"):
    """Synthetic device with a static mapping on the sensor's segment, and an approved binding."""
    with transaction(env.auth.engine) as session:
        scope, admin, segment = env.auth.scope, env.auth.ids["admin"], UUID(env.segment["id"])
        device = create_device(
            session,
            scope,
            admin,
            DeviceCreate(
                asset_tag=tag, name="Fictional identity client", profile="patient_monitor"
            ),
            CONFIGURED_AT,
            uuid4(),
        )
        create_mapping(
            session,
            scope,
            admin,
            MappingCreate(
                device_id=device.id,
                capture_segment_id=segment,
                address=address,
                identity_confidence="high",
                effective_from=CONFIGURED_AT,
                rationale="Synthetic identity regression mapping",
            ),
            CONFIGURED_AT,
            uuid4(),
        )
        if bind:
            create_binding(
                session,
                scope,
                admin,
                BindingCreate(
                    device_id=device.id,
                    capture_segment_id=segment,
                    mac=mac,
                    effective_from=CONFIGURED_AT,
                    rationale="Synthetic identity regression binding",
                ),
                CONFIGURED_AT,
                uuid4(),
            )
        return device.id


def second_segment_sensor(env):
    """A second capture segment and fixture sensor in the same tenant."""
    headers = mutation_headers(env.info)
    segment = env.auth.client.post(
        "/api/v1/capture-segments",
        headers=headers,
        json={
            "slug": "sensor-lab-b",
            "name": "Fictional second segment",
            "capture_scope": "Synthetic fixture metadata only; no live capture",
        },
    )
    assert segment.status_code == 201, segment.text
    created = env.auth.client.post(
        "/api/v1/sensors",
        headers=headers,
        json=sensor_body(
            env,
            slug="other-segment",
            capture_segment_id=segment.json()["id"],
            capture_mode="fixture",
        ),
    )
    assert created.status_code == 201, created.text
    return segment.json(), created.json()["sensor"], created.json()["token"]


def counts(env):
    tenant = env.auth.scope.tenant_id
    with transaction(env.auth.engine) as session:
        return tuple(
            session.scalar(select(func.count()).select_from(model).where(model.tenant_id == tenant))
            for model in (
                IdentityObservation,
                IdentityRuleEvaluation,
                SignalAlert,
                SignalAlertEvidence,
                DeviceHardwareBinding,
                AuditEvent,
            )
        )


def evaluations(env):
    with transaction(env.auth.engine) as session:
        rows = session.execute(
            select(
                IdentityObservation.stable_record_key,
                IdentityRuleEvaluation.rule_id,
                IdentityRuleEvaluation.eval_outcome,
                IdentityRuleEvaluation.eval_reason,
            )
            .join(
                IdentityObservation,
                (IdentityObservation.tenant_id == IdentityRuleEvaluation.tenant_id)
                & (IdentityObservation.id == IdentityRuleEvaluation.observation_id),
            )
            .order_by(IdentityObservation.observed_at, IdentityRuleEvaluation.rule_id)
        ).all()
    return [(rule, outcome, reason) for _, rule, outcome, reason in rows]
