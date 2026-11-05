import secrets
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from threading import Event
from time import sleep
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from mediguard_api.audit.service import verify_chain
from mediguard_api.auth.models import Role, User
from mediguard_api.auth.passwords import Passwords
from mediguard_api.baselines.models import Baseline, BaselineRevision
from mediguard_api.baselines.schemas import BaselinePublish
from mediguard_api.baselines.service import effective_baseline, publish_baseline
from mediguard_api.db import transaction
from mediguard_api.demo.bundle import (
    CREDENTIAL_ID,
    SEGMENT_ID,
    SENSOR_ID,
    SYNTHETIC_EPOCH,
    TENANT_ID,
    TENANT_SLUG,
    decode_bundle,
    generate_bundle,
    resource_id,
)
from mediguard_api.demo.models import DemoSeedRun
from mediguard_api.demo.private_files import read_private, write_private_once
from mediguard_api.demo.service import PROFILES, SeedError, provision_demo, seed_with_delivery
from mediguard_api.inventory.models import Device, DeviceMapping, MappingRevision
from mediguard_api.main import create_app
from mediguard_api.sensors.models import Sensor, SensorCredential, SensorHeartbeat
from mediguard_api.sensors.proofs import SensorProofs
from mediguard_api.settings import Settings
from mediguard_api.tenancy.models import Tenant
from mediguard_api.tenancy.repository import TenantScope, create_tenant
from sqlalchemy import event, func, select, text, update
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

pytestmark = pytest.mark.postgres


@dataclass
class DemoCase:
    engine: Engine
    path: Path
    proofs: SensorProofs
    passwords: Passwords
    target: str
    now: datetime

    def run(self) -> str:
        with transaction(self.engine) as session:
            return seed_with_delivery(
                session, self.path, self.proofs, self.passwords, self.target, self.now
            )


@pytest.fixture(scope="module")
def demo_passwords() -> Passwords:
    return Passwords()


@pytest.fixture
def demo_case(pg_engine: Engine, tmp_path: Path, demo_passwords: Passwords) -> DemoCase:
    return DemoCase(
        pg_engine,
        tmp_path / "private-demo" / "credentials.json",
        SensorProofs(secrets.token_hex(32)),
        demo_passwords,
        secrets.token_hex(32),
        datetime(2026, 11, 5, 12, tzinfo=UTC),
    )


@pytest.mark.parametrize("fresh_instance", [1, 2])
def test_fresh_seed_stable_ids_real_login_and_sensor_authority(
    demo_case: DemoCase, fresh_instance: int
) -> None:
    case = demo_case
    assert case.run() == "created"
    bundle = decode_bundle(read_private(case.path))
    with transaction(case.engine) as session:
        assert set(session.scalars(select(User.id).where(User.tenant_id == TENANT_ID))) == {
            resource_id("user:" + role.value) for role in Role
        }
        assert set(
            session.scalars(select(Device.asset_tag).where(Device.tenant_id == TENANT_ID))
        ) == {"DEV-PM-01", "DEV-IP-01", "DEV-VENT-01"}
        assert set(session.scalars(select(Device.id).where(Device.tenant_id == TENANT_ID))) == {
            resource_id("device:" + tag) for tag in ["DEV-PM-01", "DEV-IP-01", "DEV-VENT-01"]
        }
        assert session.scalar(select(Sensor.id).where(Sensor.tenant_id == TENANT_ID)) == SENSOR_ID
        assert (
            session.scalar(
                select(SensorCredential.id).where(SensorCredential.tenant_id == TENANT_ID)
            )
            == CREDENTIAL_ID
        )
        assert (
            session.scalar(
                select(func.count())
                .select_from(MappingRevision)
                .where(MappingRevision.tenant_id == TENANT_ID)
            )
            == 3
        )
        assert (
            session.scalar(
                select(func.count())
                .select_from(SensorHeartbeat)
                .where(SensorHeartbeat.tenant_id == TENANT_ID)
            )
            == 0
        )
        assert verify_chain(session, TenantScope(TENANT_ID)).valid
    settings = Settings(
        _env_file=None,
        app_env="test",
        api_allowed_hosts=["testserver"],
        session_cookie_secure=False,
        session_secret=secrets.token_hex(32),
        sensor_token_pepper=secrets.token_hex(32),
    )
    app = create_app(settings, engine=case.engine)
    app.state.sensor_proofs = case.proofs
    app.state.auth.clock = lambda: case.now
    with TestClient(app) as client:
        for role in Role:
            client.cookies.clear()
            logged = client.post(
                "/api/v1/auth/login",
                headers={"Origin": "http://127.0.0.1:3000"},
                json={
                    "tenant_slug": TENANT_SLUG,
                    "username": role.value,
                    "password": bundle.passwords[role].get_secret_value(),
                },
            )
            assert logged.status_code == 200 and logged.json()["user"]["role"] == role.value
            assert len(client.get("/api/v1/devices").json()["items"]) == 3
        received = client.post(
            "/api/v1/sensor/heartbeat",
            headers={"Authorization": "Bearer " + bundle.sensor_token.get_secret_value()},
            json={"heartbeat_id": str(uuid4())},
        )
        assert received.status_code == 200 and received.json()["sensor_id"] == str(SENSOR_ID)
    assert fresh_instance in {1, 2}


