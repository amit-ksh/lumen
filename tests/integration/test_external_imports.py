"""Synthetic CMMS, NAC and LLDP file imports (F11). Local lab only; external gate open."""

import csv
import hashlib
import io
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from alembic import command
from mediguard_api.db import MIGRATION_HEAD, transaction
from mediguard_api.identity.models import DeviceHardwareBinding, IdentityObservation
from mediguard_api.imports.models import BindingSuggestion, ExternalAssetAttribute, ImportBatch
from mediguard_api.inventory.resolver import bound_revision
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError

from tests.conftest import migration_config
from tests.integration.auth_support import mutation_headers
from tests.integration.identity_support import (
    BASE_TS,
    BOUND_MAC,
    body,
    enable,
    row_for,
    send,
)
from tests.integration.import_support import (
    IMPORTS,
    SUGGESTIONS,
    apply,
    as_user,
    cmms,
    device_attributes,
    device_with_tag,
    lldp,
    nac,
    table_count,
    upload,
)

pytestmark = pytest.mark.postgres
NEW_MAC = "02:00:5e:20:00:07"


def current(env, device):
    items = device_attributes(env, device).json()["items"]
    return {(i["attribute"], i["qualifier"]): i for i in items if i["effective_until"] is None}


# ------------------------------------------------------------------ CMMS flow, diff, apply


def test_cmms_dry_run_applies_nothing_then_apply_writes_effective_dated_attributes(sensor_env):
    env = sensor_env
    device = device_with_tag(env)
    content = cmms(("ID-1", "Model Q", "Lab bay 3"), ("NOPE-9", "Model Z", "Lab bay 9"))
    preview = upload(env, "cmms_assets", content)
    assert preview.status_code == 201, preview.text
    data = preview.json()
    assert data["duplicate"] is False and data["status"] == "previewed"
    assert data["scope_note"] == "local lab only; external gate open"
    assert data["summary"] == {
        "rows": 2,
        "add": 1,
        "change": 0,
        "unchanged": 0,
        "unmatched": 1,
        "suggestions_new": 0,
    }
    assert [(e["key"], e["outcome"]) for e in data["entries"]] == [
        ("ID-1", "add"),
        ("NOPE-9", "unmatched_device"),
    ]
    # A dry run stores a batch but no attribute and no suggestion.
    assert table_count(env, "external_asset_attributes") == 0
    applied = apply(env, data["id"])
    assert applied.status_code == 200, applied.text
    assert applied.json()["status"] == "applied" and applied.json()["applied_by"]
    values = current(env, device)
    assert values[("model", "")]["value"] == "Model Q"
    assert values[("location_label", "")]["value"] == "Lab bay 3"
    assert values[("model", "")]["confidence"] == "medium"
    assert values[("model", "")]["source_kind"] == "cmms"
    assert values[("model", "")]["batch_id"] == data["id"]


def test_changed_value_closes_the_old_row_and_keeps_history(sensor_env):
    env = sensor_env
    device = device_with_tag(env)
    first = upload(env, "cmms_assets", cmms(("ID-1", "Model Q", "Lab bay 3"))).json()
    apply(env, first["id"])
    second = upload(env, "cmms_assets", cmms(("ID-1", "Model R", "Lab bay 3"))).json()
    assert second["entries"][0]["outcome"] == "change"
    assert second["entries"][0]["changes"] == [
        {"attribute": "model", "qualifier": "", "old_value": "Model Q", "new_value": "Model R"}
    ]
    apply(env, second["id"])
    items = device_attributes(env, device).json()["items"]
    models = [i for i in items if i["attribute"] == "model"]
    assert len(models) == 2
    open_row = next(i for i in models if i["effective_until"] is None)
    closed = next(i for i in models if i["effective_until"] is not None)
    assert open_row["value"] == "Model R" and closed["value"] == "Model Q"
    assert closed["effective_until"] <= open_row["effective_from"]
    # An unchanged re-upload of the second content is a duplicate, not a third row.
    again = upload(env, "cmms_assets", cmms(("ID-1", "Model R", "Lab bay 3")))
    assert again.status_code == 200 and again.json()["id"] == second["id"]


