"""Lab-only seed for the QNX bedside simulator (ADR-0065 point 4, `mg.py seed-qnx-lab`).

Adds to the existing synthetic-lab tenant (run `seed-demo` first): a virtual capture segment, one
synthetic device with a static mapping for the QEMU guest address, a baseline of its normal
lab peers and ports, a lab tap sensor with its own credential file, and both opt-ins (workspace
and sensor) that the server requires before it accepts a `qnx_lab_tap` source. Idempotent: a
second run changes nothing. No event, heartbeat or alert is created here.
"""

import hashlib
import json
from datetime import UTC, datetime
from ipaddress import ip_address
from pathlib import Path
from typing import Literal
from uuid import uuid4

from pydantic import SecretStr
from sqlalchemy import select, text
from sqlalchemy.orm import Session, undefer

from lumen_api.audit.service import AuditActor, AuditMetadata, append_audit
from lumen_api.auth.models import Role, User
from lumen_api.auth.session_service import lock_tenant
from lumen_api.baselines.models import Baseline
from lumen_api.baselines.schemas import BaselinePublish
from lumen_api.baselines.service import publish_baseline
from lumen_api.db import MIGRATION_HEAD, database_engine, transaction
from lumen_api.demo.__main__ import delivery_path, validate_target
from lumen_api.demo.bundle import SYNTHETIC_EPOCH, TENANT_ID, resource_id
from lumen_api.demo.models import DemoSeedRun
from lumen_api.demo.private_files import read_private, write_private_once
from lumen_api.demo.service import SeedError, lock_seed
from lumen_api.inventory.models import Device, IdentityConfidence
from lumen_api.inventory.schemas import DeviceCreate, MappingCreate, SegmentCreate
from lumen_api.inventory.service import create_device, create_mapping, create_segment
from lumen_api.sensors.models import CaptureMode, Sensor
from lumen_api.sensors.proofs import SensorLocator, SensorProofs
from lumen_api.sensors.schemas import SensorCreate
from lumen_api.sensors.service import create_sensor
from lumen_api.settings import Settings
from lumen_api.tenancy.models import Tenant
from lumen_api.tenancy.repository import TenantScope
from lumen_api.workspace.models import WorkspaceSettings

PHASE = "qnx-lab-v1"
DEVICE_ADDRESS = "10.0.2.15"
DEVICE_TAG = "DEV-QNX-SIM-01"
DEVICE_NAME = "QNX bedside simulator (lab)"
SEGMENT_ID = resource_id("qnx-lab:segment")
DEVICE_ID = resource_id("qnx-lab:device")
SENSOR_ID = resource_id("qnx-lab:sensor")
CREDENTIAL_ID = resource_id("qnx-lab:sensor-initial-credential")
BASELINE_ID = resource_id("qnx-lab:baseline")
# Normal lab peers (QEMU user-mode network: 10.0.2.2 host, 10.0.2.3 resolver). tcp/22 is the
# operator's own deploy channel into the guest: lab administration rather than device behaviour,
# so it is deliberately NOT in the baseline. A tap window that includes the ssh channel therefore
# raises NET-002 for tcp/22; the demo script keeps ssh control traffic out of the tap window.
PEERS = (
    ("10.0.2.2", "Lab central station (QEMU host)"),
    ("10.0.2.3", "Lab resolver (QEMU user-mode network)"),
)
SERVICES = (
    ("10.0.2.2", "udp", 5683),
    ("10.0.2.2", "tcp", 7400),
    ("10.0.2.2", "udp", 123),
    ("10.0.2.3", "udp", 53),
    ("10.0.2.2", "udp", 53),
)
# Per Zeek connection record; normal telemetry is about 48 header-derived bytes per datagram.
CONNECTION_BYTE_LIMIT = 32_768


