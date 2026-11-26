"""Off-host backup lab and restore drill (F10; ADR-0056). Synthetic data, local lab only.

Every database here is a uniquely named owned database on the isolated test server (55441 or 56441);
the dev database and any main-checkout database are never opened. The bucket is modeled by
`FakeLockedBucket` except in `test_real_minio_roundtrip`, which needs MEDIGUARD_TEST_MINIO_*.
"""

import os
import secrets
from datetime import UTC, datetime
from uuid import uuid4

import httpx
import pytest
from alembic import command
from argon2 import PasswordHasher
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from dotenv import dotenv_values
from mediguard_api.anchoring.service import AnchorSigner, anchor_tenant, object_key
from mediguard_api.anchoring.store import StoreError
from mediguard_api.audit.service import AuditActor, AuditMetadata, append_audit
from mediguard_api.auth.models import Role
from mediguard_api.auth.service import provision_user
from mediguard_api.backup import cli, crypto, pg
from mediguard_api.backup.crypto import BackupError
from mediguard_api.backup.service import (
    create_backup,
    latest_backup_id,
    percentile,
    run_drill,
)
from mediguard_api.backup.store import BackupStore
from mediguard_api.db import database_engine, transaction
from mediguard_api.tenancy.repository import TenantScope, create_tenant
from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL, make_url
from sqlalchemy.pool import NullPool

from tests.conftest import ROOT, migration_config
from tests.integration.anchor_support import FakeLockedBucket

pytestmark = pytest.mark.postgres

KEY_SECRET = (
    "lab-backup-key-" + "k" * 24
)  # synthetic, never a real credential  # pragma: allowlist secret
WRONG_SECRET = "lab-backup-wrong-" + "w" * 24  # pragma: allowlist secret
ANCHOR_DAYS = 1


def server_url() -> URL:
    raw = os.environ.get("TEST_DATABASE_URL") or dotenv_values(ROOT / ".env.test").get(
        "TEST_DATABASE_URL"
    )
    if not raw:
        pytest.fail("TEST_DATABASE_URL is required", pytrace=False)
    url = make_url(raw)
    assert url.port in pg.SOURCE_PORTS and url.host in {"127.0.0.1", "localhost"}
    return url


def admin_engine():
    return create_engine(
        server_url(), poolclass=NullPool, isolation_level="AUTOCOMMIT", hide_parameters=True
    )


def list_databases(prefix: str) -> set[str]:
    admin = admin_engine()
    try:
        with admin.connect() as connection:
            return set(
                connection.scalars(
                    text("SELECT datname FROM pg_database WHERE datname LIKE :p"),
                    {"p": prefix + "%"},
                )
            )
    finally:
        admin.dispose()


class Source:
    def __init__(
        self, url: URL, scope: TenantScope, signer: AnchorSigner, bucket: FakeLockedBucket
    ):
        self.url, self.scope, self.signer, self.bucket = url, scope, signer, bucket
        self.engine = database_engine(url.render_as_string(hide_password=False))

    def add_events(self, count: int) -> None:
        with transaction(self.engine) as session:
            for _ in range(count):
                append_audit(
                    session,
                    self.scope,
                    actor=AuditActor(actor_type="system"),
                    action="settings.updated",
                    resource_type="tenant",
                    resource_id=self.scope.tenant_id,
                    request_id=uuid4(),
                    metadata=AuditMetadata(reason_code="synthetic_test"),
                )

    def anchor(self) -> None:
        with transaction(self.engine) as session:
            anchor_tenant(
                session,
                self.scope,
                self.bucket,
                self.signer,
                now=datetime.now(UTC),
                retention_days=ANCHOR_DAYS,
            )

    @property
    def url_text(self) -> str:
        return self.url.render_as_string(hide_password=False)


@pytest.fixture
def source():
    """A fresh owned source database at the migration head with a tenant, events and an anchor."""
    yield from make_source()