def test_repeat_seed_preserves_edits_revocation_hashes_and_other_tenant(
    demo_case: DemoCase,
) -> None:
    case = demo_case
    assert case.run() == "created"
    before = read_private(case.path)
    other = uuid4()
    with transaction(case.engine) as session:
        create_tenant(
            session, tenant_id=other, slug="other-synthetic", display_name="Other fictional lab"
        )
        session.execute(
            update(Device)
            .where(Device.tenant_id == TENANT_ID, Device.id == resource_id("device:DEV-PM-01"))
            .values(name="Operator edited fictional label", version=2)
        )
        session.execute(
            update(User)
            .where(User.tenant_id == TENANT_ID, User.id == resource_id("user:analyst"))
            .values(active=False, version=2)
        )
        credential = session.scalar(
            select(SensorCredential).where(
                SensorCredential.tenant_id == TENANT_ID, SensorCredential.id == CREDENTIAL_ID
            )
        )
        credential.revoked_at = case.now
        credential.revoked_by_user_id = resource_id("user:admin")
        credential.revocation_reason = "Synthetic operator revocation"
        hashes = list(
            session.scalars(
                select(User.password_hash).where(User.tenant_id == TENANT_ID).order_by(User.id)
            )
        )
        audit_count = verify_chain(session, TenantScope(TENANT_ID)).checked_count
    # A managed key change must not make repeat seed reset operator data.
    case.proofs = SensorProofs(secrets.token_hex(32))
    assert case.run() == "already_applied" and read_private(case.path) == before
    with transaction(case.engine) as session:
        assert (
            session.scalar(
                select(Device.name).where(
                    Device.tenant_id == TENANT_ID, Device.id == resource_id("device:DEV-PM-01")
                )
            )
            == "Operator edited fictional label"
        )
        assert (
            session.scalar(
                select(User.active).where(
                    User.tenant_id == TENANT_ID, User.id == resource_id("user:analyst")
                )
            )
            is False
        )
        assert (
            session.scalar(
                select(SensorCredential.revoked_at).where(
                    SensorCredential.tenant_id == TENANT_ID, SensorCredential.id == CREDENTIAL_ID
                )
            )
            == case.now
        )
        assert (
            list(
                session.scalars(
                    select(User.password_hash).where(User.tenant_id == TENANT_ID).order_by(User.id)
                )
            )
            == hashes
        )
        assert session.scalar(select(Tenant.id).where(Tenant.id == other)) == other
        assert verify_chain(session, TenantScope(TENANT_ID)).checked_count == audit_count