def provision(
    session: Session, token_hash: str, proofs: SensorProofs, token: str, now: datetime
) -> Literal["created", "already_applied"]:
    if not session.in_transaction():
        raise SeedError("transaction_required")
    lock_seed(session)
    versions = list(session.execute(text("SELECT version_num FROM alembic_version")).scalars())
    if versions != [MIGRATION_HEAD]:
        raise SeedError("schema_not_ready")
    scope = TenantScope(TENANT_ID)
    lock_tenant(session, scope, write=True)
    admin_id = resource_id("user:admin")
    admin = session.scalar(select(User).where(User.tenant_id == TENANT_ID, User.id == admin_id))
    if (
        session.scalar(select(Tenant.id).where(Tenant.id == TENANT_ID)) is None
        or admin is None
        or admin.role is not Role.ADMIN
    ):
        raise SeedError("demo_seed_required")
    marker = session.scalar(
        select(DemoSeedRun).where(
            DemoSeedRun.tenant_id == TENANT_ID, DemoSeedRun.seed_version == PHASE
        )
    )
    if marker is not None:
        if marker.bundle_digest != token_hash:
            raise SeedError("bundle_conflict")
        sensor_id = session.scalar(
            select(Sensor.id).where(Sensor.tenant_id == TENANT_ID, Sensor.id == SENSOR_ID)
        )
        device_id = session.scalar(
            select(Device.id).where(Device.tenant_id == TENANT_ID, Device.id == DEVICE_ID)
        )
        if sensor_id is None or device_id is None:
            raise SeedError("incomplete_existing_seed")
        return "already_applied"
    if proofs.locate(token) != SensorLocator(TENANT_ID, SENSOR_ID, CREDENTIAL_ID):
        raise SeedError("bundle_target_mismatch")
    create_segment(
        session,
        scope,
        admin_id,
        SegmentCreate(
            slug="qnx-lab-tap",
            name="QNX lab virtual tap segment",
            capture_scope=(
                "Lab QEMU guest netdev only, header-only sanitized metadata; "
                "no real interface and no packet payload"
            ),
        ),
        SYNTHETIC_EPOCH,
        uuid4(),
        segment_id=SEGMENT_ID,
    )
    create_device(
        session,
        scope,
        admin_id,
        DeviceCreate.model_validate(
            {
                "asset_tag": DEVICE_TAG,
                "name": DEVICE_NAME,
                "profile": "other",
                "description": (
                    "Synthetic QNX 8.0 bedside-device simulator in a lab VM; "
                    "not a medical device, no clinical meaning"
                ),
            }
        ),
        SYNTHETIC_EPOCH,
        uuid4(),
        device_id=DEVICE_ID,
    )
    create_mapping(
        session,
        scope,
        admin_id,
        MappingCreate(
            device_id=DEVICE_ID,
            capture_segment_id=SEGMENT_ID,
            address=ip_address(DEVICE_ADDRESS),
            identity_confidence=IdentityConfidence.HIGH,
            effective_from=SYNTHETIC_EPOCH,
            rationale="Static guest address of the lab QEMU user-mode network",
        ),
        SYNTHETIC_EPOCH,
        uuid4(),
        mapping_id=resource_id("qnx-lab:mapping"),
        revision_id=resource_id("qnx-lab:mapping-revision"),
    )
    existing = session.scalar(
        select(Baseline.id).where(Baseline.tenant_id == TENANT_ID, Baseline.device_id == DEVICE_ID)
    )
    if existing is not None:
        raise SeedError("existing_baseline_conflict")
    publish_baseline(
        session,
        scope,
        admin_id,
        DEVICE_ID,
        SEGMENT_ID,
        BaselinePublish.model_validate(
            {
                "expected_version": 0,
                "rationale": "Normal lab peers and ports of the QNX bedside simulator",
                "effective_from": SYNTHETIC_EPOCH,
                "peers": [{"address": address, "label": label} for address, label in PEERS],
                "services": [
                    {"peer_address": address, "transport": transport, "port": port}
                    for address, transport, port in SERVICES
                ],
                "connection_byte_limit": str(CONNECTION_BYTE_LIMIT),
            }
        ),
        SYNTHETIC_EPOCH,
        uuid4(),
        baseline_id=BASELINE_ID,
        revision_id=resource_id("qnx-lab:baseline-revision"),
    )
    create_sensor(
        session,
        scope,
        admin_id,
        SensorCreate(
            slug="qnx-tap-sensor-01",
            name="QNX lab tap sensor 01",
            capture_segment_id=SEGMENT_ID,
            capture_mode=CaptureMode.PCAP_REPLAY,
            sensor_interface="qemu-filter-dump-sanitized",
        ),
        proofs,
        now,
        uuid4(),
        sensor_id=SENSOR_ID,
        credential_id=CREDENTIAL_ID,
        prepared_token=SecretStr(token),
    )
    sensor = session.scalar(
        select(Sensor)
        .options(undefer(Sensor.qnx_lab_tap_opt_in))
        .where(Sensor.tenant_id == TENANT_ID, Sensor.id == SENSOR_ID)
    )
    assert sensor is not None
    sensor.qnx_lab_tap_opt_in = True
    sensor.version += 1
    workspace = session.scalar(
        select(WorkspaceSettings).where(WorkspaceSettings.tenant_id == TENANT_ID)
    )
    if workspace is None:
        tenant = session.scalar(select(Tenant).where(Tenant.id == TENANT_ID))
        assert tenant is not None
        workspace = WorkspaceSettings(
            tenant_id=TENANT_ID,
            display_label=tenant.display_name,
            version=1,
            updated_by=admin_id,
            updated_at=now,
        )
        session.add(workspace)
    else:
        workspace.version += 1
        workspace.updated_by, workspace.updated_at = admin_id, now
    workspace.qnx_lab_tap_enabled = True
    session.flush()
    append_audit(
        session,
        scope,
        actor=AuditActor(actor_type="system"),
        action="sensor.updated",
        resource_type="sensor",
        resource_id=SENSOR_ID,
        request_id=uuid4(),
        metadata=AuditMetadata(fields_changed=("qnx_lab_tap_opt_in",)),
    )
    append_audit(
        session,
        scope,
        actor=AuditActor(actor_type="system"),
        action="settings.updated",
        resource_type="workspace_settings",
        resource_id=TENANT_ID,
        request_id=uuid4(),
        metadata=AuditMetadata(fields_changed=("qnx_lab_tap_enabled",)),
    )
    session.add(
        DemoSeedRun(
            tenant_id=TENANT_ID,
            seed_version=PHASE,
            bundle_id=resource_id("qnx-lab:bundle"),
            bundle_digest=token_hash,
            synthetic_epoch=SYNTHETIC_EPOCH,
            applied_at=now,
        )
    )
    session.flush()
    return "created"


