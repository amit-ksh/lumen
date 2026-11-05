from datetime import datetime
from ipaddress import ip_address
from pathlib import Path
from time import monotonic, sleep
from typing import Literal
from uuid import UUID, uuid4

from sqlalchemy import or_, select, text
from sqlalchemy.orm import Session

from mediguard_api.audit.service import AuditActor, AuditMetadata, append_audit
from mediguard_api.auth.models import Role, User
from mediguard_api.auth.passwords import Passwords
from mediguard_api.auth.service import provision_user
from mediguard_api.auth.session_service import lock_tenant
from mediguard_api.baselines.models import Baseline, BaselineRevision
from mediguard_api.baselines.schemas import BaselinePublish
from mediguard_api.baselines.service import publish_baseline
from mediguard_api.db import MIGRATION_HEAD
from mediguard_api.demo.bundle import (
    CREDENTIAL_ID,
    SEED_VERSION,
    SEGMENT_ID,
    SENSOR_ID,
    SYNTHETIC_EPOCH,
    TENANT_ID,
    TENANT_SLUG,
    SeedBundle,
    decode_bundle,
    generate_bundle,
    resource_id,
)
from mediguard_api.demo.models import DemoSeedRun
from mediguard_api.demo.private_files import read_private, write_private_once
from mediguard_api.inventory.models import (
    CaptureSegment,
    Device,
    DeviceMapping,
    IdentityConfidence,
    MappingRevision,
)
from mediguard_api.inventory.schemas import DeviceCreate, MappingCreate, SegmentCreate
from mediguard_api.inventory.service import create_device, create_mapping, create_segment
from mediguard_api.sensors.models import CaptureMode, Sensor, SensorCredential
from mediguard_api.sensors.proofs import SensorProofs
from mediguard_api.sensors.schemas import SensorCreate
from mediguard_api.sensors.service import create_sensor
from mediguard_api.tenancy.models import Tenant
from mediguard_api.tenancy.repository import TenantScope, create_tenant

PROFILES = (
    ("DEV-PM-01", "Patient Monitor Demo", "patient_monitor", "192.0.2.11"),
    ("DEV-IP-01", "Infusion Pump Demo", "infusion_pump", "192.0.2.12"),
    ("DEV-VENT-01", "Ventilator Demo", "ventilator", "192.0.2.13"),
)


class SeedError(Exception):
    pass


SEED_LOCK_KEY = 7215839104501
SEED_LOCK_TIMEOUT_SECONDS = 30.0


def lock_seed(session: Session) -> None:
    """Bounded contention without aborting a transaction on DB lock_timeout."""
    deadline = monotonic() + SEED_LOCK_TIMEOUT_SECONDS
    while not session.scalar(
        text("SELECT pg_try_advisory_xact_lock(:key)"), {"key": SEED_LOCK_KEY}
    ):
        remaining = deadline - monotonic()
        if remaining <= 0:
            raise SeedError("seed_busy")
        sleep(min(0.05, remaining))


type DemoEntity = (
    type[User]
    | type[CaptureSegment]
    | type[Device]
    | type[DeviceMapping]
    | type[MappingRevision]
    | type[Sensor]
    | type[SensorCredential]
)


def verify_identities(session: Session) -> None:
    required: list[tuple[DemoEntity, tuple[UUID, ...]]] = [
        (User, tuple(resource_id("user:" + role.value) for role in Role)),
        (CaptureSegment, (SEGMENT_ID,)),
        (Device, tuple(resource_id("device:" + item[0]) for item in PROFILES)),
        (DeviceMapping, tuple(resource_id("mapping:" + item[0]) for item in PROFILES)),
        (MappingRevision, tuple(resource_id("revision:" + item[0]) for item in PROFILES)),
        (Sensor, (SENSOR_ID,)),
        (SensorCredential, (CREDENTIAL_ID,)),
    ]
    for model, expected in required:
        actual = set(
            session.scalars(
                select(model.id).where(model.tenant_id == TENANT_ID, model.id.in_(expected))
            )
        )
        if actual != set(expected):
            raise SeedError("incomplete_existing_seed")


