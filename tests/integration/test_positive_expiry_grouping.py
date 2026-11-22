"""A deliberate synthetic replay after positive expiry opens a fresh network group."""

from uuid import UUID, uuid4

import pytest
from alembic import command
from mediguard_api.db import MIGRATION_HEAD, transaction
from mediguard_api.detection.models import IncidentAlert, NetworkAlert, NetworkIncident
from mediguard_api.retention.investigation_recovery import retirement_evidence
from mediguard_api.retention.models import PositiveEvidenceExpiry
from mediguard_contracts.fixture_catalog import reviewed_input
from sqlalchemy import insert, inspect, select, text, update
from sqlalchemy.exc import IntegrityError

from tests.conftest import migration_config
from tests.integration.test_failure_windows import accept, drain, records
from tests.integration.test_ingestion import body, send
from tests.integration.test_investigation_reads import ALERTS, INCIDENTS, fetch
from tests.integration.test_investigation_recovery import (
    retired_failure_window as retired_failure_window,
)
from tests.integration.test_positive_evidence_timing import timing_case as timing_case
from tests.integration.test_positive_expiry_storage import (
    approval_audit,
    case_member,
    source_member,
)
from tests.integration.test_positive_expiry_storage import (
    approval_scope as approval_scope,
)
from tests.integration.test_source_completion import complete
from tests.integration.test_source_sessions import bearer, register

pytestmark = pytest.mark.postgres

PREVIOUS = "0034_positive_evidence_expiry"


def close_group(approval_scope):
    env, values, completion, retired = approval_scope
    tenant = values["tenant_id"]
    with transaction(env.engine) as session:
        original = retirement_evidence(session, tenant)
        alert = session.scalar(
            select(IncidentAlert.alert_id).where(
                IncidentAlert.tenant_id == tenant,
                IncidentAlert.incident_id == retired,
            )
        )
        assert alert is not None
        audit = approval_audit(session, env, values["id"])
        session.add(PositiveEvidenceExpiry(**values, audit_id=audit))
        session.flush()
        session.add_all([source_member(values, completion), case_member(values, retired)])
        session.flush()
        session.execute(
            update(NetworkIncident)
            .where(NetworkIncident.tenant_id == tenant, NetworkIncident.id == retired)
            .values(evidence_expiry_id=values["id"])
        )
        session.execute(
            update(NetworkAlert)
            .where(NetworkAlert.tenant_id == tenant, NetworkAlert.id == alert)
            .values(evidence_expiry_id=values["id"], expired_incident_id=retired)
        )
    return env, values, retired, alert, original


def replay(sensor_env):
    descriptor, _ = reviewed_input("metadata-v1-failures")
    created = register(
        sensor_env,
        fixture_id=descriptor.fixture_id,
        manifest_sha256=descriptor.manifest_sha256,
        content_sha256=descriptor.content_sha256,
        simulation_run_id=str(uuid4()),
    )
    assert created.status_code == 200, created.text
    source = created.json()["source"]
    inputs = records("failures")
    assert accept(sensor_env, source, inputs)["accepted_count"] == 6
    assert drain(sensor_env)
    assert complete(sensor_env, source).status_code == 200
    assert drain(sensor_env)
    assert accept(sensor_env, source, inputs)["duplicate_count"] == 6
    assert not drain(sensor_env)
    return source["id"]