@pytest.mark.parametrize("failure", ["before_commit", "after_commit"])
def test_seed_commit_failure_or_response_loss_reuses_same_bundle(
    demo_case: DemoCase, failure: str
) -> None:
    case = demo_case
    if failure == "before_commit":
        with Session(case.engine, expire_on_commit=False) as session:

            def fail_commit(session):
                raise RuntimeError("synthetic commit interruption")

            event.listen(session, "before_commit", fail_commit)
            with pytest.raises(RuntimeError), session.begin():
                seed_with_delivery(
                    session, case.path, case.proofs, case.passwords, case.target, case.now
                )
        with transaction(case.engine) as session:
            assert session.scalar(select(Tenant.id).where(Tenant.id == TENANT_ID)) is None
        expected = "created"
    else:
        assert case.run() == "created"
        expected = "already_applied"
    before = read_private(case.path)
    assert case.run() == expected and read_private(case.path) == before
    assert case.run() == "already_applied"


def test_concurrent_seed_has_one_run_and_one_delivery(demo_case: DemoCase) -> None:
    case = demo_case
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: case.run(), range(2)))
    assert sorted(results) == ["already_applied", "created"]
    with transaction(case.engine) as session:
        assert (
            session.scalar(
                select(func.count())
                .select_from(DemoSeedRun)
                .where(DemoSeedRun.tenant_id == TENANT_ID)
            )
            == 2
        )
        assert (
            session.scalar(
                select(func.count())
                .select_from(SensorCredential)
                .where(SensorCredential.tenant_id == TENANT_ID)
            )
            == 1
        )


def test_seed_contention_longer_than_db_lock_timeout_keeps_one_durable_delivery(
    demo_case: DemoCase,
):
    from mediguard_api.demo.service import SEED_LOCK_KEY

    case = demo_case
    waiting = Event()

    def seed():
        with transaction(case.engine) as session:
            session.execute(text("SET LOCAL lock_timeout = '20ms'"))
            waiting.set()
            return seed_with_delivery(
                session, case.path, case.proofs, case.passwords, case.target, case.now
            )

    with case.engine.connect() as blocker:
        blocker.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": SEED_LOCK_KEY})
        with ThreadPoolExecutor(max_workers=1) as pool:
            future = pool.submit(seed)
            assert waiting.wait(5)
            sleep(0.15)
            blocker.rollback()
            assert future.result(timeout=30) == "created"
    assert case.run() == "already_applied"
    assert read_private(case.path)


def test_seed_busy_deadline_preserves_transaction_and_does_not_write_bundle(
    demo_case: DemoCase, monkeypatch
):
    from mediguard_api.demo import service

    case = demo_case
    ticks = iter([100.0, 131.0])
    monkeypatch.setattr(service, "monotonic", lambda: next(ticks))
    with case.engine.connect() as blocker:
        blocker.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": service.SEED_LOCK_KEY})
        with transaction(case.engine) as session:
            with pytest.raises(SeedError, match="seed_busy"):
                seed_with_delivery(
                    session, case.path, case.proofs, case.passwords, case.target, case.now
                )
            assert session.scalar(text("SELECT 1")) == 1
        blocker.rollback()
    assert not case.path.exists()


@pytest.mark.parametrize(
    "state", ["wrong_target", "wrong_key", "corrupt", "missing_after_commit", "wrong_after_commit"]
)
def test_bad_or_lost_bundle_never_resets_existing_resources(
    demo_case: DemoCase, state: str
) -> None:
    case = demo_case
    if state in {"missing_after_commit", "wrong_after_commit"}:
        assert case.run() == "created"
        if state == "missing_after_commit":
            # Owned test path only; simulates loss without deleting database records.
            case.path.unlink()
        else:
            case.path.write_bytes(generate_bundle(case.proofs, case.target).delivery_bytes())
    else:
        content = generate_bundle(
            SensorProofs(secrets.token_hex(32)) if state == "wrong_key" else case.proofs,
            secrets.token_hex(32) if state == "wrong_target" else case.target,
        ).delivery_bytes()
        write_private_once(case.path, b"{broken" if state == "corrupt" else content)
    with pytest.raises((SeedError, ValueError)):
        case.run()
    with transaction(case.engine) as session:
        count = session.scalar(
            select(func.count()).select_from(User).where(User.tenant_id == TENANT_ID)
        )
        assert count == (3 if state.endswith("after_commit") else 0)