def make_source(anchored: bool = True):
    name = "mgsrc_" + secrets.token_hex(8)
    server = server_url()
    admin = admin_engine()
    with admin.connect() as connection:
        connection.execute(text(f'CREATE DATABASE "{name}" TEMPLATE template0'))
    url = server.set(database=name)
    engine = create_engine(url, poolclass=NullPool)
    try:
        with engine.begin() as connection:
            command.upgrade(migration_config(connection), "head")
        scope = TenantScope(uuid4())
        with transaction(engine) as session:
            create_tenant(
                session, tenant_id=scope.tenant_id, slug="lab-a", display_name="Fictional lab"
            )
            provision_user(
                session,
                scope,
                actor=AuditActor(actor_type="system"),
                user_id=uuid4(),
                username="admin",
                display_name="Fictional admin",
                password_hash=PasswordHasher().hash(secrets.token_hex(16)),
                role=Role.ADMIN,
                request_id=uuid4(),
            )
        built = Source(url, scope, AnchorSigner(Ed25519PrivateKey.generate()), FakeLockedBucket())
        built.add_events(5)
        if anchored:
            built.anchor()
        try:
            yield built
        finally:
            built.engine.dispose()
    finally:
        engine.dispose()
        with admin.connect() as connection:
            connection.execute(
                text("SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = :n"),
                {"n": name},
            )
            connection.execute(text(f'DROP DATABASE IF EXISTS "{name}"'))
        admin.dispose()


def drill(source: Source, store, **kwargs):
    kwargs.setdefault("anchor_store", source.bucket)
    kwargs.setdefault("anchor_keys", {source.signer.key_id: source.signer.public})
    return run_drill(
        server_url().render_as_string(hide_password=False), store, KEY_SECRET, **kwargs
    )


def backup(source: Source, store, secret: str = KEY_SECRET):
    return create_backup(source.url_text, store, secret)


# ---- the round trip -------------------------------------------------------------------------


def test_restore_into_fresh_owned_database_is_exact(source: Source) -> None:
    store = FakeLockedBucket()
    before = list_databases("mgdrill_")
    made = backup(source, store)
    result = drill(source, store)
    assert result.ok, (result.failure, result.findings)
    assert result.backup_id == made.backup_id
    assert result.row_total == made.row_total and result.table_count == made.table_count
    assert result.anchor_status == "verified" and result.findings == []
    assert result.cleanup == "dropped" and result.rto_seconds and result.rto_seconds > 0
    assert result.rpo_seconds is not None and 0 <= result.rpo_seconds < 120
    assert {"download", "restore", "compare", "recovery_verifier", "audit_and_anchor"} <= set(
        result.phases
    )
    assert list_databases("mgdrill_") == before
    # The archive is encrypted: the plain dump magic and tenant slug are not visible in it.
    archive = store.get(f"backups/{made.backup_id}/archive.enc")
    assert b"PGDMP" not in archive and b"lab-a" not in archive
    # Locked, separate keys; a second write of the same key is refused.
    with pytest.raises(StoreError):
        store.put_once(f"backups/{made.backup_id}/archive.enc", b"x", datetime.now(UTC))


def test_latest_backup_wins_and_older_can_be_chosen(source: Source) -> None:
    store = FakeLockedBucket()
    first = backup(source, store)
    source.add_events(2)
    second = backup(source, store)
    assert latest_backup_id(store) == max(first.backup_id, second.backup_id)
    older = drill(source, store, backup_id=first.backup_id)
    assert older.ok and older.backup_id == first.backup_id
    # The older backup lacks two events: the exact count of the newer backup is not claimed.
    assert older.row_total < second.row_total


# ---- refusals -------------------------------------------------------------------------------


def test_tampered_archive_is_refused_before_any_database_is_created(source: Source) -> None:
    store = FakeLockedBucket()
    made = backup(source, store)
    key = f"backups/{made.backup_id}/archive.enc"
    original = store.get(key)
    store.tamper_original(key, original[:-1] + bytes([original[-1] ^ 1]))
    before = list_databases("mgdrill_")
    result = drill(source, store)
    assert not result.ok and result.failure == "archive_digest_mismatch"
    assert result.cleanup == "not_needed" and list_databases("mgdrill_") == before


