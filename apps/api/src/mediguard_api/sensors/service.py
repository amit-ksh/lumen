import hashlib
import hmac
import json
from dataclasses import dataclass
from datetime import datetime
from typing import Literal, cast
from uuid import UUID, uuid4

from pydantic import SecretStr
from sqlalchemy import Select, select
from sqlalchemy.orm import Session

from mediguard_api.audit.service import AuditAction, AuditActor, AuditMetadata, append_audit
from mediguard_api.auth.session_service import lock_tenant
from mediguard_api.detection.gap_queue import schedule_enrollment, schedule_heartbeat
from mediguard_api.errors import ApiError
from mediguard_api.inventory.models import CaptureSegment
from mediguard_api.inventory.service import current_version, writable_segment
from mediguard_api.sensors.models import Sensor, SensorCredential, SensorHeartbeat
from mediguard_api.sensors.proofs import SensorLocator, SensorProofs
from mediguard_api.sensors.schemas import (
    ContactHealth,
    CredentialChange,
    HeartbeatAck,
    HeartbeatDiagnostics,
    HeartbeatRequest,
    SensorCreate,
    SensorPatch,
    SensorView,
)
from mediguard_api.sources.models import SourceSession
from mediguard_api.tenancy.repository import TenantScope
from mediguard_api.tenancy.service import require_active


@dataclass(frozen=True)
class IssuedSensor:
    sensor: Sensor
    token: SecretStr


@dataclass(frozen=True)
class SensorIdentity:
    scope: TenantScope
    sensor: Sensor
    credential: SensorCredential


def contact_health(sensor: Sensor, now: datetime) -> ContactHealth:
    age = (now - (sensor.last_seen_at or sensor.created_at)).total_seconds()
    if age < 0:
        return ContactHealth(
            state="unknown", reason="server_clock_uncertain", heartbeat_age_seconds=None
        )
    if sensor.last_seen_at is None:
        return ContactHealth(
            state="unknown" if age <= 180 else "stale",
            reason="awaiting_first_heartbeat" if age <= 180 else "never_seen_overdue",
            heartbeat_age_seconds=None,
        )
    return ContactHealth(
        state="recent" if age <= 180 else "stale",
        reason="recent_contact" if age <= 180 else "heartbeat_overdue",
        heartbeat_age_seconds=age,
    )


def registry_query(
    scope: TenantScope,
) -> Select[Sensor, str, SensorCredential, SensorHeartbeat, str]:
    latest_provenance = (
        select(SourceSession.provenance)
        .where(
            SourceSession.tenant_id == scope.tenant_id,
            SourceSession.sensor_id == Sensor.id,
        )
        .order_by(SourceSession.created_at.desc(), SourceSession.id.desc())
        .limit(1)
        .scalar_subquery()
    )
    return (
        select(
            Sensor,
            CaptureSegment.capture_scope,
            SensorCredential,
            SensorHeartbeat,
            latest_provenance,
        )
        .join(
            CaptureSegment,
            (CaptureSegment.id == Sensor.capture_segment_id)
            & (CaptureSegment.tenant_id == scope.tenant_id),
        )
        .outerjoin(
            SensorCredential,
            (SensorCredential.sensor_id == Sensor.id)
            & (SensorCredential.tenant_id == scope.tenant_id)
            & SensorCredential.revoked_at.is_(None),
        )
        .outerjoin(
            SensorHeartbeat,
            (SensorHeartbeat.sensor_id == Sensor.id)
            & (SensorHeartbeat.tenant_id == scope.tenant_id)
            & (SensorHeartbeat.sequence == Sensor.heartbeat_sequence),
        )
        .where(Sensor.tenant_id == scope.tenant_id)
    )


def project_sensor(
    sensor: Sensor,
    capture_scope: str,
    credential: SensorCredential | None,
    heartbeat: SensorHeartbeat | None,
    source_provenance: str | None,
    proofs: SensorProofs | None,
    now: datetime,
) -> SensorView:
    status: Literal["active", "revoked", "key_unavailable", "rotation_required"] = "revoked"
    if credential is not None:
        status = (
            "key_unavailable"
            if proofs is None
            else (
                "active"
                if proofs.key_status(credential.key_id) == "current"
                else "rotation_required"
            )
        )
    diagnostics = (
        None
        if heartbeat is None or heartbeat.reported_capture_state is None
        else HeartbeatDiagnostics(
            forwarder_version=heartbeat.forwarder_version,
            zeek_version=heartbeat.zeek_version,
            reported_capture_state=heartbeat.reported_capture_state,
            capture_drops=heartbeat.capture_drops,
            pending_records=heartbeat.pending_records,
        )
    )
    health = contact_health(sensor, now)
    if credential is not None and now < credential.created_at:
        health = ContactHealth(
            state="unknown", reason="server_clock_uncertain", heartbeat_age_seconds=None
        )
    return SensorView(
        id=sensor.id,
        tenant_id=sensor.tenant_id,
        slug=sensor.slug,
        name=sensor.name,
        capture_segment_id=sensor.capture_segment_id,
        capture_scope=capture_scope,
        capture_mode=sensor.capture_mode,
        sensor_interface=sensor.sensor_interface,
        version=sensor.version,
        created_at=sensor.created_at,
        last_seen_at=sensor.last_seen_at,
        heartbeat_sequence=sensor.heartbeat_sequence,
        credential_status=status,
        health=health,
        reported_diagnostics=diagnostics,
        source_provenance=cast(
            Literal["hand_authored_synthetic", "reviewed_synthetic_pcap"] | None,
            source_provenance,
        ),
    )