def test_unchanged_rows_write_nothing(sensor_env):
    env = sensor_env
    device_with_tag(env)
    first = upload(env, "cmms_assets", cmms(("ID-1", "Model Q", "Lab bay 3"))).json()
    apply(env, first["id"])
    assert table_count(env, "external_asset_attributes") == 2
    # Same facts in another file: the digest differs, so a new batch, but nothing is written.
    other = upload(
        env,
        "cmms_assets",
        cmms(("ID-1", "Model Q", "Lab bay 3"), ("NOPE-1", "Model Z", "Lab bay 1")),
    ).json()
    assert other["id"] != first["id"] and other["entries"][0]["outcome"] == "unchanged"
    apply(env, other["id"])
    assert table_count(env, "external_asset_attributes") == 2


def test_lldp_neighbors_are_qualified_by_port(sensor_env):
    env = sensor_env
    device = device_with_tag(env)
    content = lldp(("ID-1", "lab-switch-1", "Gi1/0/3"), ("ID-1", "02:00:5e:30:00:01", "Gi1/0/4"))
    batch = upload(env, "lldp_neighbors", content).json()
    apply(env, batch["id"])
    values = current(env, device)
    assert values[("lldp_neighbor", "Gi1/0/3")]["value"] == "lab-switch-1"
    assert values[("lldp_neighbor", "Gi1/0/4")]["value"] == "02:00:5e:30:00:01"
    assert values[("lldp_neighbor", "Gi1/0/3")]["source_kind"] == "lldp"


def test_json_files_are_accepted_and_share_the_digest_with_csv(sensor_env):
    env = sensor_env
    device_with_tag(env)
    first = upload(env, "cmms_assets", cmms(("ID-1", "Model Q", "Lab bay 3"))).json()
    document = (
        '{"contract_version":1,"rows":[{"asset_tag":"ID-1","model":"Model Q",'
        '"location_label":"Lab bay 3"}]}'
    )
    again = upload(env, "cmms_assets", document, "json")
    assert again.status_code == 200 and again.json()["id"] == first["id"]


# ------------------------------------------------------------------ idempotency


def test_duplicate_digest_is_idempotent_for_upload_and_apply(sensor_env):
    env = sensor_env
    device_with_tag(env)
    content = cmms(("ID-1", "Model Q", "Lab bay 3"))
    first = upload(env, "cmms_assets", content)
    second = upload(env, "cmms_assets", content)
    assert (first.status_code, second.status_code) == (201, 200)
    assert second.json()["duplicate"] is True and second.json()["id"] == first.json()["id"]
    assert table_count(env, "import_batches") == 1
    audit_before = table_count(env, "audit_events")
    one = apply(env, first.json()["id"])
    audit_after_first = table_count(env, "audit_events")
    two = apply(env, first.json()["id"])
    assert one.status_code == two.status_code == 200
    assert two.json()["applied_at"] == one.json()["applied_at"]
    assert table_count(env, "external_asset_attributes") == 2
    assert audit_after_first == audit_before + 1  # exactly one audit record for the apply
    assert table_count(env, "audit_events") == audit_after_first
    # Re-uploading an applied file reports the applied batch and does not reopen it.
    third = upload(env, "cmms_assets", content)
    assert third.status_code == 200 and third.json()["status"] == "applied"


# ------------------------------------------------------------------ hostile and bad files