def test_existing_demo_collision_is_not_adopted_or_overwritten(demo_case: DemoCase) -> None:
    case = demo_case
    with transaction(case.engine) as session:
        create_tenant(
            session, tenant_id=TENANT_ID, slug=TENANT_SLUG, display_name="Preexisting operator work"
        )
    with pytest.raises(SeedError, match="existing_demo_conflict"):
        case.run()
    assert not case.path.exists()
    with transaction(case.engine) as session:
        assert (
            session.scalar(select(Tenant.display_name).where(Tenant.id == TENANT_ID))
            == "Preexisting operator work"
        )


def test_phase_markers_can_share_initial_delivery_without_reissuing_secrets(
    demo_case: DemoCase,
) -> None:
    case = demo_case
    assert case.run() == "created"
    original = read_private(case.path)
    bundle = decode_bundle(original)
    from mediguard_api.demo.bundle import SYNTHETIC_EPOCH

    with transaction(case.engine) as session:
        session.add(
            DemoSeedRun(
                tenant_id=TENANT_ID,
                seed_version="future-v1",
                bundle_id=bundle.bundle_id,
                bundle_digest=bundle.digest(),
                synthetic_epoch=SYNTHETIC_EPOCH,
                applied_at=case.now,
            )
        )
    assert case.run() == "already_applied" and read_private(case.path) == original
    with transaction(case.engine) as session:
        assert (
            session.scalar(
                select(func.count())
                .select_from(DemoSeedRun)
                .where(DemoSeedRun.tenant_id == TENANT_ID)
            )
            == 3
        )
        assert (
            session.scalar(
                select(func.count())
                .select_from(SensorCredential)
                .where(SensorCredential.tenant_id == TENANT_ID)
            )
            == 1
        )


def test_file_delivery_failure_has_no_partial_database_seed(
    demo_case: DemoCase, monkeypatch: pytest.MonkeyPatch
) -> None:
    from mediguard_api.demo import service

    case = demo_case

    def fail_write(*args):
        raise OSError("synthetic storage failure")

    with monkeypatch.context() as patch:
        patch.setattr(service, "write_private_once", fail_write)
        with pytest.raises(OSError):
            case.run()
    with transaction(case.engine) as session:
        assert session.scalar(select(Tenant.id).where(Tenant.id == TENANT_ID)) is None
    assert case.run() == "created"


def initial_only(case: DemoCase):
    bundle = generate_bundle(case.proofs, case.target)
    write_private_once(case.path, bundle.delivery_bytes())
    with transaction(case.engine) as session:
        assert (
            provision_demo(session, bundle, case.proofs, case.passwords, case.target, case.now)
            == "created"
        )
    return bundle


def test_new_baseline_phase_reuses_initial_bundle_and_stable_peer_scoped_policy(demo_case):
    case = demo_case
    initial_only(case)
    original = read_private(case.path)
    assert case.run() == "created" and read_private(case.path) == original
    assert case.run() == "already_applied"
    with transaction(case.engine) as session:
        for tag, *_ in PROFILES:
            context = effective_baseline(
                session,
                TenantScope(TENANT_ID),
                resource_id("device:" + tag),
                SEGMENT_ID,
                SYNTHETIC_EPOCH,
            )
            assert context.status == "active"
            assert context.baseline_id == resource_id("baseline:" + tag)
            assert context.selected.id == resource_id("baseline-revision:" + tag)
            assert context.selected.recorded_at == SYNTHETIC_EPOCH
            services = context.selected.services
            assert all(item.peer_address is not None and item.service is None for item in services)
            assert {item.port for item in services} == (
                {8443} if tag == "DEV-IP-01" else {443, 123}
            )
        assert verify_chain(session, TenantScope(TENANT_ID)).valid


