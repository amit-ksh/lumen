"""Every browser operation: real PostgreSQL-backed wire JSON vs the generated JS validator."""

import json
import shutil
import subprocess
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest
from mediguard_api.audit.models import AuditHead
from mediguard_api.db import transaction
from mediguard_api.detection.__main__ import run_batch
from mediguard_api.retention import positive_erasure_progress as positive_worker
from mediguard_api.retention.models import RetentionRun
from mediguard_contracts.fixture_catalog import approved_fixtures

from scripts.app_e2e import browser_environment
from tests.conftest import ROOT
from tests.integration.auth_support import mutation_headers, signin
from tests.integration.sensor_support import SensorEnvironment
from tests.integration.test_configuration_retention_approval import (
    intent,
    publish_shadowed_revision,
)
from tests.integration.test_failure_windows import accept, records
from tests.integration.test_failure_windows import drain as window_drain
from tests.integration.test_failure_windows import prepare as window_prepare
from tests.integration.test_ingestion import body as ingest_body
from tests.integration.test_investigation_erasure import ACTION
from tests.integration.test_sensor_gaps import drain as gap_drain
from tests.integration.test_source_completion import complete, ready

pytestmark = pytest.mark.postgres


def test_all_browser_operation_inputs_and_real_responses_match_javascript(inventory_env):
    env = inventory_env
    schema = json.loads((ROOT / "packages/contracts/openapi.json").read_text())
    rows, seen = [], set()
    info = env.info

    def call(method, template, *, path=None, query=None, body=None):
        operation = schema["paths"][template][method.lower()]
        assert operation["x-mediguard-client"]["browser"]
        target, args, kwargs = template, {}, {}
        if path:
            args["path"] = path
            for name, value in path.items():
                target = target.replace("{" + name + "}", value)
        if query:
            args["query"] = query
            kwargs["params"] = query
        if body is not None:
            args["body"] = body
            kwargs["json"] = body
        response = env.auth.client.request(method, target, headers=mutation_headers(info), **kwargs)
        assert response.status_code in {200, 201}, (method, template, response.status_code)
        result = response.json()
        identifier = operation["operationId"]
        rows.extend(
            [
                {"operation": identifier, "phase": "request", "value": args},
                {"operation": identifier, "phase": "response", "value": result},
            ]
        )
        seen.add(identifier)
        return result

    info = call(
        "POST",
        "/api/v1/auth/login",
        body={
            "tenant_slug": "lab-a",
            "username": "admin",
            "password": env.auth.passphrase,
        },
    )
    call("GET", "/api/v1/auth/me")
    info = call("POST", "/api/v1/auth/rotate-session")
    call("GET", "/api/v1/workspace/context")
    call("GET", "/api/v1/settings")
    call(
        "PATCH",
        "/api/v1/settings",
        body={"version": 0, "display_label": "Fictional reviewed wire workspace"},
    )
    saved = call(
        "POST",
        "/api/v1/saved-filters",
        body={
            "name": "Fictional wire events",
            "selection": {"resource": "events", "filters": {"origin_port": 0}},
        },
    )
    filter_path = {"filter_id": saved["id"]}
    call("GET", "/api/v1/saved-filters", query={"resource": "events"})
    call("GET", "/api/v1/saved-filters/{filter_id}", path=filter_path)
    call(
        "PATCH",
        "/api/v1/saved-filters/{filter_id}",
        path=filter_path,
        body={
            "version": 1,
            "name": "Reviewed wire events",
            "selection": {"resource": "events", "filters": {"responder_port": 443}},
        },
    )
    call("DELETE", "/api/v1/saved-filters/{filter_id}", path=filter_path, body={"version": 2})
    for resource in ("alerts", "incidents"):
        item = call(
            "POST",
            "/api/v1/saved-filters",
            body={
                "name": "Fictional wire " + resource,
                "selection": {
                    "resource": resource,
                    "filters": {"kind": "sensor", "severity": "low"},
                },
            },
        )
        call("GET", "/api/v1/saved-filters", query={"resource": resource})
        call(
            "DELETE",
            "/api/v1/saved-filters/{filter_id}",
            path={"filter_id": item["id"]},
            body={"version": 1},
        )
    audit = call("GET", "/api/v1/audit-events", query={"limit": 1})
    call("GET", "/api/v1/audit-events/{event_id}", path={"event_id": audit["items"][0]["id"]})
    call("GET", "/api/v1/audit/verify")
    call("GET", "/api/v1/audit/verify", query={"max_entries": 1})
    user = call(
        "POST",
        "/api/v1/users",
        body={
            "username": "wire-viewer",
            "display_name": "Fictional wire viewer",
            "role": "viewer",
            "password": env.auth.passphrase,
        },
    )
    user_path = {"user_id": user["id"]}
    call("GET", "/api/v1/users", query={"limit": 1})
    call("GET", "/api/v1/users/{user_id}", path=user_path)
    call("PATCH", "/api/v1/users/{user_id}", path=user_path, body={"version": 1, "role": "analyst"})
    call("POST", "/api/v1/users/{user_id}/revoke-sessions", path=user_path)
    segment = call(
        "POST",
        "/api/v1/capture-segments",
        body={
            "slug": "wire-lab",
            "name": "Fictional wire segment",
            "capture_scope": "Synthetic metadata only",
        },
    )
    call("GET", "/api/v1/capture-segments", query={"limit": 1})
    call("GET", "/api/v1/capture-segments/{segment_id}", path={"segment_id": segment["id"]})
    device = call(
        "POST",
        "/api/v1/devices",
        body={
            "asset_tag": "WIRE-01",
            "name": "Fictional wire device",
            "profile": "other",
        },
    )
    device_path = {"device_id": device["id"]}
    call("GET", "/api/v1/devices", query={"limit": 1, "include_archived": False})
    call("GET", "/api/v1/devices/{device_id}", path=device_path)
    device = call(
        "PATCH",
        "/api/v1/devices/{device_id}",
        path=device_path,
        body={"version": 1, "name": "Fictional wire label"},
    )
    mapping = call(
        "POST",
        "/api/v1/device-mappings",
        body={
            "device_id": device["id"],
            "capture_segment_id": segment["id"],
            "address": "192.0.2.99",
            "identity_confidence": "high",
            "effective_from": env.auth.clock().isoformat(),
            "rationale": "Reviewed fictional wire mapping",
        },
    )
    mapping_path = {"mapping_id": mapping["id"]}
    call("GET", "/api/v1/device-mappings", query={"device_id": device["id"], "limit": 1})
    call("GET", "/api/v1/device-mappings/{mapping_id}", path=mapping_path)
    call(
        "GET",
        "/api/v1/device-mappings/{mapping_id}/revisions",
        path=mapping_path,
        query={"limit": 1},
    )
    env.auth.clock.now += timedelta(seconds=1)
    mapping_revision = call(
        "POST",
        "/api/v1/device-mappings/{mapping_id}/revisions",
        path=mapping_path,
        body={
            "version": 1,
            "state": "active",
            "address": "192.0.2.99",
            "identity_confidence": "high",
            "effective_from": env.auth.clock().isoformat(),
            "rationale": "Reviewed fictional wire revision",
        },
    )
    for octet, timing in [(97, {}), (98, {"effective_from": None})]:
        immediate = call(
            "POST",
            "/api/v1/device-mappings",
            body={
                "device_id": device["id"],
                "capture_segment_id": segment["id"],
                "address": f"192.0.2.{octet}",
                "identity_confidence": "medium",
                "rationale": "Reviewed immediate wire mapping",
                **timing,
            },
        )
        immediate_revision = call(
            "POST",
            "/api/v1/device-mappings/{mapping_id}/revisions",
            path={"mapping_id": immediate["id"]},
            body={
                "version": 1,
                "state": "active",
                "address": f"192.0.2.{octet}",
                "identity_confidence": "low",
                "rationale": "Reviewed immediate wire revision",
                **timing,
            },
        )
        assert immediate_revision["effective_from"] == immediate_revision["recorded_at"]
    revision = call(
        "POST",
        "/api/v1/devices/{device_id}/baseline/revisions",
        path=device_path,
        query={"capture_segment_id": segment["id"]},
        body={
            "expected_version": 0,
            "rationale": "Reviewed fictional wire baseline",
            "peers": [{"address": "198.51.100.20"}],
            "services": [{"peer_address": "198.51.100.20", "transport": "tcp", "port": 443}],
        },
    )
    call("GET", "/api/v1/baselines", query={"device_id": device["id"], "limit": 1})
    call(
        "GET",
        "/api/v1/devices/{device_id}/baseline",
        path=device_path,
        query={"capture_segment_id": segment["id"]},
    )
    call(
        "GET",
        "/api/v1/devices/{device_id}/baseline/revisions",
        path=device_path,
        query={"capture_segment_id": segment["id"], "limit": 1},
    )
    call(
        "GET",
        "/api/v1/baselines/{baseline_id}/revisions/{revision_id}",
        path={
            "baseline_id": revision["baseline_id"],
            "revision_id": revision["id"],
        },
    )
    for kind, recorded in (("baseline", revision), ("mapping", mapping_revision)):
        retention = call(
            "GET",
            "/api/v1/retention-configuration-revisions/{kind}/{revision_id}",
            path={"kind": kind, "revision_id": recorded["id"]},
        )
        assert retention["revision_id"] == recorded["id"] and retention["kind"] == kind
        assert retention["timing"]["status"] == "policy_disabled"
        assert retention["timing"]["review_sha256"] is None
    approval_revision = publish_shadowed_revision(
        env.auth, UUID(device["id"]), UUID(segment["id"]), "mapping"
    )
    issued = call(
        "POST",
        "/api/v1/sensors",
        body={
            "slug": "wire-sensor",
            "name": "Fictional wire sensor",
            "capture_segment_id": segment["id"],
            "capture_mode": "fixture",
            "sensor_interface": "fixture-jsonl",
        },
    )
    sensor_path = {"sensor_id": issued["sensor"]["id"]}
    descriptor = approved_fixtures()[0]
    machine_headers = {"Authorization": "Bearer " + issued["token"]}
    source = env.auth.client.post(
        "/api/v1/sensor/source-sessions",
        headers=machine_headers,
        json={
            "mode": "fixture",
            "fixture_id": descriptor.fixture_id,
            "manifest_sha256": descriptor.manifest_sha256,
            "content_sha256": descriptor.content_sha256,
        },
    )
    assert source.status_code == 200
    ingested = env.auth.client.post(
        "/api/v1/ingest/zeek/connections",
        headers=machine_headers,
        json=ingest_body(source.json()["source"]),
    )
    assert ingested.status_code == 200 and ingested.json()["accepted_count"] == 1
    event_page = call("GET", "/api/v1/events", query={"limit": 1})
    call("GET", "/api/v1/events/{event_id}", path={"event_id": event_page["items"][0]["id"]})
    exported = call(
        "POST",
        "/api/v1/exports",
        body={
            "resource": "events",
            "records": [{"kind": "event", "id": event_page["items"][0]["id"]}],
        },
    )
    export_audit = call(
        "GET",
        "/api/v1/audit-events",
        query={"action": "export.prepared", "resource_id": exported["export_id"]},
    )
    call(
        "GET", "/api/v1/audit-events/{event_id}", path={"event_id": export_audit["items"][0]["id"]}
    )
    wire_sensor = SensorEnvironment(env.auth, info, segment, issued["sensor"], issued["token"])
    failure_source = window_prepare(wire_sensor)
    accept(wire_sensor, failure_source, records("failures"))
    assert complete(wire_sensor, failure_source).status_code == 200
    window_drain(wire_sensor)
    env.auth.clock.now += timedelta(seconds=181)
    gap_drain(wire_sensor)
    alert_page = call("GET", "/api/v1/alerts", query={"limit": 100})
    assert {item["kind"] for item in alert_page["items"]} == {"network", "sensor"}
    alert = next(item for item in alert_page["items"] if item["rule_id"] == "NET-003")
    alert_path = {"alert_id": alert["id"]}
    call("GET", "/api/v1/alerts/{alert_id}", path=alert_path, query={"kind": "network"})
    call(
        "GET",
        "/api/v1/alerts/{alert_id}/evidence",
        path=alert_path,
        query={"kind": "network", "limit": 1},
    )
    snapshots = call(
        "GET",
        "/api/v1/alerts/{alert_id}/failure-snapshots",
        path=alert_path,
        query={"kind": "network", "limit": 1},
    )
    assert snapshots["applicable"] and len(snapshots["items"][0]["witnesses"]) == 5
    incident_page = call("GET", "/api/v1/incidents", query={"limit": 100})
    assert {item["kind"] for item in incident_page["items"]} == {"network", "sensor"}
    incident = next(item for item in incident_page["items"] if item["kind"] == "network")
    incident_path = {"incident_id": incident["id"]}
    call("GET", "/api/v1/incidents/{incident_id}", path=incident_path, query={"kind": "network"})
    call(
        "GET",
        "/api/v1/incidents/{incident_id}/alerts",
        path=incident_path,
        query={"kind": "network"},
    )
    bundle = call(
        "GET",
        "/api/v1/incidents/{incident_id}/evidence-bundle",
        path=incident_path,
        query={"kind": "network"},
    )
    assert bundle["minimized_evidence"]["windows"]
    assert bundle["local_references"]
    assistance = call(
        "POST",
        "/api/v1/incidents/{incident_id}/assistance",
        path=incident_path,
        query={"kind": "network"},
    )
    assert assistance["analysis"]["mode"] == "deterministic"
    assert assistance["analysis"]["reason"] == "disabled"
    assert assistance["bundle"]["facts_sha256"] == assistance["analysis"]["facts_sha256"]
    manual = call(
        "POST",
        "/api/v1/incidents",
        body={
            "operation_id": str(uuid4()),
            "title": "Synthetic human wire case",
            "summary": "Human review of bounded synthetic network and sensor evidence.",
        },
    )
    manual_path = {"incident_id": manual["incident_id"]}
    call(
        "POST",
        "/api/v1/exports",
        body={
            "resource": "incidents",
            "records": [{"kind": "manual", "id": manual["incident_id"]}],
        },
    )
    version = manual["resulting_version"]
    call(
        "POST",
        "/api/v1/incidents/{incident_id}/alerts",
        path=manual_path,
        query={"kind": "manual"},
        body={
            "operation_id": str(uuid4()),
            "expected_version": version,
            "alert_kind": "network",
            "alert_id": alert["id"],
            "rationale": "Human links synthetic network evidence",
        },
    )
    version += 1
    call(
        "POST",
        "/api/v1/incidents/{incident_id}/notes",
        path=manual_path,
        query={"kind": "manual"},
        body={
            "operation_id": str(uuid4()),
            "expected_version": version,
            "body": "Synthetic human note; verify original evidence.",
        },
    )
    version += 1
    plain_notes = call(
        "GET",
        "/api/v1/incidents/{incident_id}/notes",
        path=manual_path,
        query={"kind": "manual", "limit": 2},
    )
    assert plain_notes["items"][0]["body_format"] == "plain_text"
    call(
        "POST",
        "/api/v1/incidents/{incident_id}/notes",
        path=manual_path,
        query={"kind": "manual"},
        body={
            "operation_id": str(uuid4()),
            "expected_version": version,
            "body": "**Synthetic** human annotation; inspect original evidence.",
            "body_format": "markdown",
        },
    )
    version += 1
    formatted_notes = call(
        "GET",
        "/api/v1/incidents/{incident_id}/notes",
        path=manual_path,
        query={"kind": "manual", "limit": 2},
    )
    assert {note["body_format"] for note in formatted_notes["items"]} == {"plain_text", "markdown"}
    people = call("GET", "/api/v1/investigation-assignees", query={"limit": 100})
    call(
        "PATCH",
        "/api/v1/incidents/{incident_id}/assignment",
        path=manual_path,
        query={"kind": "manual"},
        body={
            "operation_id": str(uuid4()),
            "expected_version": version,
            "assigned_user_id": people["items"][0]["id"],
            "rationale": "Human assigns synthetic review work",
        },
    )
    version += 1
    call(
        "PATCH",
        "/api/v1/incidents/{incident_id}/status",
        path=manual_path,
        query={"kind": "manual"},
        body={
            "operation_id": str(uuid4()),
            "expected_version": version,
            "status": "resolved",
            "rationale": "Human synthetic review is complete",
        },
    )
    version += 1
    call(
        "POST",
        "/api/v1/incidents/{incident_id}/reopen",
        path=manual_path,
        query={"kind": "manual"},
        body={
            "operation_id": str(uuid4()),
            "expected_version": version,
            "rationale": "Human explicitly reopens synthetic review",
        },
    )
    call(
        "GET",
        "/api/v1/incidents/{incident_id}/notes",
        path=manual_path,
        query={"kind": "manual", "limit": 1},
    )
    call(
        "GET",
        "/api/v1/incidents/{incident_id}/history",
        path=manual_path,
        query={"kind": "manual", "limit": 1},
    )
    call(
        "GET",
        "/api/v1/incidents/{incident_id}/assignment",
        path=manual_path,
        query={"kind": "manual"},
    )
    call("GET", "/api/v1/incidents/{incident_id}", path=manual_path, query={"kind": "manual"})
    call("GET", "/api/v1/incidents", query={"kind": "manual", "limit": 100})
    call(
        "GET", "/api/v1/incidents/{incident_id}/alerts", path=manual_path, query={"kind": "manual"}
    )
    summary = call("GET", "/api/v1/dashboard/summary")
    assert int(summary["events"]["retained"]) >= 6
    peers = call(
        "GET",
        "/api/v1/devices/{device_id}/peers",
        path={"device_id": alert["device_id"]},
        query={"limit": 100},
    )
    assert peers["items"]
    related = call(
        "GET",
        "/api/v1/alerts/{alert_id}/incidents",
        path=alert_path,
        query={"kind": "network", "limit": 100},
    )
    assert {item["kind"] for item in related["items"]} == {"network", "manual"}
    selected = call(
        "GET",
        "/api/v1/events",
        query={
            "device_id": alert["device_id"],
            "responder_port": peers["items"][0]["responder_port"],
        },
    )
    assert selected["items"]
    retained = ready(wire_sensor, simulation_run_id=str(uuid4()))
    assert complete(wire_sensor, retained).status_code == 200
    assert window_drain(wire_sensor)
    call("GET", "/api/v1/sensors", query={"limit": 1})
    call("GET", "/api/v1/sensors/{sensor_id}", path=sensor_path)
    sensor = call(
        "PATCH",
        "/api/v1/sensors/{sensor_id}",
        path=sensor_path,
        body={"version": 1, "name": "Fictional wire renamed"},
    )
    rotated = call(
        "POST",
        "/api/v1/sensors/{sensor_id}/rotate-token",
        path=sensor_path,
        body={"version": sensor["version"], "rationale": "Fictional wire rotation"},
    )
    call(
        "POST",
        "/api/v1/sensors/{sensor_id}/revoke-token",
        path=sensor_path,
        body={"version": rotated["sensor"]["version"], "rationale": "Fictional wire revocation"},
    )
    call(
        "POST",
        "/api/v1/devices/{device_id}/archive",
        path=device_path,
        body={"version": device["version"], "rationale": "Fictional wire inventory archive"},
    )
    call(
        "POST",
        "/api/v1/saved-filters",
        body={
            "name": "Fictional filter retained for expiry",
            "selection": {"resource": "alerts", "filters": {"kind": "sensor"}},
        },
    )
    typed_case = {"kind": "manual"}
    hold_template = "/api/v1/incidents/{incident_id}/retention-hold"
    active_case = call("GET", hold_template, path=manual_path, query=typed_case)
    for hold_version, held in enumerate((True, False)):
        hold = call(
            "PATCH",
            hold_template,
            path=manual_path,
            query=typed_case,
            body={
                "operation_id": str(uuid4()),
                "expected_investigation_version": active_case["investigation_version"],
                "expected_hold_version": hold_version,
                "held": held,
            },
        )
        receipt = call(
            "GET",
            "/api/v1/incidents/{incident_id}/retention-hold/operations/{operation_id}",
            path={**manual_path, "operation_id": hold["operation_id"]},
            query=typed_case,
        )
        assert receipt == hold
    call(
        "PATCH",
        "/api/v1/incidents/{incident_id}/status",
        path=manual_path,
        query=typed_case,
        body={
            "operation_id": str(uuid4()),
            "expected_version": active_case["investigation_version"],
            "status": "resolved",
            "rationale": "Human closes the reviewed synthetic case",
        },
    )
    call(
        "PATCH",
        "/api/v1/incidents/{incident_id}/status",
        path=incident_path,
        query={"kind": "network"},
        body={
            "operation_id": str(uuid4()),
            "expected_version": incident["version"],
            "status": "resolved",
            "rationale": "Human closes the synthetic detector case",
        },
    )
    isolated = call(
        "POST",
        "/api/v1/devices",
        body={
            "asset_tag": "DEV-WIRE-RET",
            "name": "Fictional retention device",
            "profile": "patient_monitor",
        },
    )
    call(
        "POST",
        "/api/v1/devices/{device_id}/archive",
        path={"device_id": isolated["id"]},
        body={"version": 1, "rationale": "Archive isolated fictional retention device"},
    )
    env.auth.clock.now += timedelta(days=30)
    info = signin(env.auth)
    assert call("GET", "/api/v1/retention-policy")["version"] == 0
    policy = call(
        "PATCH",
        "/api/v1/retention-policy",
        body={
            "version": 0,
            "completed_source_days": 30,
            "expired_session_days": 1,
            "revoked_credential_days": 1,
            "heartbeat_diagnostics_days": 1,
            "closed_investigation_days": 1,
            "positive_evidence_days": 7,
            "configuration_revision_days": 14,
            "archived_device_days": 30,
            "completed_source_identity_days": 45,
            "rationale": "Reviewed synthetic wire retention",
        },
    )
    call("GET", "/api/v1/retention-candidates", query={"limit": 2})
    for kind, identifier in (("device", env.device["id"]), ("source", retained["id"])):
        review = call(
            "GET",
            "/api/v1/retention-identities/{kind}/{identity_id}",
            path={"kind": kind, "identity_id": identifier},
        )
        assert review["kind"] == kind and review["identity_id"] == identifier
        assert "audit_history" in review["retained_dependencies"]
        assert review["timing"]["retention_days"] == (30 if kind == "device" else 45)
        if kind == "source":
            assert review["binding"]["status"] == "bound"
            assert len(review["binding"]["review_sha256"]) == 64
        else:
            assert review["binding"] == {"status": "awaiting_timing", "review_sha256": None}
    identity_path = {"kind": "device", "identity_id": isolated["id"]}
    isolated_review = call(
        "GET",
        "/api/v1/retention-identities/{kind}/{identity_id}",
        path=identity_path,
    )
    assert isolated_review["timing"]["status"] == "age_reached"
    identity_approval = call(
        "POST",
        "/api/v1/retention-identities/{kind}/{identity_id}/approval",
        path=identity_path,
        body={
            "operation_id": str(uuid4()),
            "confirm_approval": True,
            "policy_version": policy["version"],
            "review_sha256": isolated_review["binding"]["review_sha256"],
        },
    )
    assert (
        call(
            "GET",
            "/api/v1/retention-identity-approvals/{operation_id}",
            path={"operation_id": identity_approval["id"]},
        )
        == identity_approval
    )
    identity_plan = call(
        "GET",
        "/api/v1/retention-identity-approvals/{operation_id}/erasure",
        path={"operation_id": identity_approval["id"]},
    )
    assert identity_plan["approval_id"] == identity_approval["id"]
    assert identity_plan["review_sha256"] == identity_approval["review_sha256"]
    assert identity_plan["execution_available"] is True
    identity_audit = call(
        "GET",
        "/api/v1/audit-events",
        query={
            "action": "retention.identity_approved",
            "resource_id": identity_approval["id"],
        },
    )
    assert len(identity_audit["items"][0]["metadata"]["identity_approval_sha256"]) == 64
    erased_path = {"device_id": isolated["id"]}
    original_device = call("GET", "/api/v1/devices/{device_id}", path=erased_path)
    erasure = call(
        "POST",
        "/api/v1/retention-identity-approvals/{operation_id}/erasure",
        path={"operation_id": identity_approval["id"]},
        body={
            "confirm_erasure": True,
            "operation_id": str(uuid4()),
            "plan_sha256": identity_plan["plan_sha256"],
        },
    )
    assert erasure["device_id"] == original_device["id"]
    assert erasure["archived_at"] == original_device["archived_at"]
    erased_id = erasure["id"]
    assert (
        call(
            "GET",
            "/api/v1/retention-device-erasures/{operation_id}",
            path={"operation_id": erased_id},
        )
        == erasure
    )
    erased_header = call("GET", "/api/v1/devices/{device_id}", path=erased_path)
    assert erased_header["state"] == "erased" and erased_header["erasure_id"] == str(erased_id)
    assert "name" not in erased_header and "asset_tag" not in erased_header
    mixed_inventory = call("GET", "/api/v1/devices", query={"include_archived": True})
    assert erased_header in mixed_inventory["items"]
    assert any("asset_tag" in item for item in mixed_inventory["items"])
    erased_review = call(
        "GET", "/api/v1/retention-identities/{kind}/{identity_id}", path=identity_path
    )
    assert erased_review["binding"] == {"status": "erased", "review_sha256": None}
    erased_audit = call(
        "GET",
        "/api/v1/audit-events",
        query={"action": "retention.device_content_erased", "resource_id": str(erased_id)},
    )
    assert len(erased_audit["items"][0]["metadata"]["device_erasure_sha256"]) == 64
    eligibility = call(
        "GET", "/api/v1/retention-candidates/{source_id}", path={"source_id": retained["id"]}
    )
    assert eligibility["reason"] == "eligible"
    dependencies = call(
        "GET",
        "/api/v1/retention-candidates/{source_id}/positive-evidence",
        path={"source_id": retained["id"]},
    )
    assert dependencies["alert_count"] == 0 and dependencies["unfinalized_source_count"] == 0
    assert dependencies["timing"]["status"] == "no_positive_evidence"
    assert policy["positive_evidence_days"] == 7 and policy["configuration_revision_days"] == 14
    approval_path = {"kind": "mapping", "revision_id": str(approval_revision)}
    approval_review = call(
        "GET", "/api/v1/retention-configuration-revisions/{kind}/{revision_id}", path=approval_path
    )
    assert approval_review["timing"]["status"] == "age_reached"
    configuration_approval = call(
        "POST",
        "/api/v1/retention-configuration-revisions/{kind}/{revision_id}/approval",
        path=approval_path,
        body=intent(approval_review["timing"]),
    )
    assert (
        call(
            "GET",
            "/api/v1/retention-configuration-approvals/{operation_id}",
            path={"operation_id": configuration_approval["id"]},
        )
        == configuration_approval
    )
    configuration_erasure = call(
        "GET",
        "/api/v1/retention-configuration-approvals/{operation_id}/erasure",
        path={"operation_id": configuration_approval["id"]},
    )
    assert configuration_erasure["approval_id"] == configuration_approval["id"]
    assert configuration_erasure["kind"] == "mapping"
    assert configuration_erasure["selection_window"] is None
    assert configuration_erasure["peer_rows"] == configuration_erasure["service_rows"] == 0
    assert len(configuration_erasure["plan_sha256"]) == 64
    discovered = call(
        "GET", "/api/v1/retention-configuration-revisions/{kind}/{revision_id}", path=approval_path
    )
    assert discovered["latest_approval_id"] == configuration_approval["id"]
    assert discovered["matching_approval_id"] == configuration_approval["id"]
    approval_audit = call(
        "GET",
        "/api/v1/audit-events",
        query={
            "action": "retention.configuration_revision_approved",
            "resource_type": "configuration_retention_approval",
            "resource_id": configuration_approval["id"],
        },
    )
    assert len(approval_audit["items"]) == 1
    assert len(approval_audit["items"][0]["metadata"]["configuration_approval_sha256"]) == 64
    record = approval_audit["items"][0]
    assert call("GET", "/api/v1/audit-events/{event_id}", path={"event_id": record["id"]}) == record
    erasure = call(
        "POST",
        "/api/v1/retention-configuration-approvals/{operation_id}/erasure",
        path={"operation_id": configuration_approval["id"]},
        body={
            "operation_id": str(uuid4()),
            "confirm_erasure": True,
            "plan_sha256": configuration_erasure["plan_sha256"],
        },
    )
    assert erasure["revision_id"] == str(approval_revision)
    history = call(
        "GET",
        "/api/v1/device-mappings/{mapping_id}/revisions",
        path={"mapping_id": erasure["parent_id"]},
    )
    assert history["items"][0]["erasure_id"] == erasure["id"]
    assert "address" not in history["items"][0] and history["items"][1]["version"] == 2
    assert (
        call(
            "GET",
            "/api/v1/retention-configuration-erasures/{operation_id}",
            path={"operation_id": erasure["id"]},
        )
        == erasure
    )
    erasure_audit = call(
        "GET",
        "/api/v1/audit-events",
        query={
            "action": "retention.configuration_revision_erased",
            "resource_type": "configuration_revision_erasure",
            "resource_id": erasure["id"],
        },
    )["items"]
    assert len(erasure_audit) == 1
    assert len(erasure_audit[0]["metadata"]["configuration_erasure_sha256"]) == 64
    assert (
        call("GET", "/api/v1/audit-events/{event_id}", path={"event_id": erasure_audit[0]["id"]})
        == erasure_audit[0]
    )
    run = call(
        "POST",
        "/api/v1/retention-runs",
        body={
            "operation_id": str(uuid4()),
            "source_session_id": retained["id"],
            "policy_version": policy["version"],
        },
    )
    with transaction(env.auth.engine) as db_session:
        row = db_session.get(RetentionRun, (env.auth.scope.tenant_id, UUID(run["id"])))
        row.attempts = 10
    assert run_batch(env.auth.engine, env.auth.clock, max_jobs=1, queue_offset=4).failed == 1
    run_path = {"run_id": run["id"]}
    failed = call("GET", "/api/v1/retention-runs/{run_id}", path=run_path)
    assert failed["state"] == "failed"
    retry = call(
        "POST",
        "/api/v1/retention-runs/{run_id}/retry",
        path=run_path,
        body={"expected_version": failed["version"]},
    )
    assert retry["state"] == "pending"
    for preview_path, runs_path in (
        ("/api/v1/retention-sessions", "/api/v1/retention-session-runs"),
        ("/api/v1/retention-credentials", "/api/v1/retention-credential-runs"),
        ("/api/v1/retention-heartbeats", "/api/v1/retention-heartbeat-runs"),
    ):
        review = call("GET", preview_path)
        assert review["policy_version"] == policy["version"]
        receipt = call(
            "POST",
            runs_path,
            body={"operation_id": str(uuid4()), "policy_version": policy["version"]},
        )
        assert call("GET", runs_path + "/{run_id}", path={"run_id": receipt["id"]}) == receipt

    filter_policy = call("GET", "/api/v1/saved-filters/retention")
    filter_policy = call(
        "PATCH",
        "/api/v1/saved-filters/retention",
        body={"version": filter_policy["version"], "retention_days": 1},
    )
    filter_preview = call("GET", "/api/v1/saved-filters/retention/preview")
    assert filter_preview["eligible_in_next_batch"] == 1
    filter_receipt = call(
        "POST",
        "/api/v1/saved-filters/retention/runs",
        body={"operation_id": str(uuid4()), "policy_version": filter_policy["version"]},
    )
    assert filter_receipt["filters_removed"] == 1
    assert (
        call(
            "GET",
            "/api/v1/saved-filters/retention/runs/{run_id}",
            path={"run_id": filter_receipt["id"]},
        )
        == filter_receipt
    )

    expiry = call(
        "GET",
        "/api/v1/incidents/{incident_id}/retention-expiry",
        path=manual_path,
        query=typed_case,
    )
    assert expiry["timing"] == "age_reached"
    expiry_template = "/api/v1/incidents/{incident_id}/retention-expiry"
    erasure = call(
        "POST",
        expiry_template,
        path=manual_path,
        query=typed_case,
        body={
            "operation_id": str(uuid4()),
            "confirm_content_retirement": True,
            "policy_version": expiry["policy_version"],
            "investigation_version": expiry["investigation_version"],
            "hold_version": expiry["hold_version"],
            "age_basis_at": expiry["retention_age_basis_at"],
        },
    )
    receipt = call(
        "GET",
        expiry_template + "/operations/{operation_id}",
        path={**manual_path, "operation_id": erasure["operation_id"]},
        query=typed_case,
    )
    assert receipt == erasure
    audit = call("GET", "/api/v1/audit-events", query={"action": ACTION})["items"]
    assert len(audit) == 1 and audit[0]["resource_id"] == erasure["operation_id"]
    event = call("GET", "/api/v1/audit-events/{event_id}", path={"event_id": audit[0]["id"]})
    assert event == audit[0]

    network_type = {"kind": "network"}
    network_expiry = call("GET", expiry_template, path=incident_path, query=network_type)
    assert network_expiry["timing"] == "age_reached"
    call(
        "POST",
        expiry_template,
        path=incident_path,
        query=network_type,
        body={
            "operation_id": str(uuid4()),
            "confirm_content_retirement": True,
            "policy_version": network_expiry["policy_version"],
            "investigation_version": network_expiry["investigation_version"],
            "hold_version": network_expiry["hold_version"],
            "age_basis_at": network_expiry["retention_age_basis_at"],
        },
    )
    env.auth.clock.now += timedelta(days=7)
    info = signin(env.auth)
    positive_path = {"source_id": failure_source["id"]}
    positive_template = "/api/v1/retention-candidates/{source_id}/positive-evidence"
    positive = call("GET", positive_template, path=positive_path)["timing"]
    assert positive["status"] == "age_reached"
    positive_receipt = call(
        "POST",
        positive_template + "/expiry",
        path=positive_path,
        body={
            "confirm_expiry": True,
            "operation_id": str(uuid4()),
            "policy_version": positive["policy_version"],
            "component_sha256": positive["component_sha256"],
        },
    )
    assert (
        call(
            "GET",
            "/api/v1/retention-positive-expiries/{operation_id}",
            path={"operation_id": positive_receipt["id"]},
        )
        == positive_receipt
    )
    assert (
        call("GET", "/api/v1/retention-candidates/{source_id}", path=positive_path)[
            "positive_expiry_id"
        ]
        == positive_receipt["id"]
    )

    erasure_route = "/api/v1/retention-positive-expiries/{expiry_id}/erasure"
    expiry_path = {"expiry_id": positive_receipt["id"]}
    plan = call("GET", erasure_route, path=expiry_path)
    assert plan["status"] == "review_ready"
    erasure = call(
        "POST",
        erasure_route,
        path=expiry_path,
        body={
            "operation_id": str(uuid4()),
            "plan_sha256": plan["plan_sha256"],
            "confirm_erasure": True,
        },
    )
    queued = call("GET", erasure_route, path=expiry_path)
    assert queued["status"] == "authorized" and queued["step"] == 0
    erasure_events = call(
        "GET",
        "/api/v1/audit-events",
        query={
            "action": "retention.positive_evidence_erasure_authorized",
            "resource_type": "positive_evidence_erasure",
            "resource_id": erasure["id"],
        },
    )["items"]
    assert len(erasure_events) == 1
    erasure_event = erasure_events[0]
    assert set(erasure_event["metadata"]) == {
        "outcome",
        "fields_changed",
        "reason_code",
        "positive_evidence_erasure_sha256",
    }
    assert (
        call("GET", "/api/v1/audit-events/{event_id}", path={"event_id": erasure_event["id"]})
        == erasure_event
    )

    with transaction(env.auth.engine) as db_session:
        progress = positive_worker.advance(
            db_session, env.auth.scope, UUID(erasure["id"]), expected_step=0
        )
    active = call("GET", erasure_route, path=expiry_path)
    assert active["status"] == "deleting" and active["step"] == progress.step == 1
    chunks = call(
        "GET",
        "/api/v1/audit-events",
        query={
            "action": "retention.positive_erasure_chunk",
            "resource_type": "positive_erasure_chunk",
            "resource_id": erasure["id"],
        },
    )["items"]
    assert len(chunks) == 1 and chunks[0]["actor_type"] == "system"
    assert chunks[0]["actor_id"] is None
    assert set(chunks[0]["metadata"]) == set(erasure_event["metadata"])
    assert (
        call("GET", "/api/v1/audit-events/{event_id}", path={"event_id": chunks[0]["id"]})
        == chunks[0]
    )

    env.auth.clock.now = max(env.auth.clock.now, datetime.now(UTC) + timedelta(days=2))
    info = signin(env.auth)
    preview_route = "/api/v1/audit/epoch-preview"
    preview = call("GET", preview_route, query={"retention_days": 1})
    assert preview["verification"]["status"] == "verified"
    assert preview["first_ineligible_sequence"] is None
    assert preview["seal_execution_available"] is True
    assert preview["prefix"]["through_sequence"] == preview["verification"]["head_sequence"]
    dependencies = preview["prefix"]["dependencies"]
    assert dependencies["investigation_history"] > 0
    for name in (
        "identity_retention_approvals",
        "device_erasures",
        "configuration_retention_approvals",
        "configuration_erasures",
        "positive_evidence_expiries",
        "positive_evidence_erasure_runs",
        "positive_erasure_chunks",
    ):
        assert dependencies[name] == 1, name
    limited = call("GET", preview_route, query={"retention_days": 1, "max_entries": 1})
    assert limited["verification"]["status"] == "incomplete" and limited["prefix"] is None
    assert limited["seal_execution_available"] is False

    sealed = call(
        "POST",
        "/api/v1/audit/epoch-seals",
        body={
            "operation_id": str(uuid4()),
            "retention_days": 1,
            "plan_sha256": preview["seal_plan_sha256"],
            "confirm_seal": True,
        },
    )
    assert sealed["dependency_sha256"] == preview["prefix"]["dependency_sha256"]
    assert sealed["head_sequence"] == preview["verification"]["head_sequence"]
    assert (
        call("GET", "/api/v1/audit/epoch-seals/{operation_id}", path={"operation_id": sealed["id"]})
        == sealed
    )
    seal_audit = call(
        "GET", "/api/v1/audit-events/{event_id}", path={"event_id": sealed["audit_id"]}
    )
    assert seal_audit["action"] == "retention.audit_epoch_sealed"
    assert len(seal_audit["metadata"]["audit_epoch_seal_sha256"]) == 64

    # Real owned-schema corruption also exercises the third strict response variant.
    with transaction(env.auth.engine) as db_session:
        head = db_session.get(AuditHead, env.auth.scope.tenant_id)
        head.last_hash = "f" * 64
    invalid = call("GET", "/api/v1/audit/verify")
    assert invalid["status"] == "invalid" and invalid["failure_code"] == "head_mismatch"
    invalid_epoch = call("GET", preview_route, query={"retention_days": 1})
    assert invalid_epoch["verification"] == invalid and invalid_epoch["prefix"] is None
    call("POST", "/api/v1/auth/logout")
    expected = {
        op["operationId"]
        for entry in schema["paths"].values()
        for op in entry.values()
        if op["x-mediguard-client"]["browser"]
    }
    assert seen == expected
    executable = shutil.which("pnpm")
    assert executable is not None, "Locked Node/pnpm contract tools are required for test-db"
    result = subprocess.run(
        [executable, "exec", "node", "tests/client/validate-wire.mjs"],
        cwd=ROOT,
        input=json.dumps(rows),
        text=True,
        capture_output=True,
        check=False,
        timeout=30,
        env=browser_environment(),
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == f"wire_contracts_validated: {len(rows)}"
