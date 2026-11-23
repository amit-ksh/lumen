import hmac
from datetime import datetime
from uuid import UUID

from mediguard_contracts.fixture_catalog import approved_fixtures
from sqlalchemy import select
from sqlalchemy.orm import Session

from mediguard_api.audit.service import AuditActor, AuditMetadata, append_audit
from mediguard_api.errors import ApiError
from mediguard_api.retention.guards import require_active_source, require_configuration_window
from mediguard_api.sensors.models import CaptureMode
from mediguard_api.sensors.service import SensorIdentity
from mediguard_api.sources.models import SourceSession
from mediguard_api.sources.schemas import RegistrationResult, SourceRegister, SourceView


def owned_source(session: Session, identity: SensorIdentity, source_id: UUID) -> SourceSession:
    source = session.scalar(
        select(SourceSession).where(
            SourceSession.tenant_id == identity.scope.tenant_id,
            SourceSession.sensor_id == identity.sensor.id,
            SourceSession.id == source_id,
        )
    )
    if source is None:
        raise ApiError(404, "not_found", "Resource not found")
    require_active_source(session, identity.scope, source.id)
    require_configuration_window(
        session,
        identity.scope,
        source.capture_segment_id,
        source.synthetic_start_at,
        source.synthetic_end_at,
    )
    return source


def register_source(
    session: Session,
    identity: SensorIdentity,
    payload: SourceRegister,
    now: datetime,
    request_id: UUID,
) -> RegistrationResult:
    # The shared sensor authenticator holds tenant/credential/sensor locks until commit.
    sensor, scope = identity.sensor, identity.scope
    if sensor.capture_mode != CaptureMode.FIXTURE:
        raise ApiError(409, "source_mode_unavailable", "Source mode is not enabled")
    previous = session.scalar(
        select(SourceSession).where(
            SourceSession.tenant_id == scope.tenant_id,
            SourceSession.sensor_id == sensor.id,
            SourceSession.fixture_id == payload.fixture_id,
            SourceSession.simulation_run_id == payload.simulation_run_id,
        )
    )
    if previous is not None:
        require_active_source(session, scope, previous.id)
        if not (
            hmac.compare_digest(previous.manifest_sha256, payload.manifest_sha256)
            and hmac.compare_digest(previous.content_sha256, payload.content_sha256)
        ):
            raise ApiError(
                409, "source_identity_conflict", "Source identity conflicts with prior data"
            )
        require_configuration_window(
            session,
            scope,
            previous.capture_segment_id,
            previous.synthetic_start_at,
            previous.synthetic_end_at,
        )
        return RegistrationResult(outcome="existing", source=SourceView.model_validate(previous))
    approved = next(
        (item for item in approved_fixtures() if item.fixture_id == payload.fixture_id), None
    )
    if approved is None:
        raise ApiError(404, "source_input_unavailable", "Reviewed input is unavailable")
    if not (
        hmac.compare_digest(approved.manifest_sha256, payload.manifest_sha256)
        and hmac.compare_digest(approved.content_sha256, payload.content_sha256)
    ):
        raise ApiError(
            409, "source_manifest_conflict", "Input does not match the reviewed manifest"
        )
    if now < sensor.created_at or now < identity.credential.created_at:
        raise ApiError(503, "clock_not_ready", "Server clock is not ready")
    require_configuration_window(
        session,
        scope,
        sensor.capture_segment_id,
        approved.synthetic_start_at,
        approved.synthetic_end_at,
    )
    source = SourceSession(
        tenant_id=scope.tenant_id,
        sensor_id=sensor.id,
        capture_segment_id=sensor.capture_segment_id,
        created_credential_id=identity.credential.id,
        simulation_run_id=payload.simulation_run_id,
        created_at=now,
        **approved.model_dump(),
    )
    session.add(source)
    session.flush()
    append_audit(
        session,
        scope,
        actor=AuditActor(actor_type="system"),
        action="source.registered",
        resource_type="source_session",
        resource_id=source.id,
        request_id=request_id,
        metadata=AuditMetadata(reason_code="synthetic_test"),
    )
    return RegistrationResult(outcome="registered", source=SourceView.model_validate(source))
