"""Verify configuration erasure storage and replay admission in owned PostgreSQL."""

from datetime import datetime, timedelta
from uuid import UUID, uuid4

import pytest
from alembic import command
from mediguard_api.audit.models import AuditEvent
from mediguard_api.audit.service import (
    CONFIGURATION_ERASURE_ACTION,
    CONFIGURATION_ERASURE_RESOURCE,
    AuditActor,
    AuditMetadata,
    append_audit,
)
from mediguard_api.baselines.models import BaselineRevision
from mediguard_api.baselines.schemas import BaselinePublish
from mediguard_api.baselines.service import publish_baseline
from mediguard_api.db import MIGRATION_HEAD, transaction
from mediguard_api.inventory.models import MappingRevision
from mediguard_api.inventory.schemas import MappingPublish
from mediguard_api.inventory.service import publish_mapping
from mediguard_api.retention.configuration import configuration_fingerprint, read_publication
from mediguard_api.retention.models import ConfigurationErasure
from mediguard_api.retention.recovery import capture_record, check_coverage, check_record, snapshot
from mediguard_api.retention.recovery_record import RecoveryBlocked
from mediguard_api.sources.models import SourceSession
from mediguard_contracts.fixture_catalog import approved_fixtures
from sqlalchemy import insert, inspect, select, text, update
from sqlalchemy.exc import IntegrityError

from tests.conftest import migration_config
from tests.integration.auth_support import mutation_headers, signin
from tests.integration.sensor_support import bearer, sensor_body
from tests.integration.test_configuration_erasure_plan import approved_revision
from tests.integration.test_configuration_retention_approval import RECEIPTS, intent
from tests.integration.test_configuration_retention_review import PATH as REVIEW_PATH
from tests.integration.test_event_snapshots import configuration
from tests.integration.test_ingestion import body as ingest_body
from tests.integration.test_ingestion import send, totals
from tests.integration.test_investigation_reads import fetch
from tests.integration.test_retention_api import POLICY
from tests.integration.test_source_completion import complete
from tests.integration.test_source_completion import path as completion_path
from tests.integration.test_source_sessions import PATH as SOURCE_PATH
from tests.integration.test_source_sessions import another_sensor, body, register

pytestmark = pytest.mark.postgres
PREVIOUS = "0039_config_retention_approval"


def test_configuration_erasure_schema_matches_models(pg_engine):
    with pg_engine.begin() as connection:
        assert inspect(connection).has_table("retention_configuration_erasures")
        command.check(migration_config(connection))


def stage_erasure(session, env, approval, *, approval_id=None, mode="complete"):
    """Represent the future coordinator transaction in the disposable lab."""
    kind = approval["kind"]
    revision_id = UUID(approval["revision_id"])
    approval_id = approval_id or UUID(approval["id"])
    revision = f"{REVIEW_PATH}/{kind}/{revision_id}"
    erasure = fetch(env.client, f"{RECEIPTS}/{approval['id']}/erasure")
    window = erasure["selection_window"]
    source = read_publication(session, env.scope, kind, UUID(approval["parent_id"]), revision_id)
    commitment = configuration_fingerprint(source.model_dump(mode="python"))
    operation = uuid4()
    metadata = AuditMetadata(
        reason_code="retention_approved",
        configuration_erasure_sha256=configuration_fingerprint(
            (erasure["plan_sha256"], commitment)
        ),
    )
    audit = append_audit(
        session,
        env.scope,
        actor=AuditActor(actor_type="user", user_id=env.ids["admin"]),
        action=CONFIGURATION_ERASURE_ACTION,
        resource_type=CONFIGURATION_ERASURE_RESOURCE,
        resource_id=operation,
        request_id=uuid4(),
        metadata=metadata,
    )
    values = {
        "tenant_id": env.scope.tenant_id,
        "id": operation,
        "approval_id": approval_id,
        f"{kind}_revision_id": revision_id,
        "actor_id": env.ids["admin"],
        "audit_id": audit.id,
        "erased_at": env.clock(),
        "selection_start": datetime.fromisoformat(window["start"]) if window else None,
        "selection_until": datetime.fromisoformat(window["until"]) if window else None,
        "plan_sha256": erasure["plan_sha256"],
        "publication_sha256": commitment,
        "removed_peer_rows": erasure["peer_rows"],
        "removed_service_rows": erasure["service_rows"],
    }
    if mode != "marker_only":
        session.execute(insert(ConfigurationErasure).values(**values))
    if mode != "receipt_only":
        model = BaselineRevision if kind == "baseline" else MappingRevision
        cleared = {"erasure_id": operation}
        if mode != "retained_content":
            cleared["rationale"] = None
            if kind == "baseline":
                cleared.update(connection_byte_limit=None, peer_count=0, service_count=0)
            else:
                cleared.update(address=None, identity_confidence=None)
        session.execute(
            update(model)
            .where(model.tenant_id == env.scope.tenant_id, model.id == revision_id)
            .values(**cleared)
        )
    return operation, audit.id, revision


