from uuid import UUID, uuid4

import pytest
from mediguard_api.audit.service import verify_chain
from mediguard_api.db import transaction
from mediguard_api.inventory.models import Device, DeviceMapping, MappingRevision
from mediguard_api.inventory.schemas import DeviceCreate, MappingCreate, SegmentCreate
from mediguard_api.inventory.service import create_device, create_mapping, create_segment
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError

from tests.integration.inventory_support import InventoryEnvironment

pytestmark = pytest.mark.postgres


@pytest.mark.parametrize("target", ["device", "segment", "mapping", "actor"])
def test_composite_tenant_fks_reject_each_foreign_parent(
    inventory_env: InventoryEnvironment,
    target: str,
) -> None:
    env = inventory_env
    auth = env.auth
    with transaction(auth.engine) as session:
        foreign_segment = create_segment(
            session,
            auth.foreign_scope,
            auth.ids["foreign"],
            SegmentCreate(
                slug="foreign-a", name="Fictional", capture_scope="Synthetic foreign fixtures"
            ),
            auth.clock(),
            uuid4(),
        ).id
        foreign_device = create_device(
            session,
            auth.foreign_scope,
            auth.ids["foreign"],
            DeviceCreate(asset_tag="FOREIGN-01", name="Fictional", profile="other"),
            auth.clock(),
            uuid4(),
        ).id
        foreign_mapping = create_mapping(
            session,
            auth.foreign_scope,
            auth.ids["foreign"],
            MappingCreate(
                device_id=foreign_device,
                capture_segment_id=foreign_segment,
                address="192.0.2.10",
                identity_confidence="high",
                effective_from=auth.clock(),
                rationale="Synthetic foreign fixture",
            ),
            auth.clock(),
            uuid4(),
        ).id
    with pytest.raises(IntegrityError), transaction(auth.engine) as session:
        if target in {"device", "segment"}:
            session.add(
                DeviceMapping(
                    tenant_id=auth.scope.tenant_id,
                    device_id=foreign_device if target == "device" else UUID(env.device["id"]),
                    capture_segment_id=foreign_segment
                    if target == "segment"
                    else UUID(env.segment["id"]),
                    created_at=auth.clock(),
                )
            )
        else:
            session.add(
                MappingRevision(
                    tenant_id=auth.scope.tenant_id,
                    mapping_id=foreign_mapping if target == "mapping" else UUID(env.mapping["id"]),
                    actor_user_id=auth.ids["foreign"] if target == "actor" else auth.ids["admin"],
                    version=2,
                    address="192.0.2.10",
                    identity_confidence="high",
                    state="active",
                    effective_from=auth.clock(),
                    recorded_at=auth.clock(),
                    rationale="Synthetic foreign-parent rejection",
                )
            )
        session.flush()
    with transaction(auth.engine) as session:
        assert (
            session.scalar(
                select(func.count())
                .select_from(DeviceMapping)
                .where(DeviceMapping.tenant_id == auth.scope.tenant_id)
            )
            == 1
        )
        assert (
            session.scalar(
                select(func.count())
                .select_from(MappingRevision)
                .where(MappingRevision.tenant_id == auth.scope.tenant_id)
            )
            == 1
        )
        assert verify_chain(session, auth.scope).valid


def test_archive_reason_cannot_bypass_constraint_with_sql_null(
    inventory_env: InventoryEnvironment,
) -> None:
    env = inventory_env
    with pytest.raises(IntegrityError), transaction(env.auth.engine) as session:
        session.execute(
            update(Device)
            .where(
                Device.tenant_id == env.auth.scope.tenant_id, Device.id == UUID(env.device["id"])
            )
            .values(archived_at=env.auth.clock(), archive_reason=None)
        )
    with transaction(env.auth.engine) as session:
        row = session.scalar(
            select(Device).where(
                Device.tenant_id == env.auth.scope.tenant_id, Device.id == UUID(env.device["id"])
            )
        )
        assert row.archived_at is None


def test_referenced_device_cannot_be_cascade_deleted(inventory_env: InventoryEnvironment) -> None:
    env = inventory_env
    with pytest.raises(IntegrityError), transaction(env.auth.engine) as session:
        session.execute(
            Device.__table__.delete().where(
                Device.tenant_id == env.auth.scope.tenant_id, Device.id == UUID(env.device["id"])
            )
        )