def test_formula_injection_is_stored_literally_and_neutralized_on_export(sensor_env):
    env = sensor_env
    device = device_with_tag(env)
    hostile = (
        'ID-1,"=HYPERLINK(""http://example.invalid"",""x"")","@SUM(A1)"\n'
        'ID-2,"+1+1","-2+3"\n'
        'ID-3,"=cmd|\' /C calc\'!A0","x\ttab"\n'
    )
    # The last row's embedded tab is a control character: the whole file is refused.
    refused = upload(env, "cmms_assets", "asset_tag,model,location_label\n" + hostile)
    assert refused.status_code == 422 and refused.json()["error"]["code"] == "import_invalid_label"
    assert table_count(env, "import_batches") == 0
    accepted = upload(
        env,
        "cmms_assets",
        "asset_tag,model,location_label\n"
        'ID-1,"=HYPERLINK(""http://example.invalid"",""x"")","@SUM(A1)"\n'
        'ID-2,"+1+1","-2+3"\n',
    )
    assert accepted.status_code == 201, accepted.text
    batch = accepted.json()
    apply(env, batch["id"])
    # Stored and returned exactly as written: neither executed, trimmed nor rewritten.
    model = current(env, device)[("model", "")]
    assert model["value"] == '=HYPERLINK("http://example.invalid","x")'
    assert current(env, device)[("location_label", "")]["value"] == "@SUM(A1)"
    exported = env.auth.client.get(f"{IMPORTS}/{batch['id']}/export")
    assert exported.status_code == 200, exported.text
    file = exported.json()
    assert file["media_type"] == "text/csv;charset=utf-8" and file["row_count"] == 2
    assert file["content_sha256"] == hashlib.sha256(file["csv_content"].encode()).hexdigest()
    table = list(csv.reader(io.StringIO(file["csv_content"].lstrip("﻿"))))
    assert table[0] == ["asset_tag", "model", "location_label"]
    for row in table[1:]:
        assert row and all(cell.startswith("'") for cell in row)
        assert not any(cell[:1] in "=+-@\t\r" for cell in row)
    assert "'=HYPERLINK" in file["csv_content"]


@pytest.mark.parametrize(
    ("kind", "content", "code"),
    [
        ("cmms_assets", "asset_tag,model,location_label,patient_name\nID-1,a,b,c\n", "forbidden"),
        ("cmms_assets", "asset_tag,model,room\nID-1,a,b\n", "columns_not_allowed"),
        ("cmms_assets", "asset_tag,model,location_label\nID-1,a\n", "malformed_csv"),
        ("cmms_assets", "asset_tag,model,location_label\n", "empty_file"),
        ("nac_endpoints", "mac,ip,segment,posture\n00:1a:2b:3c:4d:5e,192.0.2.5,s1,ok\n", "value"),
        ("nac_endpoints", "mac,ip,segment,posture\n02:00:5e:20:00:01,999.9.9.9,s1,ok\n", "value"),
        (
            "lldp_neighbors",
            "asset_tag,neighbor_chassis,neighbor_port\nID-1,00:1a:2b:3c:4d:5e,P1\n",
            "chassis",
        ),
    ],
)
def test_malformed_and_forbidden_files_are_refused_and_store_nothing(
    sensor_env, kind, content, code
):
    env = sensor_env
    device_with_tag(env)
    response = upload(env, kind, content)
    assert response.status_code == 422, response.text
    assert code.split("_")[0] in response.json()["error"]["code"]
    assert "patient" not in response.text.lower() or "forbidden" in response.text
    assert table_count(env, "import_batches") == 0


def test_oversize_files_are_refused_at_every_layer(sensor_env):
    env = sensor_env
    device_with_tag(env)
    # Transport limit: the body is refused before it is parsed.
    huge = upload(env, "cmms_assets", "x" * 300_000)
    assert huge.status_code == 413 and huge.json()["error"]["code"] == "body_too_large"
    # Schema limit on the file content.
    long = upload(env, "cmms_assets", "x" * 200_001)
    assert long.status_code == 422
    # Row limit.
    rows = "".join(f"ID-{i:04d},m,l\n" for i in range(501))
    many = upload(env, "cmms_assets", "asset_tag,model,location_label\n" + rows)
    assert many.status_code == 422 and many.json()["error"]["code"] == "import_too_many_rows"
    # Cell limit.
    wide = upload(env, "cmms_assets", cmms(("ID-1", "m" * 65, "l")))
    assert wide.status_code == 422
    assert table_count(env, "import_batches") == 0


def test_json_rejects_duplicate_keys_unknown_version_and_extra_keys(sensor_env):
    env = sensor_env
    for document in (
        '{"contract_version":2,"rows":[]}',
        '{"contract_version":1,"rows":[{"asset_tag":"ID-1","model":"m","location_label":"l","x":"y"}]}',
        '{"contract_version":1,"contract_version":1,"rows":[]}',
        "[1,2]",
        "",
    ):
        assert upload(env, "cmms_assets", document, "json").status_code in {400, 422}
    assert table_count(env, "import_batches") == 0


# ------------------------------------------------------------------ roles, CSRF and tenants


