from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, Field

from mediguard_api.auth.schemas import RequestContract
from mediguard_api.inventory.schemas import Rationale
from mediguard_api.sensors.pki import MAX_CSR_PEM_CHARS, MAX_VALIDITY_DAYS

CsrPem = Annotated[str, Field(min_length=100, max_length=MAX_CSR_PEM_CHARS)]


class CertificateIssue(RequestContract):
    csr_pem: CsrPem
    validity_days: int = Field(default=90, ge=1, le=MAX_VALIDITY_DAYS)


class CertificateRevoke(RequestContract):
    rationale: Rationale


class CertificateView(BaseModel):
    id: UUID
    sensor_id: UUID
    fingerprint: str
    serial: str
    key_algorithm: str
    not_before: datetime
    not_after: datetime
    state: Literal["active", "revoked"]
    # Computed at read time: a stored active certificate can be expired or not yet valid.
    validity: Literal["valid", "expired", "not_yet_valid", "revoked"]
    created_at: datetime
    revoked_at: datetime | None
    revocation_reason: str | None


class CertificateList(BaseModel):
    items: list[CertificateView]
    issuance_available: bool
    mtls_mode: Literal["off", "required"]
    note: str = (
        "Lab certificate authority only. Customer PKI, HSM custody and OCSP/CRL distribution "
        "are not implemented. A certificate identifies a sensor to this API; it is not a "
        "statement about device or network integrity."
    )


class IssuedCertificateView(BaseModel):
    certificate: CertificateView
    certificate_pem: str
    chain_pem: str
