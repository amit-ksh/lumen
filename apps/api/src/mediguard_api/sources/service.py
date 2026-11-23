import hmac
from datetime import datetime
from uuid import UUID

from mediguard_contracts.fixture_catalog import approved_fixtures
from mediguard_contracts.pcap_catalog import ApprovedPcap, reviewed_pcap_input
from sqlalchemy import select
from sqlalchemy.orm import Session

from mediguard_api.audit.service import AuditActor, AuditMetadata, append_audit
from mediguard_api.errors import ApiError
from mediguard_api.retention.guards import require_active_source, require_configuration_window
from mediguard_api.sensors.models import CaptureMode
from mediguard_api.sensors.service import SensorIdentity
from mediguard_api.sources.models import SourceSession
from mediguard_api.sources.schemas import (
    PcapSourceRegister,
    RegistrationResult,
    SourceRegister,
    SourceView,
)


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


def register_pcap_source(
    session: Session,
    identity: SensorIdentity,
    payload: PcapSourceRegister,
    now: datetime,
    request_id: UUID,
) -> RegistrationResult:
    """Register a reviewed synthetic PCAP; every digest comes from the packaged catalog."""
    sensor, scope = identity.sensor, identity.scope
    if sensor.capture_mode != CaptureMode.PCAP_REPLAY:
        raise ApiError(409, "source_mode_unavailable", "Source mode is not enabled")
    try:
        approved: ApprovedPcap = reviewed_pcap_input(payload.catalog_id)[0]
    except (ValueError, OSError):
        raise ApiError(404, "source_input_unavailable", "Reviewed input is unavailable") from None
    previous = session.scalar(
        select(SourceSession).where(
            SourceSession.tenant_id == scope.tenant_id,
            SourceSession.sensor_id == sensor.id,
            SourceSession.fixture_id == approved.fixture_id,
            SourceSession.simulation_run_id == payload.simulation_run_id,
        )
    )
    if previous is not None:
        require_active_source(session, scope, previous.id)
        if not (
            previous.source_type == "zeek"
            and hmac.compare_digest(previous.manifest_sha256, approved.manifest_sha256)
            and hmac.compare_digest(previous.content_sha256, approved.content_sha256)
            and hmac.compare_digest(previous.pcap_sha256 or "", approved.pcap_sha256)
            and hmac.compare_digest(
                previous.zeek_runtime_digest or "", approved.zeek_runtime_digest
            )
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
        **approved.model_dump(exclude={"catalog_id"}),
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


def register_source(
    session: Session,
    identity: SensorIdentity,
    payload: SourceRegister | PcapSourceRegister,
    now: datetime,
    request_id: UUID,
) -> RegistrationResult:
    # The shared sensor authenticator holds tenant/credential/sensor locks until commit.
    if isinstance(payload, PcapSourceRegister):
        return register_pcap_source(session, identity, payload, now, request_id)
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