def test_only_administrators_import_and_analysts_read_suggestions(sensor_env):
    env = sensor_env
    device = device_with_tag(env)
    batch = upload(env, "cmms_assets", cmms(("ID-1", "Model Q", "Lab bay 3"))).json()
    for name, may_read in (("analyst", True), ("viewer", False)):
        as_user(env, name)
        assert upload(env, "cmms_assets", cmms(("ID-1", "x", "y"))).status_code == 403
        assert apply(env, batch["id"]).status_code == 403
        assert env.auth.client.get(IMPORTS).status_code == 403
        assert env.auth.client.get(f"{IMPORTS}/{batch['id']}").status_code == 403
        assert env.auth.client.get(f"{IMPORTS}/{batch['id']}/export").status_code == 403
        read = env.auth.client.get(SUGGESTIONS)
        assert read.status_code == (200 if may_read else 403)
        assert device_attributes(env, device).status_code == (200 if may_read else 403)
        decide = env.auth.client.post(
            f"{SUGGESTIONS}/{uuid4()}/approve",
            headers=mutation_headers(env.info),
            json={"rationale": "Not an administrator"},
        )
        assert decide.status_code == 403
    as_user(env, "admin")
    assert env.auth.client.get(f"{IMPORTS}/{batch['id']}").json()["status"] == "previewed"
    assert table_count(env, "external_asset_attributes") == 0


def test_mutations_need_csrf_and_a_session(sensor_env):
    env = sensor_env
    payload = {"kind": "cmms_assets", "format": "csv", "content": cmms(("ID-1", "m", "l"))}
    assert env.auth.client.post(IMPORTS, json=payload).status_code == 403
    assert (
        env.auth.client.post(IMPORTS, headers={"Origin": "http://evil.invalid"}, json=payload)
    ).status_code == 403
    env.auth.client.cookies.clear()
    assert env.auth.client.get(IMPORTS).status_code == 401
    assert env.auth.client.post(IMPORTS, json=payload).status_code in {401, 403}


def test_cross_tenant_read_apply_and_attribute_access_are_denied(sensor_env):
    env = sensor_env
    device = device_with_tag(env)
    batch = upload(env, "cmms_assets", cmms(("ID-1", "Model Q", "Lab bay 3"))).json()
    apply(env, batch["id"])
    nac_batch = upload(env, "nac_endpoints", nac(env)).json()
    apply(env, nac_batch["id"])
    suggestion = env.auth.client.get(SUGGESTIONS).json()["items"][0]
    as_user(env, "foreign", "lab-b")
    client, headers = env.auth.client, mutation_headers(env.info)
    assert client.get(f"{IMPORTS}/{batch['id']}").status_code == 404
    assert client.get(f"{IMPORTS}/{batch['id']}/export").status_code == 404
    assert client.post(f"{IMPORTS}/{batch['id']}/apply", headers=headers).status_code == 404
    assert client.get(IMPORTS).json()["items"] == []
    assert client.get(SUGGESTIONS).json()["items"] == []
    assert device_attributes(env, device).status_code == 404
    for action in ("approve", "reject"):
        denied = client.post(
            f"{SUGGESTIONS}/{suggestion['id']}/{action}",
            headers=headers,
            json={"rationale": "Foreign tenant attempt"},
        )
        assert denied.status_code == 404
    # The same file in another tenant is its own batch: digests are per tenant, and the foreign
    # tenant has no such device, so it matches nothing.
    theirs = client.post(
        IMPORTS,
        headers=headers,
        json={
            "kind": "cmms_assets",
            "format": "csv",
            "content": cmms(("ID-1", "Model Q", "Lab bay 3")),
        },
    )
    assert theirs.status_code == 201 and theirs.json()["id"] != batch["id"]
    assert theirs.json()["entries"][0]["outcome"] == "unmatched_device"
    assert (
        client.post(f"{IMPORTS}/{theirs.json()['id']}/apply", headers=headers).json()["summary"][
            "unmatched"
        ]
        == 1
    )
    as_user(env, "admin")
    assert device_attributes(env, device).status_code == 200
    assert table_count(env, "external_asset_attributes") == 3  # two CMMS and one NAC posture
    with transaction(env.auth.engine) as session:
        foreign = session.scalar(
            select(func.count())
            .select_from(ExternalAssetAttribute)
            .where(ExternalAssetAttribute.tenant_id == env.auth.foreign_scope.tenant_id)
        )
    assert foreign == 0