def view_sensor(
    session: Session,
    scope: TenantScope,
    sensor_id: UUID,
    proofs: SensorProofs | None,
    now: datetime,
) -> SensorView:
    row = session.execute(registry_query(scope).where(Sensor.id == sensor_id)).one_or_none()
    if row is None:
        raise ApiError(404, "not_found", "Resource not found")
    return project_sensor(*row, proofs, now)


def find_sensor(session: Session, scope: TenantScope, sensor_id: UUID) -> Sensor:
    row = session.scalar(
        select(Sensor).where(Sensor.tenant_id == scope.tenant_id, Sensor.id == sensor_id)
    )
    if row is None:
        raise ApiError(404, "not_found", "Resource not found")
    return row


def audit_change(
    session: Session,
    scope: TenantScope,
    actor: UUID,
    action: AuditAction,
    sensor_id: UUID,
    request_id: UUID,
) -> None:
    append_audit(
        session,
        scope,
        actor=AuditActor(actor_type="user", user_id=actor),
        action=action,
        resource_type="sensor",
        resource_id=sensor_id,
        request_id=request_id,
        metadata=AuditMetadata(),
    )


def issue_credential(
    session: Session,
    scope: TenantScope,
    sensor: Sensor,
    actor: UUID,
    proofs: SensorProofs,
    now: datetime,
    *,
    credential_id: UUID | None = None,
    prepared_token: SecretStr | None = None,
) -> IssuedSensor:
    credential_id = credential_id or uuid4()
    token = (
        prepared_token.get_secret_value()
        if prepared_token is not None
        else proofs.issue(scope.tenant_id, sensor.id, credential_id)
    )
    if proofs.locate(token) != SensorLocator(scope.tenant_id, sensor.id, credential_id):
        raise ValueError("Invalid prepared sensor credential")
    session.add(
        SensorCredential(
            id=credential_id,
            tenant_id=scope.tenant_id,
            sensor_id=sensor.id,
            token_hash=proofs.stored_hash(token),
            key_id=proofs.key_id,
            created_at=now,
            created_by_user_id=actor,
        )
    )
    session.flush()
    return IssuedSensor(sensor, SecretStr(token))


def create_sensor(
    session: Session,
    scope: TenantScope,
    actor: UUID,
    payload: SensorCreate,
    proofs: SensorProofs,
    now: datetime,
    request_id: UUID,
    *,
    sensor_id: UUID | None = None,
    credential_id: UUID | None = None,
    prepared_token: SecretStr | None = None,
) -> IssuedSensor:
    lock_tenant(session, scope, write=True)
    writable_segment(session, scope, payload.capture_segment_id)
    sensor = Sensor(
        id=sensor_id or uuid4(), tenant_id=scope.tenant_id, **payload.model_dump(), created_at=now
    )
    session.add(sensor)
    session.flush()
    issued = issue_credential(
        session,
        scope,
        sensor,
        actor,
        proofs,
        now,
        credential_id=credential_id,
        prepared_token=prepared_token,
    )
    audit_change(session, scope, actor, "sensor.created", sensor.id, request_id)
    schedule_enrollment(session, sensor, now)
    return issued


def rename_sensor(
    session: Session,
    scope: TenantScope,
    actor: UUID,
    sensor_id: UUID,
    payload: SensorPatch,
    request_id: UUID,
) -> Sensor:
    lock_tenant(session, scope, write=True)
    sensor = find_sensor(session, scope, sensor_id)
    current_version(sensor.version, payload.version)
    if sensor.name != payload.name:
        sensor.name = payload.name
        sensor.version += 1
        audit_change(session, scope, actor, "sensor.updated", sensor.id, request_id)
    return sensor


def revoke_current(
    session: Session, scope: TenantScope, sensor: Sensor, actor: UUID, rationale: str, now: datetime
) -> bool:
    row = session.scalar(
        select(SensorCredential).where(
            SensorCredential.tenant_id == scope.tenant_id,
            SensorCredential.sensor_id == sensor.id,
            SensorCredential.revoked_at.is_(None),
        )
    )
    if now < sensor.created_at or (sensor.last_seen_at is not None and now < sensor.last_seen_at):
        raise ApiError(503, "clock_not_ready", "Server clock is not ready")
    if row is None:
        return False
    if now < row.created_at:
        raise ApiError(503, "clock_not_ready", "Server clock is not ready")
    row.revoked_at, row.revoked_by_user_id, row.revocation_reason = now, actor, rationale
    session.flush()  # Release the partial unique slot before adding the new credential.
    return True