def provision_demo(
    session: Session,
    bundle: SeedBundle,
    proofs: SensorProofs,
    passwords: Passwords,
    database_key: str,
    now: datetime,
) -> Literal["created", "already_applied"]:
    existing = session.scalar(
        select(DemoSeedRun).where(
            DemoSeedRun.tenant_id == TENANT_ID, DemoSeedRun.seed_version == SEED_VERSION
        )
    )
    if bundle.database_key != database_key:
        raise SeedError("bundle_target_mismatch")
    if existing is not None:
        if (
            existing.bundle_id != bundle.bundle_id
            or existing.bundle_digest != bundle.digest()
            or existing.synthetic_epoch != SYNTHETIC_EPOCH
        ):
            raise SeedError("bundle_conflict")
        verify_identities(session)
        return "already_applied"
    bundle.verify(proofs, database_key)
    collision = session.scalar(
        select(Tenant.id).where(or_(Tenant.id == TENANT_ID, Tenant.slug == TENANT_SLUG))
    )
    if collision is not None:
        raise SeedError("existing_demo_conflict")
    scope = TenantScope(TENANT_ID)
    create_tenant(
        session, tenant_id=TENANT_ID, slug=TENANT_SLUG, display_name="MediGuard Synthetic Lab"
    )
    append_audit(
        session,
        scope,
        actor=AuditActor(actor_type="system"),
        action="tenant.created",
        resource_type="tenant",
        resource_id=TENANT_ID,
        request_id=uuid4(),
        metadata=AuditMetadata(reason_code="demo_seed"),
    )
    for role in Role:
        provision_user(
            session,
            scope,
            actor=AuditActor(actor_type="system"),
            user_id=resource_id("user:" + role.value),
            username=role.value,
            display_name="Fictional Demo " + role.value.title(),
            password_hash=passwords.hash(bundle.passwords[role].get_secret_value()),
            role=role,
            request_id=uuid4(),
        )
    actor = resource_id("user:admin")
    create_segment(
        session,
        scope,
        actor,
        SegmentCreate(
            slug="lab-segment-a",
            name="Fictional lab segment A",
            capture_scope="Synthetic fixture metadata only; no live capture coverage",
        ),
        SYNTHETIC_EPOCH,
        uuid4(),
        segment_id=SEGMENT_ID,
    )
    for tag, name, profile, address in PROFILES:
        device_id = resource_id("device:" + tag)
        create_device(
            session,
            scope,
            actor,
            DeviceCreate.model_validate(
                {
                    "asset_tag": tag,
                    "name": name,
                    "profile": profile,
                    "description": "Fictional network-behavior example; no clinical simulation",
                }
            ),
            SYNTHETIC_EPOCH,
            uuid4(),
            device_id=device_id,
        )
        create_mapping(
            session,
            scope,
            actor,
            MappingCreate(
                device_id=device_id,
                capture_segment_id=SEGMENT_ID,
                address=ip_address(address),
                identity_confidence=IdentityConfidence.HIGH,
                effective_from=SYNTHETIC_EPOCH,
                rationale="Reviewed fictional static mapping for synthetic fixture scenarios",
            ),
            SYNTHETIC_EPOCH,
            uuid4(),
            mapping_id=resource_id("mapping:" + tag),
            revision_id=resource_id("revision:" + tag),
        )
    create_sensor(
        session,
        scope,
        actor,
        SensorCreate(
            slug="fixture-sensor-01",
            name="Replay Sensor 01",
            capture_segment_id=SEGMENT_ID,
            capture_mode=CaptureMode.FIXTURE,
            sensor_interface="fixture-jsonl",
        ),
        proofs,
        now,
        uuid4(),
        sensor_id=SENSOR_ID,
        credential_id=CREDENTIAL_ID,
        prepared_token=bundle.sensor_token,
    )
    session.add(
        DemoSeedRun(
            tenant_id=TENANT_ID,
            seed_version=SEED_VERSION,
            bundle_id=bundle.bundle_id,
            bundle_digest=bundle.digest(),
            synthetic_epoch=SYNTHETIC_EPOCH,
            applied_at=now,
        )
    )
    session.flush()
    return "created"


def seed_with_delivery(
    session: Session,
    path: Path,
    proofs: SensorProofs,
    passwords: Passwords,
    database_key: str,
    now: datetime,
) -> Literal["created", "already_applied"]:
    if not session.in_transaction():
        raise SeedError("transaction_required")
    if now.tzinfo is None or now.utcoffset() is None or now < SYNTHETIC_EPOCH:
        raise SeedError("clock_not_ready")
    lock_seed(session)
    if list(session.execute(text("SELECT version_num FROM alembic_version")).scalars()) != [
        MIGRATION_HEAD
    ]:
        raise SeedError("schema_not_ready")
    existing = session.scalar(
        select(DemoSeedRun).where(
            DemoSeedRun.tenant_id == TENANT_ID, DemoSeedRun.seed_version == SEED_VERSION
        )
    )
    if path.exists():
        bundle = decode_bundle(read_private(path, durable=True))
    elif existing is not None:
        raise SeedError("bundle_missing")
    else:
        if (
            session.scalar(
                select(Tenant.id).where(or_(Tenant.id == TENANT_ID, Tenant.slug == TENANT_SLUG))
            )
            is not None
        ):
            raise SeedError("existing_demo_conflict")
        bundle = generate_bundle(proofs, database_key)
        write_private_once(path, bundle.delivery_bytes())
    initial = provision_demo(session, bundle, proofs, passwords, database_key, now)
    policies_created = provision_baselines(session, bundle, now)
    return "created" if initial == "created" or policies_created else "already_applied"


