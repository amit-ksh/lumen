"""Issue, list, revoke and check sensor client certificates (ADR-0053)."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from mediguard_api.audit.service import AuditActor, AuditMetadata, append_audit
from mediguard_api.auth.session_service import lock_tenant
from mediguard_api.errors import ApiError
from mediguard_api.sensors import pki
from mediguard_api.sensors.certificate_models import SensorCertificate
from mediguard_api.sensors.certificate_schemas import (
    CertificateIssue,
    CertificateRevoke,
    CertificateView,
)
from mediguard_api.sensors.service import SensorIdentity, find_sensor
from mediguard_api.tenancy.repository import TenantScope

MAX_CERTIFICATES_PER_SENSOR = 20
REFUSAL = "Sensor certificate refused"


def validity_of(row: SensorCertificate, now: datetime) -> str:
    if row.state == "revoked":
        return "revoked"
    if now < row.not_before:
        return "not_yet_valid"
    return "expired" if now > row.not_after else "valid"


def project(row: SensorCertificate, now: datetime) -> CertificateView:
    return CertificateView.model_validate(
        {
            "id": row.id,
            "sensor_id": row.sensor_id,
            "fingerprint": row.fingerprint,
            "serial": row.serial,
            "key_algorithm": row.key_algorithm,
            "not_before": row.not_before,
            "not_after": row.not_after,
            "state": row.state,
            "validity": validity_of(row, now),
            "created_at": row.created_at,
            "revoked_at": row.revoked_at,
            "revocation_reason": row.revocation_reason,
        }
    )


def list_certificates(
    session: Session, scope: TenantScope, sensor_id: UUID, now: datetime
) -> list[CertificateView]:
    find_sensor(session, scope, sensor_id)
    rows = session.scalars(
        select(SensorCertificate)
        .where(
            SensorCertificate.tenant_id == scope.tenant_id, SensorCertificate.sensor_id == sensor_id
        )
        .order_by(SensorCertificate.created_at.desc(), SensorCertificate.id)
        .limit(MAX_CERTIFICATES_PER_SENSOR * 5)
    )
    return [project(row, now) for row in rows]


def issue_certificate(
    session: Session,
    scope: TenantScope,
    actor: UUID,
    sensor_id: UUID,
    payload: CertificateIssue,
    ca: pki.IssuingCa | None,
    now: datetime,
    request_id: UUID,
) -> tuple[CertificateView, str]:
    lock_tenant(session, scope, write=True)
    sensor = find_sensor(session, scope, sensor_id)
    if ca is None:
        raise ApiError(503, "ca_unavailable", "The lab certificate authority is not configured")
    try:
        csr, info = pki.parse_csr(payload.csr_pem)
    except pki.PkiError as error:
        raise ApiError(422, "csr_rejected", f"Certificate request refused ({error})") from None
    live = session.scalars(
        select(SensorCertificate.id).where(
            SensorCertificate.tenant_id == scope.tenant_id,
            SensorCertificate.sensor_id == sensor_id,
            SensorCertificate.state == "active",
            SensorCertificate.not_after > now,
        )
    ).all()
    if len(live) >= MAX_CERTIFICATES_PER_SENSOR:
        raise ApiError(409, "certificate_limit", "Too many active certificates for this sensor")
    try:
        issued = pki.issue_certificate(ca, csr, info, sensor.slug, now, payload.validity_days)
    except pki.PkiError as error:
        raise ApiError(422, "csr_rejected", f"Certificate request refused ({error})") from None
    row = SensorCertificate(
        tenant_id=scope.tenant_id,
        sensor_id=sensor_id,
        fingerprint=issued.fingerprint,
        serial=issued.serial_hex,
        key_algorithm=issued.key_algorithm,
        not_before=issued.not_before,
        not_after=issued.not_after,
        state="active",
        created_at=now,
        issued_by_user_id=actor,
    )
    session.add(row)
    try:
        session.flush()
    except IntegrityError:
        raise ApiError(409, "certificate_conflict", "Certificate could not be recorded") from None
    append_audit(
        session,
        scope,
        actor=AuditActor(actor_type="user", user_id=actor),
        action="sensor_certificate.issued",
        resource_type="sensor_certificate",
        resource_id=row.id,
        request_id=request_id,
        metadata=AuditMetadata(),
    )
    return project(row, now), issued.pem


def revoke_certificate(
    session: Session,
    scope: TenantScope,
    actor: UUID,
    sensor_id: UUID,
    certificate_id: UUID,
    payload: CertificateRevoke,
    now: datetime,
    request_id: UUID,
) -> CertificateView:
    lock_tenant(session, scope, write=True)
    row = session.scalar(
        select(SensorCertificate)
        .where(
            SensorCertificate.tenant_id == scope.tenant_id,
            SensorCertificate.sensor_id == sensor_id,
            SensorCertificate.id == certificate_id,
        )
        .with_for_update()
    )
    if row is None:
        raise ApiError(404, "not_found", "Resource not found")
    if row.state == "active":
        row.state = "revoked"
        row.revoked_at = now
        row.revoked_by_user_id = actor
        row.revocation_reason = payload.rationale
        session.flush()
        append_audit(
            session,
            scope,
            actor=AuditActor(actor_type="user", user_id=actor),
            action="sensor_certificate.revoked",
            resource_type="sensor_certificate",
            resource_id=row.id,
            request_id=request_id,
            metadata=AuditMetadata(),
        )
    return project(row, now)


def check_presented_certificate(
    session: Session, identity: SensorIdentity, fingerprint: str, now: datetime
) -> None:
    """Refuse unless the certificate row belongs to this authenticated sensor and is usable.

    The row (found by fingerprint) is the only source of tenant and sensor; one that names a
    different tenant or sensor than the bearer credential is a mismatch.
    """
    row = session.scalar(
        select(SensorCertificate).where(SensorCertificate.fingerprint == fingerprint)
    )
    if row is None or validity_of(row, now) != "valid":
        raise ApiError(401, "sensor_certificate_invalid", REFUSAL)
    if row.tenant_id != identity.scope.tenant_id or row.sensor_id != identity.sensor.id:
        raise ApiError(401, "sensor_certificate_mismatch", REFUSAL)