@pytest.mark.parametrize(
    ("mode", "constraint", "code"),
    [
        ("receipt_only", "fk_config_erasure_mapping_header", "23503"),
        ("marker_only", "fk_mapping_revision_erasure", "23503"),
        ("retained_content", "ck_mapping_revisions_erasure_shape", "23514"),
        ("wrong_approval", "fk_config_erasure_mapping_approval", "23503"),
    ],
)
def test_configuration_erasure_requires_matching_receipt_header_and_approval(
    sensor_env, mode, constraint, code
):
    env, _, _, _, approval, _ = approved_revision(sensor_env, "mapping")
    before = fetch(env.client, f"{RECEIPTS}/{approval['id']}")
    with pytest.raises(IntegrityError) as rejected, transaction(env.engine) as session:
        stage_erasure(
            session,
            env,
            approval,
            mode=mode,
            approval_id=uuid4() if mode == "wrong_approval" else None,
        )
    assert rejected.value.orig.sqlstate == code
    assert rejected.value.orig.diag.constraint_name == constraint
    assert fetch(env.client, f"{RECEIPTS}/{approval['id']}") == before
    with transaction(env.engine) as session:
        assert (
            session.scalar(
                select(ConfigurationErasure.id).where(
                    ConfigurationErasure.tenant_id == env.scope.tenant_id
                )
            )
            is None
        )
        assert (
            session.scalar(
                select(AuditEvent.id).where(
                    AuditEvent.tenant_id == env.scope.tenant_id,
                    AuditEvent.action == CONFIGURATION_ERASURE_ACTION,
                )
            )
            is None
        )


def finite_approval(sensor_env, kind, monkeypatch):
    env = sensor_env.auth
    fixtures = approved_fixtures()
    target = fixtures[0]
    start = target.synthetic_start_at - timedelta(seconds=10)
    until = target.synthetic_end_at + timedelta(microseconds=1)
    devices, mappings = configuration(
        sensor_env, {"synthetic_start_at": target.synthetic_start_at.isoformat()}
    )
    device, segment = devices[0], UUID(sensor_env.segment["id"])
    with transaction(env.engine) as session:
        if kind == "baseline":
            original = session.scalar(
                select(BaselineRevision).where(BaselineRevision.tenant_id == env.scope.tenant_id)
            )
            assert original is not None
            revision = original.id
            successor = publish_baseline(
                session,
                env.scope,
                env.ids["admin"],
                device,
                segment,
                BaselinePublish(
                    expected_version=1,
                    effective_from=until,
                    peers=[],
                    services=[],
                    rationale="Later synthetic baseline publication",
                ),
                target.synthetic_start_at,
                uuid4(),
            ).id
        else:
            revision = mappings[0]
            original = session.get(MappingRevision, revision)
            assert original is not None and original.tenant_id == env.scope.tenant_id
            successor = publish_mapping(
                session,
                env.scope,
                env.ids["admin"],
                original.mapping_id,
                MappingPublish(
                    version=1,
                    state="active",
                    address="192.0.2.12",
                    identity_confidence="high",
                    effective_from=until,
                    rationale="Later synthetic mapping publication",
                ),
                target.synthetic_start_at,
                uuid4(),
            ).id
    env.clock.now = max(env.clock(), until) + timedelta(days=2)
    headers = mutation_headers(signin(env))
    policy = env.client.patch(
        POLICY,
        headers=headers,
        json={
            "version": 0,
            "configuration_revision_days": 1,
            "rationale": "Review the isolated historical selection interval",
        },
    )
    assert policy.status_code == 200
    # Model a catalogue that adds these reviewed inputs only after the recorded erasure.
    monkeypatch.setattr(
        "mediguard_api.retention.configuration.approved_fixtures",
        lambda: tuple(
            item
            for item in fixtures
            if item.synthetic_end_at < start or item.synthetic_start_at >= until
        ),
    )
    approval_path = f"{REVIEW_PATH}/{kind}/{revision}"
    timing = fetch(env.client, approval_path)["timing"]
    approved = env.client.post(approval_path + "/approval", headers=headers, json=intent(timing))
    assert approved.status_code == 200
    return env, approved.json(), device, segment, successor, target, until