def test_fresh_reviewed_replay_separates_group_and_preserves_original_evidence(
    approval_scope, sensor_env
):
    env, values, retired, old_alert, original = close_group(approval_scope)
    first_source = replay(sensor_env)
    second_source = replay(sensor_env)
    assert second_source != first_source

    current = fetch(env.client, INCIDENTS, kind="network")["items"]
    assert len(current) == 1 and current[0]["id"] != str(retired)
    fresh = current[0]
    assert fresh["status"] == "open" and fresh["alert_count"] == 1
    members = fetch(env.client, f"{INCIDENTS}/{fresh['id']}/alerts", kind="network")["items"]
    assert len(members) == 1 and members[0]["id"] != str(old_alert)
    new_evidence = fetch(env.client, f"{ALERTS}/{members[0]['id']}/evidence", kind="network")[
        "items"
    ]
    assert len(new_evidence) == 4
    assert {item["event"]["source_session_id"] for item in new_evidence} == {
        first_source,
        second_source,
    }
    assert env.client.get(f"{INCIDENTS}/{retired}", params={"kind": "network"}).status_code == 404

    with transaction(env.engine) as session:
        tenant = values["tenant_id"]
        incidents = session.scalars(
            select(NetworkIncident).where(NetworkIncident.tenant_id == tenant)
        ).all()
        alerts = session.scalars(select(NetworkAlert).where(NetworkAlert.tenant_id == tenant)).all()
        assert len(incidents) == len(alerts) == 2
        assert len({row.bucket_at for row in incidents}) == 1
        assert len({row.bucket_at for row in alerts}) == 1
        active = next(row for row in alerts if row.id == UUID(members[0]["id"]))
        closed = next(row for row in alerts if row.id == old_alert)
        assert closed.match_count == 2 and closed.evidence_expiry_id == values["id"]
        assert active.match_count == 4
        assert active.evidence_expiry_id is None and active.expired_incident_id is None
        assert retirement_evidence(session, tenant) == original

        active_case = next(row for row in incidents if row.id == UUID(fresh["id"]))
        assert active_case.evidence_expiry_id is None
        for row, name in (
            (active, "uq_alerts_active_group"),
            (active_case, "uq_incidents_active_group"),
        ):
            clone = {column.name: getattr(row, column.name) for column in row.__table__.columns}
            with pytest.raises(IntegrityError) as duplicate, session.begin_nested():
                session.execute(insert(type(row)).values(clone | {"id": uuid4()}))
            assert duplicate.value.orig.diag.constraint_name == name

        with pytest.raises(IntegrityError) as wrong_case, session.begin_nested():
            active_case.evidence_expiry_id = values["id"]
            session.flush()
        assert wrong_case.value.orig.diag.constraint_name == "fk_incidents_expiry_case"

        with pytest.raises(IntegrityError) as wrong_member, session.begin_nested():
            active.evidence_expiry_id = values["id"]
            active.expired_incident_id = retired
            session.flush()
        assert (
            wrong_member.value.orig.diag.constraint_name == "fk_alerts_expired_incident_membership"
        )

        with pytest.raises(IntegrityError) as incomplete, session.begin_nested():
            closed.expired_incident_id = None
            session.flush()
        assert incomplete.value.orig.diag.constraint_name == "ck_network_alerts_expiry_group_shape"

    with pytest.raises(RuntimeError, match="Positive evidence expiry history"):
        with env.engine.begin() as connection:
            command.downgrade(migration_config(connection), PREVIOUS)
    with env.engine.begin() as connection:
        assert connection.scalar(text("SELECT version_num FROM alembic_version")) == MIGRATION_HEAD


def test_empty_grouping_rollback_keeps_original_rows_and_unique_keys(timing_case):
    env, _, _ = timing_case
    queries = (
        text(
            "SELECT to_jsonb(a) - 'evidence_expiry_id' - 'expired_incident_id' "
            "FROM network_alerts AS a ORDER BY tenant_id, id"
        ),
        text(
            "SELECT to_jsonb(i) - 'evidence_expiry_id' "
            "FROM network_incidents AS i ORDER BY tenant_id, id"
        ),
        text("SELECT * FROM incident_alerts ORDER BY tenant_id, incident_id, alert_id"),
    )
    with env.engine.begin() as connection:
        before = [connection.execute(query).all() for query in queries]
        assert all(before)
        command.downgrade(migration_config(connection), PREVIOUS)
        assert [connection.execute(query).all() for query in queries] == before
        old = inspect(connection)
        assert "uq_alerts_group" in {
            row["name"] for row in old.get_unique_constraints("network_alerts")
        }
        assert "uq_incidents_group" in {
            row["name"] for row in old.get_unique_constraints("network_incidents")
        }

        command.upgrade(migration_config(connection), MIGRATION_HEAD)
        command.check(migration_config(connection))
        assert [connection.execute(query).all() for query in queries] == before
        new = inspect(connection)
        for table, index in (
            ("network_alerts", "uq_alerts_active_group"),
            ("network_incidents", "uq_incidents_active_group"),
        ):
            (active,) = [row for row in new.get_indexes(table) if row["name"] == index]
            assert active["unique"]
            assert "evidence_expiry_id IS NULL" in active["dialect_options"]["postgresql_where"]


def test_positive_expiry_closure_fences_original_source_and_reader_scope(
    approval_scope, sensor_env
):
    env, values, _, alert, original = close_group(approval_scope)
    source_id = str(values["review_source_id"])
    sensor_path = f"/api/v1/sensor/source-sessions/{source_id}"
    for response in (
        env.client.get(sensor_path, headers=bearer(sensor_env)),
        env.client.get(f"{sensor_path}/completion", headers=bearer(sensor_env)),
        send(sensor_env, body({"id": source_id}, records=records("failures"))),
    ):
        assert response.status_code == 410, response.text
        assert response.json()["error"]["code"] == "source_expired"
    assert env.client.get(f"{ALERTS}/{alert}", params={"kind": "network"}).status_code == 404
    assert fetch(env.client, ALERTS, kind="network")["items"] == []
    events = env.client.get("/api/v1/events", params={"source_session_id": source_id})
    assert events.status_code == 200 and events.json()["items"] == []
    with transaction(env.engine) as session:
        assert retirement_evidence(session, values["tenant_id"]) == original