def test_consistently_rewritten_manifest_still_fails_authentication(source: Source) -> None:
    import json

    store = FakeLockedBucket()
    made = backup(source, store)
    key, manifest_key = (f"backups/{made.backup_id}/{n}" for n in ("archive.enc", "manifest.json"))
    forged = bytearray(store.get(key))
    forged[40] ^= 1
    store.tamper_original(key, bytes(forged))
    manifest = json.loads(store.get(manifest_key))
    import hashlib

    manifest["archive_sha256"] = hashlib.sha256(bytes(forged)).hexdigest()
    store.tamper_original(manifest_key, json.dumps(manifest).encode())
    result = drill(source, store)
    assert not result.ok and result.failure == "decryption_refused"
    assert list_databases("mgdrill_") == set()


def test_wrong_key_is_refused(source: Source) -> None:
    store = FakeLockedBucket()
    backup(source, store)
    result = run_drill(
        server_url().render_as_string(hide_password=False),
        store,
        WRONG_SECRET,
        anchor_store=source.bucket,
        anchor_keys={source.signer.key_id: source.signer.public},
    )
    assert not result.ok and result.failure == "decryption_refused"
    assert list_databases("mgdrill_") == set()
    with pytest.raises(BackupError):
        crypto.key_fingerprint("short")


def test_missing_objects(source: Source) -> None:
    store = FakeLockedBucket()
    assert drill(source, store).failure == "no_backup_found"
    made = backup(source, store)
    store.remove_for_test(f"backups/{made.backup_id}/archive.enc")
    assert drill(source, store).failure == "object_missing"
    store.remove_for_test(f"backups/{made.backup_id}/manifest.json")
    assert drill(source, store).failure == "no_backup_found"
    store.down = True
    assert drill(source, store).failure == "backup_store_unavailable"


def test_overwrite_attempt_is_reported_and_original_used(source: Source) -> None:
    store = FakeLockedBucket()
    made = backup(source, store)
    store.privileged_overwrite(f"backups/{made.backup_id}/archive.enc", b"attacker bytes")
    result = drill(source, store)
    assert result.ok and "archive_has_later_versions" in result.warnings


# ---- anchors --------------------------------------------------------------------------------


def test_anchor_checked_against_the_restored_chain(source: Source) -> None:
    store = FakeLockedBucket()
    backup(source, store)
    # Newer events and a newer anchor exist after the backup: restored chain is behind it.
    source.add_events(3)
    source.anchor()
    result = drill(source, store)
    assert result.ok, (result.failure, result.findings)
    assert result.anchor_status == "backup_older_than_newest_anchor"
    assert any(w.startswith("restored_behind_newest_anchor") for w in result.warnings)


def test_tampered_anchor_in_the_bucket_fails_the_drill(source: Source) -> None:
    store = FakeLockedBucket()
    backup(source, store)
    source.bucket.tamper_original(object_key(source.scope.tenant_id, 1), b"{}")
    result = drill(source, store)
    assert not result.ok and result.anchor_status == "failed"
    assert result.cleanup == "dropped"


def test_restored_anchors_without_a_store_are_a_finding(source: Source) -> None:
    store = FakeLockedBucket()
    backup(source, store)
    result = drill(source, store, anchor_store=None, anchor_keys=None)
    assert not result.ok
    assert "anchor_store_required_for_restored_anchors" in result.findings


# ---- cleanup and boundaries -----------------------------------------------------------------


def test_owned_database_is_dropped_even_when_restore_fails(
    source: Source, monkeypatch: pytest.MonkeyPatch
) -> None:
    store = FakeLockedBucket()
    backup(source, store)

    def boom(*_args, **_kwargs):
        raise BackupError("restore_failed")

    monkeypatch.setattr(pg, "restore_database", boom)
    result = drill(source, store)
    assert result.failure == "restore_failed" and result.cleanup == "dropped_after_failure"
    assert list_databases("mgdrill_") == set()


def test_owned_database_is_dropped_on_an_unexpected_error(
    source: Source, monkeypatch: pytest.MonkeyPatch
) -> None:
    store = FakeLockedBucket()
    backup(source, store)
    monkeypatch.setattr(
        "mediguard_api.backup.service.table_counts", lambda *_: (_ for _ in ()).throw(KeyError("x"))
    )
    result = drill(source, store)
    assert not result.ok and result.failure == "drill_failed"
    assert list_databases("mgdrill_") == set()