# ------------------------------------------------------------------ NAC suggestions


def count_bindings(env):
    with transaction(env.auth.engine) as session:
        return session.scalar(
            select(func.count())
            .select_from(DeviceHardwareBinding)
            .where(DeviceHardwareBinding.tenant_id == env.auth.scope.tenant_id)
        )


def test_nac_rows_become_pending_suggestions_and_never_bindings(sensor_env):
    env = sensor_env
    device = device_with_tag(env)
    content = nac(env, posture="quarantined") + f"{NEW_MAC},192.0.2.99,{env.segment['slug']},ok\n"
    preview = upload(env, "nac_endpoints", content).json()
    assert [(e["outcome"], e["suggestion"]) for e in preview["entries"]] == [
        ("add", "new"),
        ("unmatched_device", "none"),
    ]
    assert table_count(env, "binding_suggestions") == 0
    apply(env, preview["id"])
    suggestions = env.auth.client.get(SUGGESTIONS).json()["items"]
    assert len(suggestions) == 1
    only = suggestions[0]
    assert (only["status"], only["mac"], only["device_id"]) == ("pending", BOUND_MAC, str(device))
    assert only["binding_id"] is None
    assert count_bindings(env) == 0
    assert current(env, device)[("nac_posture", "")]["value"] == "quarantined"
    assert current(env, device)[("nac_posture", "")]["confidence"] == "low"
    # A later NAC file does not duplicate a pending suggestion.
    second = upload(env, "nac_endpoints", nac(env, posture="compliant")).json()
    assert second["entries"][0]["suggestion"] == "pending"
    apply(env, second["id"])
    assert table_count(env, "binding_suggestions") == 1


def test_a_suggestion_never_affects_the_resolver_until_approved(sensor_env):
    env = sensor_env
    device = device_with_tag(env)
    enable(env)
    apply(env, upload(env, "nac_endpoints", nac(env)).json()["id"])
    suggestion = env.auth.client.get(SUGGESTIONS).json()["items"][0]
    start = BASE_TS + 6 * 3600  # after the test clock, so a binding made now already applies
    before = send(env, body([row_for(1, "dhcp_lease", BOUND_MAC, "192.0.2.60", ts=start)]))
    assert before.status_code == 200, before.text
    with transaction(env.auth.engine) as session:
        scope = env.auth.scope
        sighting = session.scalar(
            select(IdentityObservation).where(IdentityObservation.tenant_id == scope.tenant_id)
        )
        assert sighting.device_id is None and sighting.identity_method == "unresolved"
        assert (
            bound_revision(
                session,
                scope,
                sighting.capture_segment_id,
                BOUND_MAC,
                datetime.now(UTC) + timedelta(days=1),
            )
            is None
        )
    assert count_bindings(env) == 0
    # Rejecting one leaves the resolver exactly as it was.
    rejected = env.auth.client.post(
        f"{SUGGESTIONS}/{suggestion['id']}/reject",
        headers=mutation_headers(env.info),
        json={"rationale": "Operator is not sure about this one"},
    )
    assert rejected.status_code == 200 and rejected.json()["status"] == "rejected"
    assert count_bindings(env) == 0
    # A fresh NAC file may propose it again, and approval creates an ordinary binding.
    again = upload(env, "nac_endpoints", nac(env, posture="other")).json()
    apply(env, again["id"])
    pending = env.auth.client.get(SUGGESTIONS, params={"status": "pending"}).json()["items"]
    assert len(pending) == 1 and pending[0]["id"] != suggestion["id"]
    approved = env.auth.client.post(
        f"{SUGGESTIONS}/{pending[0]['id']}/approve",
        headers=mutation_headers(env.info),
        json={"rationale": "Confirmed against the synthetic lab sheet"},
    )
    assert approved.status_code == 200, approved.text
    assert approved.json()["status"] == "approved" and approved.json()["binding_id"]
    assert count_bindings(env) == 1
    binding = env.auth.client.get(f"/api/v1/device-bindings/{approved.json()['binding_id']}")
    assert binding.status_code == 200 and binding.json()["device_id"] == str(device)
    # Only now do sightings resolve to the device (the binding starts at approval time).
    after = send(env, body([row_for(2, "dhcp_lease", BOUND_MAC, "192.0.2.61", ts=start + 7200)]))
    assert after.status_code == 200, after.text
    with transaction(env.auth.engine) as session:
        rows = session.scalars(
            select(IdentityObservation)
            .where(IdentityObservation.tenant_id == env.auth.scope.tenant_id)
            .order_by(IdentityObservation.observed_at)
        ).all()
    assert [r.identity_method for r in rows] == ["unresolved", "dhcp_lease"]
    assert rows[1].device_id == device


