import json
from uuid import UUID, uuid4

import pytest
from alembic import command
from mediguard_api.audit.service import verify_chain
from mediguard_api.db import transaction
from mediguard_api.investigations.models import InvestigationNote, InvestigationReceipt
from sqlalchemy import event, select, text, update
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from tests.conftest import migration_config
from tests.integration.auth_support import mutation_headers, signin
from tests.integration.test_investigation_reads import INCIDENTS, fetch, prepare
from tests.integration.test_investigation_workflow import create, write

pytestmark = pytest.mark.postgres


@pytest.mark.parametrize("kind", ["manual", "network", "sensor"])
@pytest.mark.parametrize("role", ["admin", "analyst"])
def test_markdown_note_roundtrip_original_retry_and_format_conflict(sensor_env, kind, role):
    env = sensor_env
    prepare(env)
    info = signin(env.auth, role)
    identifier = (
        create(env, info)["incident_id"]
        if kind == "manual"
        else fetch(env.auth.client, INCIDENTS, kind=kind)["items"][0]["id"]
    )
    path = INCIDENTS + "/" + identifier
    before = fetch(env.auth.client, path, kind=kind)
    body = (
        "## Synthetic evidence\n\n- **Observed** metadata\n"
        "- `literal` value\n<script>inert</script>"
    )
    payload = {
        "operation_id": str(uuid4()),
        "expected_version": before["version"],
        "body": body,
        "body_format": "markdown",
    }
    response = write(env, info, path + "/notes", payload, kind=kind)
    assert response.status_code == 200, response.text
    receipt = response.json()
    assert receipt["resulting_version"] == before["version"] + 1
    notes = fetch(env.auth.client, path + "/notes", kind=kind)["items"]
    assert len(notes) == 1
    assert (notes[0]["body"], notes[0]["body_format"]) == (body, "markdown")
    assert notes[0]["operation_id"] == payload["operation_id"]
    assert write(env, info, path + "/notes", payload, kind=kind).json() == receipt
    for changed in [
        {**payload, "body_format": "plain_text"},
        {k: v for k, v in payload.items() if k != "body_format"},
    ]:
        rejected = write(env, info, path + "/notes", changed, kind=kind)
        assert rejected.status_code == 409
        assert rejected.json()["error"]["code"] == "operation_conflict"
    current = fetch(env.auth.client, path, kind=kind)
    assert current["version"] == receipt["resulting_version"]
    assert current["status"] == before["status"]
    history = fetch(env.auth.client, path + "/history", kind=kind)["items"]
    assert sum(item["action"] == "noted" for item in history) == 1
    assert next(item for item in history if item["action"] == "noted")["note_id"] == notes[0]["id"]
    with transaction(env.auth.engine) as session:
        stored = session.scalar(
            select(InvestigationNote).where(
                InvestigationNote.tenant_id == env.auth.scope.tenant_id,
                InvestigationNote.id == UUID(notes[0]["id"]),
            )
        )
        assert stored is not None and stored.body_format == "markdown"
        assert verify_chain(session, env.auth.scope).valid
    signin(env.auth, "viewer")
    assert fetch(env.auth.client, path + "/notes", kind=kind)["items"] == notes


def workflow_rows(connection):
    statements = (
        "SELECT to_jsonb(t) - 'body_format' FROM investigation_notes AS t ORDER BY id",
        "SELECT to_jsonb(t) FROM investigation_receipts AS t ORDER BY operation_id",
        "SELECT to_jsonb(t) FROM investigation_history AS t ORDER BY id",
        "SELECT to_jsonb(t) FROM audit_events AS t ORDER BY sequence",
    )
    return tuple(tuple(connection.scalars(text(query))) for query in statements)


def plain_note(env):
    identifier = create(env, env.info)["incident_id"]
    path = INCIDENTS + "/" + identifier + "/notes"
    payload = {
        "operation_id": str(uuid4()),
        "expected_version": 1,
        "body": "Literal **plain** annotation with Café and a fictional URL https://example.invalid",
    }
    response = write(env, env.info, path, payload, kind="manual")
    assert response.status_code == 200, response.text
    return identifier, path, payload, response.json()


