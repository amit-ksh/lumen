from uuid import UUID, uuid4

import pytest
from mediguard_api.audit.service import verify_chain
from mediguard_api.db import transaction
from mediguard_api.inventory.schemas import SegmentCreate
from mediguard_api.inventory.service import create_segment
from mediguard_api.sensors.models import Sensor, SensorCredential, SensorHeartbeat
from mediguard_api.sensors.schemas import SensorCreate
from mediguard_api.sensors.service import create_sensor
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from tests.integration.sensor_support import SensorEnvironment

pytestmark = pytest.mark.postgres


@pytest.mark.parametrize(
    "target", ["segment", "sensor", "creator", "revoker", "one_current", "revocation_reason"]
)
def test_sensor_constraints_reject_foreign_parents_duplicate_key_or_partial_revocation(
    sensor_env: SensorEnvironment,
    target: str,
) -> None:
    env = sensor_env
    auth = env.auth
    proofs = auth.app.state.sensor_proofs
    with transaction(auth.engine) as session:
        segment = create_segment(
            session,
            auth.foreign_scope,
            auth.ids["foreign"],
            SegmentCreate(
                slug="foreign-sensor-a",
                name="Fictional",
                capture_scope="Synthetic foreign fixture only",
            ),
            auth.clock(),
            uuid4(),
        )
        foreign_segment = segment.id
        foreign_sensor = create_sensor(
            session,
            auth.foreign_scope,
            auth.ids["foreign"],
            SensorCreate(slug="foreign-fixture", name="Fictional", capture_segment_id=segment.id),
            proofs,
            auth.clock(),
            uuid4(),
        ).sensor.id
    with pytest.raises(IntegrityError), transaction(auth.engine) as session:
        if target == "segment":
            session.add(
                Sensor(
                    tenant_id=auth.scope.tenant_id,
                    capture_segment_id=foreign_segment,
                    slug="bad-foreign",
                    name="Fictional",
                    capture_mode="fixture",
                    created_at=auth.clock(),
                )
            )
        else:
            revoked = target in {"creator", "revoker", "revocation_reason"}
            session.add(
                SensorCredential(
                    tenant_id=auth.scope.tenant_id,
                    sensor_id=foreign_sensor if target == "sensor" else UUID(env.sensor["id"]),
                    token_hash=proofs.stored_hash("synthetic-test-value"),
                    key_id=proofs.key_id,
                    created_at=auth.clock(),
                    created_by_user_id=auth.ids["foreign"]
                    if target == "creator"
                    else auth.ids["admin"],
                    revoked_at=auth.clock() if revoked else None,
                    revoked_by_user_id=(
                        auth.ids["foreign"] if target == "revoker" else auth.ids["admin"]
                    )
                    if revoked
                    else None,
                    revocation_reason="Synthetic revocation fixture"
                    if revoked and target != "revocation_reason"
                    else None,
                )
            )
        session.flush()
    with transaction(auth.engine) as session:
        assert (
            session.scalar(
                select(func.count())
                .select_from(SensorCredential)
                .where(SensorCredential.tenant_id == auth.scope.tenant_id)
            )
            == 1
        )
        assert verify_chain(session, auth.scope).valid


def test_heartbeat_fk_binds_credential_to_same_sensor_not_just_same_tenant(
    sensor_env: SensorEnvironment,
) -> None:
    env = sensor_env
    auth = env.auth
    with transaction(auth.engine) as session:
        other = create_sensor(
            session,
            auth.scope,
            auth.ids["admin"],
            SensorCreate(
                slug="second-fixture", name="Fictional", capture_segment_id=UUID(env.segment["id"])
            ),
            auth.app.state.sensor_proofs,
            auth.clock(),
            uuid4(),
        )
        wrong_credential = auth.app.state.sensor_proofs.locate(
            other.token.get_secret_value()
        ).credential_id
    with pytest.raises(IntegrityError), transaction(auth.engine) as session:
        session.add(
            SensorHeartbeat(
                tenant_id=auth.scope.tenant_id,
                sensor_id=UUID(env.sensor["id"]),
                credential_id=wrong_credential,
                heartbeat_id=uuid4(),
                sequence=1,
                request_hash="0" * 64,
                received_at=auth.clock(),
                reported_capture_state="unknown",
            )
        )
        session.flush()
    with transaction(auth.engine) as session:
        assert (
            session.scalar(
                select(func.count())
                .select_from(SensorHeartbeat)
                .where(SensorHeartbeat.tenant_id == auth.scope.tenant_id)
            )
            == 0
        )