def test_decisions_are_final_audited_and_bound_to_the_tenant(sensor_env):
    env = sensor_env
    device_with_tag(env)
    apply(env, upload(env, "nac_endpoints", nac(env)).json()["id"])
    suggestion = env.auth.client.get(SUGGESTIONS).json()["items"][0]
    headers = mutation_headers(env.info)
    short = env.auth.client.post(
        f"{SUGGESTIONS}/{suggestion['id']}/approve", headers=headers, json={"rationale": "no"}
    )
    assert short.status_code == 422
    audit_before = table_count(env, "audit_events")
    first = env.auth.client.post(
        f"{SUGGESTIONS}/{suggestion['id']}/approve",
        headers=headers,
        json={"rationale": "Confirmed against the synthetic lab sheet"},
    )
    assert first.status_code == 200
    # binding.created and binding_suggestion.approved are both audited.
    assert table_count(env, "audit_events") == audit_before + 2
    for action in ("approve", "reject"):
        repeat = env.auth.client.post(
            f"{SUGGESTIONS}/{suggestion['id']}/{action}",
            headers=headers,
            json={"rationale": "Second decision attempt"},
        )
        assert repeat.status_code == 409
        assert repeat.json()["error"]["code"] == "suggestion_decided"
    # A MAC that is already bound is reported and not suggested again.
    later = upload(env, "nac_endpoints", nac(env, posture="again")).json()
    assert later["entries"][0]["suggestion"] == "already_bound"
    apply(env, later["id"])
    assert table_count(env, "binding_suggestions") == 1


def test_nac_row_with_an_unmapped_address_or_unknown_segment_is_only_reported(sensor_env):
    env = sensor_env
    device_with_tag(env)
    content = (
        "mac,ip,segment,posture\n"
        f"{NEW_MAC},192.0.2.200,{env.segment['slug']},ok\n"
        "02:00:5e:20:00:08,192.0.2.21,no-such-segment,ok\n"
    )
    batch = upload(env, "nac_endpoints", content).json()
    assert [e["outcome"] for e in batch["entries"]] == ["unmatched_device", "unmatched_segment"]
    apply(env, batch["id"])
    assert table_count(env, "binding_suggestions") == 0
    assert table_count(env, "external_asset_attributes") == 0


def test_archived_devices_receive_nothing(sensor_env):
    env = sensor_env
    device = device_with_tag(env)
    with transaction(env.auth.engine) as session:
        session.execute(
            text(
                "UPDATE devices SET archived_at = now(), archive_reason = 'Synthetic archive' "
                "WHERE id = :id"
            ),
            {"id": device},
        )
    batch = upload(env, "cmms_assets", cmms(("ID-1", "Model Q", "Lab bay 3"))).json()
    assert batch["entries"][0]["outcome"] == "device_archived"
    apply(env, batch["id"])
    assert table_count(env, "external_asset_attributes") == 0


# ------------------------------------------------------------------ retention, storage, migration


def test_retention_period_is_stored_and_audited_at_policy_level(sensor_env):
    env = sensor_env
    headers = mutation_headers(env.info)
    policy = env.auth.client.get("/api/v1/retention-policy")
    assert policy.status_code == 200 and policy.json()["external_import_days"] is None
    patched = env.auth.client.patch(
        "/api/v1/retention-policy",
        headers=headers,
        json={
            "version": policy.json()["version"],
            "external_import_days": 90,
            "rationale": "Synthetic lab import retention period",
        },
    )
    assert patched.status_code == 200, patched.text
    assert patched.json()["external_import_days"] == 90
    out_of_range = env.auth.client.patch(
        "/api/v1/retention-policy",
        headers=headers,
        json={
            "version": patched.json()["version"],
            "external_import_days": 0,
            "rationale": "Synthetic lab import retention period",
        },
    )
    assert out_of_range.status_code == 422


