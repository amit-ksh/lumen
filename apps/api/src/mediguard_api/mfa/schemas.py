from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, SecretStr, field_validator

from mediguard_api.auth.schemas import RequestContract, SessionView

ChallengeToken = Field(
    min_length=111, max_length=111, pattern=r"^c1\.[0-9a-f]{64}\.[A-Za-z0-9_-]{43}$"
)


class MfaChallengeView(BaseModel):
    """Returned instead of a session: no session exists until the second step succeeds."""

    status: Literal["mfa_required", "mfa_enrollment_required"]
    challenge_token: str = ChallengeToken
    expires_at: datetime


class MfaVerifyRequest(RequestContract):
    challenge_token: str = ChallengeToken
    code: SecretStr = Field(min_length=6, max_length=32)


class ChallengeEnrollmentRequest(RequestContract):
    challenge_token: str = ChallengeToken


def _six_digits(value: SecretStr) -> SecretStr:
    if not value.get_secret_value().isascii() or not value.get_secret_value().isdigit():
        raise ValueError("The code is six digits")
    return value


class ChallengeEnrollmentConfirm(RequestContract):
    challenge_token: str = ChallengeToken
    code: SecretStr = Field(min_length=6, max_length=6)

    _digits = field_validator("code")(_six_digits)


class EnrollmentConfirm(RequestContract):
    code: SecretStr = Field(min_length=6, max_length=6)

    _digits = field_validator("code")(_six_digits)


class EnrollmentView(BaseModel):
    """The secret is shown once, here, so it can be entered or scanned."""

    secret: str = Field(min_length=16, max_length=64)
    otpauth_uri: str = Field(max_length=512)
    qr_rows: list[str] = Field(max_length=200)
    digits: Literal[6] = 6
    period_seconds: Literal[30] = 30


class RecoveryCodesView(BaseModel):
    recovery_codes: list[str] = Field(max_length=10)


class EnrollmentSessionView(SessionView):
    recovery_codes: list[str] = Field(max_length=10)


class FactorRemoveRequest(RequestContract):
    password: SecretStr = Field(min_length=1, max_length=512)
    code: SecretStr = Field(min_length=6, max_length=32)


class MfaStatusView(BaseModel):
    available: bool
    enrolled: bool
    pending: bool
    recovery_codes_remaining: int = Field(ge=0, le=10)
    policy_required: bool


class MfaPolicyUpdate(RequestContract):
    mfa_required: bool = Field(strict=True)


class MfaPolicyView(BaseModel):
    mfa_required: bool