def test_plain_note_digest_matches_pre_format_encoding_and_explicit_default_retry(sensor_env):
    env = sensor_env
    identifier, path, payload, receipt = plain_note(env)
    canonical = json.dumps(
        [
            str(env.auth.scope.tenant_id),
            str(env.auth.ids["admin"]),
            "noted",
            "manual",
            identifier,
            payload,
        ],
        sort_keys=True,
        separators=(",", ":"),
    ).encode()
    proofs = env.auth.app.state.auth.proofs
    assert proofs is not None
    with transaction(env.auth.engine) as session:
        old_encoding = session.scalar(
            select(InvestigationReceipt.intent_digest).where(
                InvestigationReceipt.tenant_id == env.auth.scope.tenant_id,
                InvestigationReceipt.operation_id == UUID(payload["operation_id"]),
            )
        )
        assert old_encoding == proofs.investigation_intent(canonical)
        before = workflow_rows(session.connection())
    for original in [payload, {**payload, "body_format": "plain_text"}]:
        result = write(env, env.info, path, original, kind="manual")
        assert result.status_code == 200 and result.json() == receipt
    changed = write(env, env.info, path, {**payload, "body_format": "markdown"}, kind="manual")
    assert changed.status_code == 409 and changed.json()["error"]["code"] == "operation_conflict"
    notes = fetch(env.auth.client, path, kind="manual")["items"]
    assert len(notes) == 1 and notes[0]["body_format"] == "plain_text"
    assert notes[0]["body"] == payload["body"]
    with transaction(env.auth.engine) as session:
        assert workflow_rows(session.connection()) == before
        assert verify_chain(session, env.auth.scope).valid


def test_prior_plain_notes_upgrade_and_plain_rollback_preserve_all_workflow_rows(sensor_env):
    env = sensor_env
    _, path, payload, receipt = plain_note(env)
    with env.auth.engine.begin() as connection:
        before = workflow_rows(connection)
        command.downgrade(migration_config(connection), "0019_saved_filters")
        assert (
            connection.scalar(text("SELECT version_num FROM alembic_version"))
            == "0019_saved_filters"
        )
        assert workflow_rows(connection) == before
        command.upgrade(migration_config(connection), "head")
        assert (
            connection.scalar(text("SELECT body_format FROM investigation_notes")) == "plain_text"
        )
        assert workflow_rows(connection) == before
        command.check(migration_config(connection))
    assert write(env, env.info, path, payload, kind="manual").json() == receipt
    assert fetch(env.auth.client, path, kind="manual")["items"][0]["body"] == payload["body"]


def test_markdown_downgrade_refuses_loss_of_interpretation_and_rolls_back(sensor_env):
    env = sensor_env
    identifier = create(env, env.info)["incident_id"]
    path = INCIDENTS + "/" + identifier + "/notes"
    response = write(
        env,
        env.info,
        path,
        {
            "operation_id": str(uuid4()),
            "expected_version": 1,
            "body": "**Fictional** note",
            "body_format": "markdown",
        },
        kind="manual",
    )
    assert response.status_code == 200
    before = fetch(env.auth.client, path, kind="manual")
    with pytest.raises(RuntimeError, match="Markdown notes"):
        with env.auth.engine.begin() as connection:
            command.downgrade(migration_config(connection), "0019_saved_filters")
    with env.auth.engine.begin() as connection:
        assert (
            connection.scalar(text("SELECT version_num FROM alembic_version"))
            == "0020_note_formats"
        )
        command.check(migration_config(connection))
    assert fetch(env.auth.client, path, kind="manual") == before


def test_invalid_formats_and_unknown_fields_never_create_a_note(sensor_env):
    env = sensor_env
    identifier = create(env, env.info)["incident_id"]
    path = INCIDENTS + "/" + identifier
    base = {"operation_id": str(uuid4()), "expected_version": 1, "body": "Synthetic annotation"}
    with transaction(env.auth.engine) as session:
        before = workflow_rows(session.connection())
    for value in ["html", "MARKDOWN", "", None, True, 1]:
        response = write(
            env, env.info, path + "/notes", {**base, "body_format": value}, kind="manual"
        )
        assert response.status_code == 422
    response = write(
        env,
        env.info,
        path + "/notes",
        {**base, "body_format": "markdown", "html": "<script>inert</script>"},
        kind="manual",
    )
    assert response.status_code == 422
    assert fetch(env.auth.client, path, kind="manual")["version"] == 1
    assert fetch(env.auth.client, path + "/notes", kind="manual")["items"] == []
    with transaction(env.auth.engine) as session:
        assert workflow_rows(session.connection()) == before


def test_markdown_uses_existing_normalized_unicode_and_source_length_bounds(sensor_env):
    env = sensor_env
    identifier = create(env, env.info)["incident_id"]
    path = INCIDENTS + "/" + identifier + "/notes"
    base = {"operation_id": str(uuid4()), "expected_version": 1, "body_format": "markdown"}
    for body in ["", " \n", "x" * 4001, "x\x00x", "x\x7fx"]:
        response = write(env, env.info, path, {**base, "body": body}, kind="manual")
        assert response.status_code == 422
    response = write(env, env.info, path, {**base, "body": "😀" * 4000}, kind="manual")
    assert response.status_code == 200
    note = fetch(env.auth.client, path, kind="manual")["items"][0]
    assert note["body"] == "😀" * 4000 and note["body_format"] == "markdown"
    response = write(
        env,
        env.info,
        path,
        {
            **base,
            "operation_id": str(uuid4()),
            "expected_version": 2,
            "body": "  Cafe\u0301\n\t**evidence**  ",
        },
        kind="manual",
    )
    assert response.status_code == 200
    assert (
        fetch(env.auth.client, path, kind="manual")["items"][0]["body"]
        == "Caf\u00e9\n\t**evidence**"
    )