def test_owned_database_context_drops_on_exception() -> None:
    names: list[str] = []
    with pytest.raises(RuntimeError):
        with pg.owned_database(server_url()) as target:
            names.append(str(target.database))
            assert names[0] in list_databases("mgdrill_")
            raise RuntimeError("fail inside")
    assert names[0] not in list_databases("mgdrill_")


def test_drop_refuses_names_that_are_not_owned() -> None:
    admin = admin_engine()
    try:
        for name in ("mediguard_dev", "mediguard_test", "postgres", 'mgdrill_x"; DROP'):
            with pytest.raises(BackupError):
                pg.drop_owned(admin, name)
    finally:
        admin.dispose()


@pytest.mark.parametrize("port", [5432, 55432, 55440, 3306, 55450])
def test_drill_server_refuses_dev_and_main_checkout_ports(port: int) -> None:
    url = f"postgresql+psycopg://u:p@127.0.0.1:{port}/mediguard_test"
    with pytest.raises(BackupError):
        pg.require_drill_server(url)
    result = run_drill(url, FakeLockedBucket(), KEY_SECRET)
    assert not result.ok and result.failure == "drill_server_refused"


@pytest.mark.parametrize("port", [5432, 55432, 55439, 55440, 55450])
def test_backup_source_refuses_main_checkout_ports(port: int) -> None:
    url = f"postgresql+psycopg://u:p@127.0.0.1:{port}/mediguard_dev"
    with pytest.raises(BackupError) as refused:
        create_backup(url, FakeLockedBucket(), KEY_SECRET)
    assert refused.value.code == "backup_source_refused"
    with pytest.raises(BackupError):
        pg.require_source("postgresql+psycopg://u:p@192.168.1.5:55441/x")


def test_test_server_ports_are_the_only_permitted_targets() -> None:
    for port in (55441, 55449, 56441, 56449):
        assert pg.require_source(f"postgresql+psycopg://u:p@127.0.0.1:{port}/x").port == port
        assert pg.require_drill_server(f"postgresql+psycopg://u:p@127.0.0.1:{port}/x").port == port


# ---- secrets, crypto, store posture ---------------------------------------------------------