def rotate_credential(
    session: Session,
    scope: TenantScope,
    actor: UUID,
    sensor_id: UUID,
    payload: CredentialChange,
    proofs: SensorProofs,
    now: datetime,
    request_id: UUID,
) -> IssuedSensor:
    lock_tenant(session, scope, write=True)
    sensor = find_sensor(session, scope, sensor_id)
    current_version(sensor.version, payload.version)
    revoke_current(session, scope, sensor, actor, payload.rationale, now)
    sensor.version += 1
    issued = issue_credential(session, scope, sensor, actor, proofs, now)
    audit_change(session, scope, actor, "sensor.token_rotated", sensor.id, request_id)
    return issued


def revoke_credential(
    session: Session,
    scope: TenantScope,
    actor: UUID,
    sensor_id: UUID,
    payload: CredentialChange,
    now: datetime,
    request_id: UUID,
) -> Sensor:
    lock_tenant(session, scope, write=True)
    sensor = find_sensor(session, scope, sensor_id)
    current_version(sensor.version, payload.version)
    if revoke_current(session, scope, sensor, actor, payload.rationale, now):
        sensor.version += 1
        audit_change(session, scope, actor, "sensor.token_revoked", sensor.id, request_id)
    return sensor


def authenticate_sensor(
    session: Session, proofs: SensorProofs, locator: SensorLocator, raw: str
) -> SensorIdentity:
    scope = TenantScope(locator.tenant_id)
    lock_tenant(session, scope, write=True)
    credential = session.scalar(
        select(SensorCredential)
        .where(
            SensorCredential.tenant_id == scope.tenant_id,
            SensorCredential.sensor_id == locator.sensor_id,
            SensorCredential.id == locator.credential_id,
        )
        .with_for_update()
    )
    if (
        credential is None
        or credential.revoked_at is not None
        or not proofs.verify_stored(raw, credential.key_id, credential.token_hash)
    ):
        raise ApiError(401, "sensor_unauthenticated", "Sensor authentication required")
    sensor = session.scalar(
        select(Sensor)
        .where(Sensor.tenant_id == scope.tenant_id, Sensor.id == locator.sensor_id)
        .with_for_update()
    )
    if sensor is None:
        raise ApiError(401, "sensor_unauthenticated", "Sensor authentication required")
    # After the token proof, so an unauthenticated caller cannot probe tenant state.
    require_active(session, scope)
    return SensorIdentity(scope, sensor, credential)


def accept_heartbeat(
    session: Session, identity: SensorIdentity, payload: HeartbeatRequest, now: datetime
) -> HeartbeatAck:
    scope, sensor = identity.scope, identity.sensor
    canonical = json.dumps(
        payload.model_dump(mode="json", exclude={"heartbeat_id"}),
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=True,
    ).encode("utf-8")
    request_hash = hashlib.sha256(canonical).hexdigest()
    previous = session.scalar(
        select(SensorHeartbeat).where(
            SensorHeartbeat.tenant_id == scope.tenant_id,
            SensorHeartbeat.sensor_id == sensor.id,
            SensorHeartbeat.heartbeat_id == payload.heartbeat_id,
        )
    )
    if previous is not None:
        if not hmac.compare_digest(previous.request_hash, request_hash):
            raise ApiError(409, "heartbeat_key_conflict", "Heartbeat key conflicts with prior data")
        return HeartbeatAck(
            sensor_id=sensor.id,
            heartbeat_id=payload.heartbeat_id,
            received_at=previous.received_at,
            outcome="duplicate",
        )
    if (
        now < sensor.created_at
        or now < identity.credential.created_at
        or (sensor.last_seen_at is not None and now < sensor.last_seen_at)
    ):
        raise ApiError(503, "clock_not_ready", "Server clock is not ready")
    receipt = SensorHeartbeat(
        tenant_id=scope.tenant_id,
        sensor_id=sensor.id,
        credential_id=identity.credential.id,
        heartbeat_id=payload.heartbeat_id,
        sequence=sensor.heartbeat_sequence + 1,
        request_hash=request_hash,
        received_at=now,
        previous_received_at=sensor.last_seen_at,
        **payload.model_dump(exclude={"heartbeat_id", "schema_version"}),
    )
    sensor.last_seen_at = now
    sensor.heartbeat_sequence += 1
    session.add(receipt)
    session.flush()
    schedule_heartbeat(session, sensor, receipt)
    return HeartbeatAck(
        sensor_id=sensor.id, heartbeat_id=payload.heartbeat_id, received_at=now, outcome="accepted"
    )