@pytest.mark.parametrize("conflict", ["device", "mapping", "admin", "operator_policy"])
def test_new_phase_refuses_changed_inventory_or_existing_operator_policy(demo_case, conflict):
    case = demo_case
    initial_only(case)
    original = read_private(case.path)
    with transaction(case.engine) as session:
        if conflict == "operator_policy":
            publish_baseline(
                session,
                TenantScope(TENANT_ID),
                resource_id("user:admin"),
                resource_id("device:DEV-PM-01"),
                SEGMENT_ID,
                BaselinePublish(
                    expected_version=0,
                    rationale="Reviewed fictional operator policy",
                    peers=[],
                    services=[],
                ),
                case.now,
                uuid4(),
            )
        else:
            model, identifier = {
                "device": (Device, resource_id("device:DEV-PM-01")),
                "mapping": (DeviceMapping, resource_id("mapping:DEV-PM-01")),
                "admin": (User, resource_id("user:admin")),
            }[conflict]
            session.execute(
                update(model)
                .where(model.tenant_id == TENANT_ID, model.id == identifier)
                .values(version=2)
            )
        before = verify_chain(session, TenantScope(TENANT_ID)).checked_count
    with pytest.raises(SeedError, match="baseline.*conflict"):
        case.run()
    assert read_private(case.path) == original
    with transaction(case.engine) as session:
        assert verify_chain(session, TenantScope(TENANT_ID)).checked_count == before
        assert (
            session.scalar(
                select(DemoSeedRun.seed_version).where(
                    DemoSeedRun.tenant_id == TENANT_ID, DemoSeedRun.seed_version == "baseline-v1"
                )
            )
            is None
        )
        assert session.scalar(
            select(func.count()).select_from(Baseline).where(Baseline.tenant_id == TENANT_ID)
        ) == (1 if conflict == "operator_policy" else 0)


def test_repeat_phase_preserves_operator_retirement_and_credentials(demo_case):
    case = demo_case
    assert case.run() == "created"
    original = read_private(case.path)
    with transaction(case.engine) as session:
        retired = publish_baseline(
            session,
            TenantScope(TENANT_ID),
            resource_id("user:admin"),
            resource_id("device:DEV-PM-01"),
            SEGMENT_ID,
            BaselinePublish(
                expected_version=1,
                state="retired",
                rationale="Reviewed fictional policy retirement",
                peers=[],
                services=[],
            ),
            case.now,
            uuid4(),
        )
        count = verify_chain(session, TenantScope(TENANT_ID)).checked_count
    assert case.run() == "already_applied" and read_private(case.path) == original
    with transaction(case.engine) as session:
        context = effective_baseline(
            session, TenantScope(TENANT_ID), resource_id("device:DEV-PM-01"), SEGMENT_ID, case.now
        )
        assert context.reason == "retired" and context.selected.id == retired.id
        assert verify_chain(session, TenantScope(TENANT_ID)).checked_count == count


def test_missing_initial_baseline_identity_is_not_recreated(demo_case):
    case = demo_case
    assert case.run() == "created"
    # A privileged rewrite simulates damage; normal interface exposes no revision deletion.
    with transaction(case.engine) as session:
        session.execute(
            update(BaselineRevision)
            .where(
                BaselineRevision.tenant_id == TENANT_ID,
                BaselineRevision.id == resource_id("baseline-revision:DEV-PM-01"),
            )
            .values(version=2)
        )
    with pytest.raises(SeedError, match="incomplete_existing_baseline_seed"):
        case.run()