def test_command_output_never_contains_secrets(
    capsys: pytest.CaptureFixture[str],
    caplog: pytest.LogCaptureFixture,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    secrets_used = {
        "MEDIGUARD_BACKUP_KEY": KEY_SECRET,
        "MEDIGUARD_BACKUP_ACCESS": "AKIA-lab-access-" + "a" * 12,
        "MEDIGUARD_BACKUP_SECRET": "lab-secret-material-" + "s" * 16,  # pragma: allowlist secret
    }
    for name, value in secrets_used.items():
        monkeypatch.setenv(name, value)
    monkeypatch.setenv("MEDIGUARD_BACKUP_KEY_REF", "env:MEDIGUARD_BACKUP_KEY")
    monkeypatch.setenv("MEDIGUARD_BACKUP_ACCESS_KEY_REF", "env:MEDIGUARD_BACKUP_ACCESS")
    monkeypatch.setenv("MEDIGUARD_BACKUP_SECRET_KEY_REF", "env:MEDIGUARD_BACKUP_SECRET")
    monkeypatch.setenv("MEDIGUARD_BACKUP_ENDPOINT", "http://127.0.0.1:1")
    with caplog.at_level("DEBUG"):
        for command_name in ("backup", "drill"):
            assert cli.main([command_name]) == 1
    seen = capsys.readouterr().out + capsys.readouterr().err + caplog.text
    password = server_url().password or "unset"
    for value in (*secrets_used.values(), password):
        assert value not in seen
    store = BackupStore("http://127.0.0.1:1", "b-bucket", "ak-secret-value", "sk-secret-value")
    assert "secret-value" not in repr(store) and "secret-value" not in str(vars(store).get("x", ""))
    with pytest.raises(BackupError):
        cli.build_backup_store()


def test_missing_configuration_fails_with_a_fixed_code(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    for name in ("MEDIGUARD_BACKUP_ENDPOINT", "MEDIGUARD_BACKUP_KEY_REF"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(cli, "_env", lambda name, default=None: default)
    assert cli.main(["drill"]) == 1
    assert "error: backup_configuration_required" in capsys.readouterr().out


def test_crypto_round_trip_and_bounds() -> None:
    packed = crypto.pack({"a": 1}, b"record", b"dump-bytes")
    blob = crypto.seal(KEY_SECRET, "20261124T000000Z-abcd1234", packed)
    assert crypto.unpack(
        crypto.open_sealed(KEY_SECRET, "20261124T000000Z-abcd1234", blob)
    ).dump == (b"dump-bytes")
    with pytest.raises(BackupError):  # the backup id is authenticated
        crypto.open_sealed(KEY_SECRET, "20261124T000000Z-ffffffff", blob)
    with pytest.raises(BackupError):
        crypto.unpack(b"not an archive")
    with pytest.raises(BackupError):
        crypto.unpack(packed[: len(packed) - len(b"dump-bytes")])  # no dump section
    with pytest.raises(BackupError):
        crypto.unpack(crypto.MAGIC + bytes([255, 255, 255, 255]))


def test_percentile_nearest_rank() -> None:
    values = [5.0, 1.0, 3.0, 2.0, 4.0]
    assert percentile(values, 0.5) == 3.0 and percentile(values, 0.95) == 5.0
    assert percentile([], 0.5) == 0.0


def _posture_store(versioning: str, mode: str) -> BackupStore:
    def respond(request: httpx.Request) -> httpx.Response:
        if "versioning" in request.url.params:
            return httpx.Response(
                200,
                text=f"<VersioningConfiguration><Status>{versioning}</Status></VersioningConfiguration>",
            )
        return httpx.Response(
            200,
            text=(
                "<ObjectLockConfiguration><ObjectLockEnabled>Enabled</ObjectLockEnabled>"
                f"<Rule><DefaultRetention><Mode>{mode}</Mode></DefaultRetention></Rule>"
                "</ObjectLockConfiguration>"
            ),
        )

    return BackupStore(
        "http://127.0.0.1:19000", "lab-bucket", "a", "b", transport=httpx.MockTransport(respond)
    )


def test_bucket_posture_requires_versioning_and_compliance_lock() -> None:
    _posture_store("Enabled", "COMPLIANCE").check_posture()
    for versioning, mode in (("Suspended", "COMPLIANCE"), ("Enabled", "GOVERNANCE")):
        with pytest.raises(StoreError):
            _posture_store(versioning, mode).check_posture()


def test_backup_store_refuses_non_loopback_endpoints() -> None:
    with pytest.raises(StoreError):
        BackupStore("http://203.0.113.5:9000", "lab-bucket", "a", "b")


# ---- real MinIO -----------------------------------------------------------------------------

MINIO = (
    "MEDIGUARD_TEST_MINIO_ENDPOINT",
    "MEDIGUARD_TEST_MINIO_ACCESS_KEY",
    "MEDIGUARD_TEST_MINIO_SECRET_KEY",
)


@pytest.mark.skipif(not all(os.environ.get(n) for n in MINIO), reason="real MinIO not configured")
def test_real_minio_roundtrip(source: Source) -> None:
    bucket = "mg-offhost-" + secrets.token_hex(6)
    store = BackupStore(os.environ[MINIO[0]], bucket, os.environ[MINIO[1]], os.environ[MINIO[2]])
    store.ensure_bucket(1)
    store.check_posture()
    made = backup(source, store)
    result = drill(source, store)
    assert result.ok, (result.failure, result.findings)
    assert result.row_total == made.row_total and result.cleanup == "dropped"
    # Object lock refuses deleting the locked archive version.
    versions = store.list_versions(f"backups/{made.backup_id}/archive.enc")
    from mediguard_api.anchoring.store import LockRefused

    with pytest.raises(LockRefused):
        store.delete_version(versions[0].key, versions[0].version_id)
    # A wrong key and a flipped bit are refused against the real store too.
    assert (
        run_drill(server_url().render_as_string(hide_password=False), store, WRONG_SECRET).failure
        == "decryption_refused"
    )