def test_database_constraints_hold_the_shapes(sensor_env):
    env = sensor_env
    device = device_with_tag(env)
    apply(env, upload(env, "cmms_assets", cmms(("ID-1", "Model Q", "Lab bay 3"))).json()["id"])
    batch = upload(env, "nac_endpoints", nac(env)).json()
    apply(env, batch["id"])
    tenant = env.auth.scope.tenant_id
    now = datetime.now(UTC)

    def attempt(statement: str, **values):
        with pytest.raises(IntegrityError):
            with transaction(env.auth.engine) as session:
                session.execute(
                    text(statement),
                    {
                        "tenant": tenant,
                        "device": device,
                        "batch": batch["id"],
                        "now": now,
                        **values,
                    },
                )

    insert = (
        "INSERT INTO external_asset_attributes (id, tenant_id, device_id, batch_id, source_kind, "
        "attribute, qualifier, value, confidence, effective_from, recorded_at) VALUES "
        "(gen_random_uuid(), :tenant, :device, :batch, :kind, :attribute, :qualifier, :value, "
        ":confidence, :now, :now)"
    )
    base = {
        "kind": "cmms",
        "attribute": "model",
        "qualifier": "",
        "value": "x",
        "confidence": "medium",
    }
    attempt(insert, **{**base, "attribute": "model"})  # a second current row for the same key
    attempt(insert, **{**base, "attribute": "nac_posture"})  # attribute does not belong to source
    attempt(insert, **{**base, "attribute": "location_label", "confidence": "bad"})
    attempt(insert, **{**base, "attribute": "location_label", "value": ""})
    attempt(insert, **{**base, "attribute": "location_label", "qualifier": "x"})
    suggest = (
        "INSERT INTO binding_suggestions (id, tenant_id, batch_id, device_id, capture_segment_id, "
        "mac, ip, status, created_at) SELECT gen_random_uuid(), :tenant, :batch, :device, "
        "capture_segment_id, :mac, '192.0.2.5', :status, :now FROM binding_suggestions LIMIT 1"
    )
    attempt(suggest, mac="00:1a:2b:3c:4d:5e", status="pending")  # not a synthetic MAC
    attempt(suggest, mac="02:00:5e:20:00:55", status="approved")  # decision without a binding
    attempt(suggest, mac=BOUND_MAC, status="pending")  # second pending for the same MAC
    with pytest.raises(IntegrityError):
        with transaction(env.auth.engine) as session:
            session.execute(
                text(
                    "UPDATE import_batches SET status = 'applied', applied_by = NULL WHERE id = :id"
                ),
                {"id": batch["id"]},
            )


def test_migration_roundtrip_and_downgrade_refuses_import_data(sensor_env):
    env = sensor_env
    with env.auth.engine.begin() as connection:
        command.downgrade(migration_config(connection), "0046_signal_evidence_retention")
        command.upgrade(migration_config(connection), "head")
        command.check(migration_config(connection))
    device_with_tag(env)
    assert upload(env, "cmms_assets", cmms(("ID-1", "Model Q", "Lab bay 3"))).status_code == 201
    with pytest.raises(RuntimeError, match="Imported data"):
        with env.auth.engine.begin() as connection:
            command.downgrade(migration_config(connection), "0046_signal_evidence_retention")
    with env.auth.engine.begin() as connection:
        assert connection.scalar(text("SELECT version_num FROM alembic_version")) == MIGRATION_HEAD
    with transaction(env.auth.engine) as session:
        assert session.scalar(select(func.count()).select_from(ImportBatch)) == 1
        assert session.scalar(select(func.count()).select_from(BindingSuggestion)) == 0


def test_imported_data_pins_the_device_in_the_retention_review(sensor_env):
    env = sensor_env
    device = device_with_tag(env)
    path = f"/api/v1/retention-identities/device/{device}"
    before = env.auth.client.get(path).json()["retained_dependencies"]
    assert "external_import" not in before
    apply(env, upload(env, "cmms_assets", cmms(("ID-1", "Model Q", "Lab bay 3"))).json()["id"])
    after = env.auth.client.get(path).json()["retained_dependencies"]
    assert "external_import" in after