@pytest.mark.parametrize("kind", ["baseline", "mapping"])
def test_erased_interval_fences_sensor_paths_and_preserves_unaffected_history(
    sensor_env, kind, monkeypatch
):
    env, approval, device, segment, successor, fixture, until = finite_approval(
        sensor_env, kind, monkeypatch
    )
    with snapshot(env.engine) as before:
        trusted = capture_record(before)
    with transaction(env.engine) as session:
        operation, audit_id, revision_path = stage_erasure(session, env, approval)
    erasure_operation = str(operation)
    assert env.client.get(revision_path).status_code == 410
    history_params = {}
    assert fetch(env.client, f"{RECEIPTS}/{approval['id']}") == approval
    audit = fetch(env.client, f"/api/v1/audit-events/{audit_id}")
    assert audit["action"] == CONFIGURATION_ERASURE_ACTION
    assert len(audit["metadata"]["configuration_erasure_sha256"]) == 64
    if kind == "baseline":
        detail = f"/api/v1/baselines/{approval['parent_id']}/revisions"
        assert env.client.get(f"{detail}/{approval['revision_id']}").status_code == 410
        assert fetch(env.client, f"{detail}/{successor}")["version"] == 2
        history = f"/api/v1/devices/{device}/baseline/revisions"
        history_params = {"capture_segment_id": segment}
        items = fetch(env.client, history, **history_params)["items"]
        assert [item["version"] for item in items] == [1, 2]
        assert items[0]["erasure_id"] == erasure_operation
        assert (
            not {"rationale", "peer_count", "service_count", "connection_byte_limit"}
            & items[0].keys()
        )
        assert fetch(env.client, f"/api/v1/devices/{device}/baseline", capture_segment_id=segment)[
            "selected"
        ]["id"] == str(successor)
    else:
        history = f"/api/v1/device-mappings/{approval['parent_id']}/revisions"
        items = fetch(env.client, history)["items"]
        assert [item["version"] for item in items] == [1, 2]
        assert items[0]["erasure_id"] == erasure_operation
        assert not {"address", "identity_confidence", "rationale"} & items[0].keys()
        assert fetch(env.client, history, after_version=1)["items"][0]["id"] == str(successor)

    signin(env, "viewer")
    viewer_history = fetch(env.client, history, **history_params)["items"]
    assert viewer_history[0]["erasure_id"] is None
    assert "erasure_id" not in viewer_history[1]
    signin(env)

    refused = register(sensor_env)
    assert refused.status_code == 410
    assert refused.json()["error"]["code"] == "source_configuration_erased"
    assert str(device) not in refused.text and str(segment) not in refused.text

    # A point at the start is included in the erased half-open interval.
    start = fixture.synthetic_start_at - timedelta(seconds=10)
    for instant, status in ((start - timedelta(microseconds=1), 200), (start, 410)):
        with monkeypatch.context() as change:
            boundary = fixture.model_copy(
                update={"synthetic_start_at": instant, "synthetic_end_at": instant}
            )
            change.setattr(
                "mediguard_api.sources.service.approved_fixtures",
                lambda selected=boundary: (selected,),
            )
            response = register(sensor_env, simulation_run_id=str(uuid4()))
            assert response.status_code == status

    # An interval starting exactly at the exclusive end remains eligible.
    with monkeypatch.context() as change:
        change.setattr(
            "mediguard_api.sources.service.approved_fixtures",
            lambda: (
                fixture.model_copy(update={"synthetic_start_at": until, "synthetic_end_at": until}),
            ),
        )
        outside = register(sensor_env)
        assert outside.status_code == 200
    source = outside.json()["source"]

    # Inject a stale overlapping registration to exercise the defense after authorization.
    with transaction(env.engine) as session:
        session.execute(
            update(SourceSession)
            .where(
                SourceSession.tenant_id == env.scope.tenant_id,
                SourceSession.id == UUID(source["id"]),
            )
            .values(
                synthetic_start_at=fixture.synthetic_start_at,
                synthetic_end_at=fixture.synthetic_end_at,
            )
        )
    for response in (
        register(sensor_env),
        env.client.get(f"{SOURCE_PATH}/{source['id']}", headers=bearer(sensor_env)),
        complete(sensor_env, source),
        env.client.get(completion_path(source, read=True), headers=bearer(sensor_env)),
        send(sensor_env, ingest_body(source)),
    ):
        assert response.status_code == 410
        assert response.json()["error"]["code"] == "source_configuration_erased"
    assert totals(sensor_env) == (0, 0, 0, 0)
    with snapshot(env.engine) as after:
        with pytest.raises(RecoveryBlocked, match="configuration_erasure_mismatch"):
            capture_record(after)
        with pytest.raises(RecoveryBlocked, match="audit_lineage_mismatch"):
            check_record(trusted, after)
        with pytest.raises(RecoveryBlocked, match="configuration_erasure_mismatch"):
            check_coverage(after, after)
    with (
        pytest.raises(RuntimeError, match="Erased configuration history"),
        env.engine.begin() as connection,
    ):
        command.downgrade(migration_config(connection), PREVIOUS)
    with env.engine.connect() as connection:
        assert connection.scalar(text("SELECT version_num FROM alembic_version")) == MIGRATION_HEAD

    headers = mutation_headers(signin(env))
    another_segment = env.client.post(
        "/api/v1/capture-segments",
        headers=headers,
        json={
            "slug": "erasure-test-other",
            "name": "Fictional other segment",
            "capture_scope": "Synthetic only",
        },
    )
    assert another_segment.status_code == 201
    sensor = env.client.post(
        "/api/v1/sensors",
        headers=headers,
        json=sensor_body(
            sensor_env, slug="erasure-other-sensor", capture_segment_id=another_segment.json()["id"]
        ),
    )
    assert sensor.status_code == 201
    for registration in (sensor.json(), another_sensor(sensor_env, foreign=True)):
        result = env.client.post(
            SOURCE_PATH, headers=bearer(sensor_env, registration["token"]), json=body()
        )
        assert result.status_code == 200


def test_0040_round_trip_preserves_existing_configuration_approvals(sensor_env):
    env, _, _, _, approval, _ = approved_revision(sensor_env, "mapping")
    with snapshot(env.engine) as original:
        trusted = capture_record(original)
    with env.engine.begin() as connection:
        command.downgrade(migration_config(connection), PREVIOUS)
        assert not inspect(connection).has_table("retention_configuration_erasures")
        command.upgrade(migration_config(connection), MIGRATION_HEAD)
        command.check(migration_config(connection))
    with snapshot(env.engine) as restored:
        assert capture_record(restored) == trusted
    assert fetch(env.client, f"{RECEIPTS}/{approval['id']}") == approval