def main() -> int:
    engine = None
    try:
        settings = Settings()
        validate_target(settings)
        path = delivery_path(Path.cwd().resolve(), "qnx-lab")
        assert settings.database_url is not None and settings.sensor_token_pepper is not None
        proofs = SensorProofs(settings.sensor_token_pepper.get_secret_value())
        if path.exists():
            token = json.loads(read_private(path))["sensor_token"]
        else:
            token = proofs.issue(TENANT_ID, SENSOR_ID, CREDENTIAL_ID)
        token_hash = hashlib.sha256(token.encode("ascii")).hexdigest()
        engine = database_engine(settings.database_url.get_secret_value())
        with transaction(engine) as session:
            actual = session.execute(
                text("SELECT current_user, current_database(), current_schema()")
            ).one()
            if tuple(actual) != ("lumen", "lumen_dev", "public"):
                raise SeedError("developer_database_required")
            result = provision(session, token_hash, proofs, token, datetime.now(UTC))
            if not path.exists():
                write_private_once(
                    path,
                    json.dumps(
                        {"schema_version": 1, "sensor_token": token}, sort_keys=True
                    ).encode(),
                )
        print("seed_status:", result)
        print("credentials_file:", path)
        print("synthetic_only: true; lab tap opt-ins enabled; no heartbeat/event/alert created")
        return 0
    except Exception:
        # Never echo DSNs, tokens or raw exception text.
        print("error: qnx_lab_seed_failed")
        print("help: run seed-demo first; see docs/qnx-lab.md (Lumen pipeline)")
        return 1
    finally:
        if engine is not None:
            engine.dispose()


if __name__ == "__main__":
    raise SystemExit(main())