def provision_baselines(session: Session, bundle: SeedBundle, now: datetime) -> bool:
    """Data-only phase; never adopt/overwrite an operator baseline or reissue credentials."""
    scope = TenantScope(TENANT_ID)
    lock_tenant(session, scope, write=True)
    marker = session.scalar(
        select(DemoSeedRun).where(
            DemoSeedRun.tenant_id == TENANT_ID, DemoSeedRun.seed_version == "baseline-v1"
        )
    )
    if marker is not None:
        if (
            marker.bundle_id != bundle.bundle_id
            or marker.bundle_digest != bundle.digest()
            or marker.synthetic_epoch != SYNTHETIC_EPOCH
        ):
            raise SeedError("baseline_bundle_conflict")
        for tag, *_ in PROFILES:
            parent = session.scalar(
                select(Baseline).where(
                    Baseline.tenant_id == TENANT_ID,
                    Baseline.id == resource_id("baseline:" + tag),
                    Baseline.device_id == resource_id("device:" + tag),
                    Baseline.capture_segment_id == SEGMENT_ID,
                )
            )
            initial_revision_id = session.scalar(
                select(BaselineRevision.id).where(
                    BaselineRevision.tenant_id == TENANT_ID,
                    BaselineRevision.baseline_id == resource_id("baseline:" + tag),
                    BaselineRevision.id == resource_id("baseline-revision:" + tag),
                    BaselineRevision.version == 1,
                )
            )
            if parent is None or initial_revision_id is None:
                raise SeedError("incomplete_existing_baseline_seed")
        return False
    admin_id = resource_id("user:admin")
    admin = session.scalar(select(User).where(User.tenant_id == TENANT_ID, User.id == admin_id))
    if admin is None or not admin.active or admin.role is not Role.ADMIN or admin.version != 1:
        raise SeedError("baseline_inventory_conflict")
    device_ids = tuple(resource_id("device:" + item[0]) for item in PROFILES)
    if (
        session.scalar(
            select(Baseline.id)
            .where(Baseline.tenant_id == TENANT_ID, Baseline.device_id.in_(device_ids))
            .limit(1)
        )
        is not None
    ):
        raise SeedError("existing_baseline_conflict")
    # Check all inputs before writing any policy. Tenant lock excludes ordinary concurrent edits.
    for tag, _, _, address in PROFILES:
        device = session.scalar(
            select(Device).where(
                Device.tenant_id == TENANT_ID, Device.id == resource_id("device:" + tag)
            )
        )
        mapping = session.scalar(
            select(DeviceMapping).where(
                DeviceMapping.tenant_id == TENANT_ID,
                DeviceMapping.id == resource_id("mapping:" + tag),
            )
        )
        revision = session.scalar(
            select(MappingRevision).where(
                MappingRevision.tenant_id == TENANT_ID,
                MappingRevision.id == resource_id("revision:" + tag),
            )
        )
        if (
            device is None
            or device.version != 1
            or device.archived_at is not None
            or device.created_at != SYNTHETIC_EPOCH
            or mapping is None
            or mapping.version != 1
            or revision is None
            or revision.version != 1
            or str(revision.address) != address
            or revision.effective_from != SYNTHETIC_EPOCH
            or revision.effective_until is not None
            or revision.state.value != "active"
        ):
            raise SeedError("baseline_inventory_conflict")
    for tag, *_ in PROFILES:
        peers = (
            [("198.51.100.40", "Fictional management", "tcp", 8443)]
            if tag == "DEV-IP-01"
            else [
                ("198.51.100.20", "Fictional collector", "tcp", 443),
                ("198.51.100.30", "Fictional time source", "udp", 123),
            ]
        )
        policy = BaselinePublish.model_validate(
            {
                "expected_version": 0,
                "rationale": "Explicit fictional initial policy for synthetic fixture scenarios",
                "effective_from": SYNTHETIC_EPOCH,
                "peers": [{"address": address, "label": label} for address, label, _, _ in peers],
                "services": [
                    {"peer_address": address, "transport": transport, "port": port}
                    for address, _, transport, port in peers
                ],
            }
        )
        publish_baseline(
            session,
            scope,
            admin_id,
            resource_id("device:" + tag),
            SEGMENT_ID,
            policy,
            SYNTHETIC_EPOCH,
            uuid4(),
            baseline_id=resource_id("baseline:" + tag),
            revision_id=resource_id("baseline-revision:" + tag),
        )
    session.add(
        DemoSeedRun(
            tenant_id=TENANT_ID,
            seed_version="baseline-v1",
            bundle_id=bundle.bundle_id,
            bundle_digest=bundle.digest(),
            synthetic_epoch=SYNTHETIC_EPOCH,
            applied_at=now,
        )
    )
    session.flush()
    return True
