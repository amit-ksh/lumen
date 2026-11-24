"""Shared helpers for synthetic DNS enrichment tests (ADR-0047)."""

import json
from datetime import UTC, datetime
from uuid import UUID, uuid4

from mediguard_api.audit.models import AuditEvent
from mediguard_api.baselines.schemas import BaselinePublish
from mediguard_api.baselines.service import publish_baseline
from mediguard_api.db import transaction
from mediguard_api.dns.models import DnsObservation
from mediguard_api.inventory.schemas import DeviceCreate, MappingCreate
from mediguard_api.inventory.service import create_device, create_mapping
from mediguard_api.signals.models import SignalAlert, SignalAlertEvidence
from mediguard_contracts.dns_catalog import reviewed_dns_input
from sqlalchemy import func, select

from tests.integration.auth_support import mutation_headers
from tests.integration.sensor_support import bearer

PATH = "/api/v1/ingest/zeek/dns"
ORIGIN_ADDRESS = "192.0.2.11"
APPROVED = "corp.example.test"
BASE_TS = 1793860200  # 2026-11-05T05:50:00Z, matching the packaged fixtures
CONFIGURED_AT = datetime(2026, 11, 5, 5, 0, tzinfo=UTC)


def row_for(index, query, *, ts=None, orig=ORIGIN_ADDRESS, qtype="A", answers=("203.0.113.9",)):
    ts = ts if ts is not None else BASE_TS + 100 + index
    record = {
        "ts": ts,
        "uid": f"CustomD{index:03d}",
        "id.orig_h": orig,
        "id.resp_h": "198.51.100.53",
        "id.resp_p": 53,
        "proto": "udp",
        "query": query,
        "qtype_name": qtype,
        "rcode_name": "NOERROR",
        "answers": list(answers),
    }
    return {
        "stable_record_key": f"custom-{index:04d}-{uuid4().hex[:8]}",
        "zeek_json": json.dumps(record),
    }


def fixture_rows(fixture_id):
    return [
        {"stable_record_key": key, "zeek_json": raw}
        for key, raw, _ in reviewed_dns_input(fixture_id)[1]
    ]


def body(rows, **overrides):
    return {"batch_id": str(uuid4()), "records": rows, **overrides}


def send(env, payload, token=None):
    return env.auth.client.post(PATH, headers=bearer(env, token), json=payload)


def enable(env, *, workspace=True, sensor=True, sensor_id=None):
    headers = mutation_headers(env.info)
    if workspace:
        response = env.auth.client.patch(
            "/api/v1/dns/settings",
            headers=headers,
            json={"workspace_version": 0, "enabled": True},
        )
        assert response.status_code == 200, response.text
    if sensor:
        response = env.auth.client.patch(
            f"/api/v1/dns/sensors/{sensor_id or env.sensor['id']}",
            headers=headers,
            json={"version": 1, "opted_in": True},
        )
        assert response.status_code == 200, response.text


def configure(
    env,
    *,
    domains=(APPROVED,),
    baseline=True,
    confidence="high",
    duplicate_address=False,
    address=ORIGIN_ADDRESS,
):
    """Historical synthetic device, static mapping and domain baseline, all before the fixtures."""
    with transaction(env.auth.engine) as session:
        scope, admin, segment = env.auth.scope, env.auth.ids["admin"], UUID(env.segment["id"])
        device = create_device(
            session,
            scope,
            admin,
            DeviceCreate(asset_tag="DNS-1", name="Fictional DNS client", profile="patient_monitor"),
            CONFIGURED_AT,
            uuid4(),
        )
        for index in range(2 if duplicate_address else 1):
            holder = (
                device
                if index == 0
                else create_device(
                    session,
                    scope,
                    admin,
                    DeviceCreate(
                        asset_tag="DNS-2", name="Fictional second client", profile="other"
                    ),
                    CONFIGURED_AT,
                    uuid4(),
                )
            )
            create_mapping(
                session,
                scope,
                admin,
                MappingCreate(
                    device_id=holder.id,
                    capture_segment_id=segment,
                    address=address,
                    identity_confidence=confidence,
                    effective_from=CONFIGURED_AT,
                    rationale="Synthetic DNS regression mapping",
                ),
                CONFIGURED_AT,
                uuid4(),
            )
        if baseline:
            publish_baseline(
                session,
                scope,
                admin,
                device.id,
                segment,
                BaselinePublish(
                    expected_version=0,
                    peers=[],
                    services=[],
                    approved_domains=list(domains),
                    rationale="Synthetic DNS regression baseline",
                    effective_from=CONFIGURED_AT,
                ),
                CONFIGURED_AT,
                uuid4(),
            )
        return device.id


def counts(env):
    tenant = env.auth.scope.tenant_id
    with transaction(env.auth.engine) as session:
        return tuple(
            session.scalar(select(func.count()).select_from(model).where(model.tenant_id == tenant))
            for model in (DnsObservation, SignalAlert, SignalAlertEvidence, AuditEvent)
        )