@pytest.mark.parametrize("value", ["html", None])
def test_database_rejects_unknown_or_missing_note_format(sensor_env, value):
    env = sensor_env
    _, path, _, _ = plain_note(env)
    note = fetch(env.auth.client, path, kind="manual")["items"][0]
    with pytest.raises(IntegrityError):
        with env.auth.engine.begin() as connection:
            connection.execute(
                update(InvestigationNote)
                .where(
                    InvestigationNote.tenant_id == env.auth.scope.tenant_id,
                    InvestigationNote.id == UUID(note["id"]),
                )
                .values(body_format=value)
            )
    assert fetch(env.auth.client, path, kind="manual")["items"] == [note]


def test_markdown_retains_role_tenant_kind_origin_csrf_and_revocation_authority(sensor_env):
    from mediguard_api.auth.models import User

    env = sensor_env
    identifier = create(env, env.info)["incident_id"]
    path = INCIDENTS + "/" + identifier + "/notes"
    payload = {
        "operation_id": str(uuid4()),
        "expected_version": 1,
        "body": "**Synthetic** annotation",
        "body_format": "markdown",
    }
    for headers in [
        {},
        {"Origin": "https://other.invalid", "X-CSRF-Token": env.info["csrf_token"]},
        {"Origin": "http://127.0.0.1:3000", "X-CSRF-Token": "invalid"},
    ]:
        assert (
            env.auth.client.post(
                path, params={"kind": "manual"}, headers=headers, json=payload
            ).status_code
            == 403
        )
    for kind in ["network", "sensor"]:
        assert write(env, env.info, path, payload, kind=kind).status_code == 404
    viewer = signin(env.auth, "viewer")
    assert write(env, viewer, path, payload, kind="manual").status_code == 403
    foreign = signin(env.auth, "foreign", tenant="lab-b")
    assert write(env, foreign, path, payload, kind="manual").status_code == 404
    assert env.auth.client.get(path, params={"kind": "manual"}).status_code == 404
    admin = signin(env.auth)
    with transaction(env.auth.engine) as session:
        session.execute(
            update(User)
            .where(User.tenant_id == env.auth.scope.tenant_id, User.id == env.auth.ids["admin"])
            .values(active=False, version=User.version + 1)
        )
    assert write(env, admin, path, payload, kind="manual").status_code == 401
    env.auth.client.cookies.clear()
    assert (
        env.auth.client.post(
            path, params={"kind": "manual"}, headers=mutation_headers(admin), json=payload
        ).status_code
        == 401
    )


@pytest.mark.parametrize("failure", ["note", "commit"])
def test_markdown_note_failure_rolls_back_note_history_receipt_audit_and_version(
    sensor_env, failure
):
    env = sensor_env
    identifier = create(env, env.info)["incident_id"]
    path = INCIDENTS + "/" + identifier
    with env.auth.engine.begin() as connection:
        before = workflow_rows(connection)
    with transaction(env.auth.engine) as session:
        before_chain = verify_chain(session, env.auth.scope)

    def fail(connection, cursor, statement, parameters, context, executemany):
        if "INSERT INTO investigation_notes" in statement:
            if failure == "note":
                raise SQLAlchemyError("synthetic note-format failure")
            connection.info["fail_note_format_commit"] = True

    def fail_commit(connection):
        if connection.info.pop("fail_note_format_commit", False):
            raise SQLAlchemyError("synthetic note-format commit failure")

    event.listen(env.auth.engine, "before_cursor_execute", fail)
    event.listen(env.auth.engine, "commit", fail_commit)
    try:
        response = write(
            env,
            env.info,
            path + "/notes",
            {
                "operation_id": str(uuid4()),
                "expected_version": 1,
                "body": "**Synthetic** annotation",
                "body_format": "markdown",
            },
            kind="manual",
        )
    finally:
        event.remove(env.auth.engine, "before_cursor_execute", fail)
        event.remove(env.auth.engine, "commit", fail_commit)
    assert response.status_code == 503 and "synthetic note-format" not in response.text
    assert fetch(env.auth.client, path, kind="manual")["version"] == 1
    with transaction(env.auth.engine) as session:
        assert workflow_rows(session.connection()) == before
        assert verify_chain(session, env.auth.scope) == before_chain
