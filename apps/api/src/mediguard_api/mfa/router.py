"""MFA routes (ADR-0052). Challenge routes are pre-session: Origin-checked and rate-limited."""

from typing import cast

from fastapi import APIRouter, Request, Response
from sqlalchemy.engine import Engine

from mediguard_api.audit.service import AuditActor
from mediguard_api.auth.dependencies import (
    Administrator,
    Authenticated,
    AuthRuntime,
    admin_mutation_budget,
    require_origin,
    security,
    session_factory,
)
from mediguard_api.auth.rate_limits import consume_budgets
from mediguard_api.auth.router import ERROR_RESPONSES, _cookie, _view, request_id
from mediguard_api.auth.schemas import OperationResult, SessionView
from mediguard_api.errors import ApiError
from mediguard_api.mfa.challenges import parse_token
from mediguard_api.mfa.login import (
    Completed,
    Outcome,
    challenge_enrollment_begin,
    challenge_enrollment_confirm,
    verify_challenge,
)
from mediguard_api.mfa.schemas import (
    ChallengeEnrollmentConfirm,
    ChallengeEnrollmentRequest,
    EnrollmentConfirm,
    EnrollmentSessionView,
    EnrollmentView,
    FactorRemoveRequest,
    MfaPolicyUpdate,
    MfaPolicyView,
    MfaStatusView,
    MfaVerifyRequest,
    RecoveryCodesView,
)
from mediguard_api.mfa.service import (
    begin_enrollment,
    check_second_factor,
    confirm_enrollment,
    get_factor,
    remaining_recovery_codes,
    remove_factor,
    require_vault,
    set_policy,
)
from mediguard_api.tenancy.models import Tenant

router = APIRouter(prefix="/api/v1/auth/mfa", tags=["auth"], responses=ERROR_RESPONSES)
GENERIC = "Sign-in could not be completed"


def _pre_session(request: Request, token: str) -> AuthRuntime:
    runtime = security(request)
    require_origin(request, runtime)
    assert runtime.proofs is not None
    parsed = parse_token(token)
    if parsed is None:
        raise ApiError(401, "invalid_challenge", GENERIC)
    peer = request.client.host if request.client else "unknown"
    consume_budgets(
        cast(Engine, request.app.state.engine),
        runtime.proofs,
        [
            (f"mfa-challenge:{parsed[1]}", 10),
            (f"mfa-peer:{peer}", 30),
            ("mfa:global", 240),
        ],
        runtime.clock(),
    )
    return runtime


def _finish(outcome: Outcome, response: Response, runtime: AuthRuntime) -> Completed:
    if outcome == "suspended":
        raise ApiError(403, "tenant_suspended", "This tenant is suspended")
    if outcome == "denied":
        raise ApiError(401, "invalid_challenge", GENERIC)
    _cookie(response, runtime, outcome.issued)
    return outcome


@router.post("/verify", response_model=SessionView)
def verify(payload: MfaVerifyRequest, request: Request, response: Response) -> SessionView:
    runtime = _pre_session(request, payload.challenge_token)
    with session_factory(request).begin() as session:
        outcome = verify_challenge(
            session,
            cast(Engine, request.app.state.engine),
            runtime,
            payload.challenge_token,
            payload.code.get_secret_value(),
            request_id(request),
            request.cookies.get(runtime.cookie_name),
        )
        view = _view(runtime, outcome.issued) if isinstance(outcome, Completed) else None
    _finish(outcome, response, runtime)
    assert view is not None
    return view


@router.post("/challenge/enrollment", response_model=EnrollmentView)
def challenge_begin(payload: ChallengeEnrollmentRequest, request: Request) -> EnrollmentView:
    runtime = _pre_session(request, payload.challenge_token)
    with session_factory(request).begin() as session:
        enrollment = challenge_enrollment_begin(session, runtime, payload.challenge_token)
    if enrollment is None:
        raise ApiError(401, "invalid_challenge", GENERIC)
    return EnrollmentView(
        secret=enrollment.secret, otpauth_uri=enrollment.otpauth_uri, qr_rows=enrollment.qr_rows
    )


@router.post("/challenge/enrollment/confirm", response_model=EnrollmentSessionView)
def challenge_confirm(
    payload: ChallengeEnrollmentConfirm, request: Request, response: Response
) -> EnrollmentSessionView:
    runtime = _pre_session(request, payload.challenge_token)
    with session_factory(request).begin() as session:
        outcome = challenge_enrollment_confirm(
            session,
            cast(Engine, request.app.state.engine),
            runtime,
            payload.challenge_token,
            payload.code.get_secret_value(),
            request_id(request),
            request.cookies.get(runtime.cookie_name),
        )
        view = _view(runtime, outcome.issued) if isinstance(outcome, Completed) else None
    completed = _finish(outcome, response, runtime)
    assert view is not None and completed.recovery_codes is not None
    response.headers["Cache-Control"] = "no-store"
    return EnrollmentSessionView(**view.model_dump(), recovery_codes=completed.recovery_codes)


@router.get("", response_model=MfaStatusView)
def status(context: Authenticated) -> MfaStatusView:
    scope, user = context.identity.scope, context.identity.user
    factor = get_factor(context.session, scope, user.id)
    tenant = context.session.get(Tenant, scope.tenant_id)
    return MfaStatusView(
        available=context.runtime.mfa_vault is not None,
        enrolled=factor is not None and factor.status == "active",
        pending=factor is not None and factor.status == "pending",
        recovery_codes_remaining=remaining_recovery_codes(context.session, scope, user.id),
        policy_required=bool(tenant and tenant.mfa_required),
    )


@router.post("/enrollment", response_model=EnrollmentView)
def enroll(context: Authenticated, response: Response) -> EnrollmentView:
    vault = require_vault(context.runtime.mfa_vault)
    enrollment = begin_enrollment(
        context.session,
        vault,
        context.identity.scope,
        context.identity.user,
        context.runtime.clock(),
    )
    response.headers["Cache-Control"] = "no-store"
    return EnrollmentView(
        secret=enrollment.secret, otpauth_uri=enrollment.otpauth_uri, qr_rows=enrollment.qr_rows
    )


@router.post("/enrollment/confirm", response_model=RecoveryCodesView)
def enroll_confirm(
    payload: EnrollmentConfirm, context: Authenticated, request: Request, response: Response
) -> RecoveryCodesView:
    assert context.runtime.proofs is not None
    vault = require_vault(context.runtime.mfa_vault)
    consume_budgets(
        cast(Engine, request.app.state.engine),
        context.runtime.proofs,
        [(f"mfa-enroll:{context.identity.scope.tenant_id}:{context.identity.user.id}", 10)],
        context.runtime.clock(),
    )
    codes = confirm_enrollment(
        context.session,
        context.runtime.proofs,
        vault,
        context.identity.scope,
        context.identity.user,
        payload.code.get_secret_value(),
        context.runtime.clock(),
        request_id(request),
    )
    if codes is None:
        raise ApiError(422, "invalid_code", "The code was not accepted")
    response.headers["Cache-Control"] = "no-store"
    return RecoveryCodesView(recovery_codes=codes)


@router.post("/remove", response_model=OperationResult)
def remove(
    payload: FactorRemoveRequest, context: Authenticated, request: Request
) -> OperationResult:
    """Deleting a factor requires re-authentication: the password and a current second factor."""
    assert context.runtime.proofs is not None
    scope, user = context.identity.scope, context.identity.user
    consume_budgets(
        cast(Engine, request.app.state.engine),
        context.runtime.proofs,
        [(f"mfa-remove:{scope.tenant_id}:{user.id}", 5)],
        context.runtime.clock(),
    )
    password_ok = context.runtime.passwords.verify(
        payload.password.get_secret_value(), user.password_hash
    )
    factor_ok = check_second_factor(
        context.session,
        context.runtime.proofs,
        context.runtime.mfa_vault,
        scope,
        user.id,
        payload.code.get_secret_value(),
        context.runtime.clock(),
    )
    if not (password_ok and factor_ok):
        raise ApiError(403, "reauthentication_failed", "Re-authentication was not accepted")
    remove_factor(
        context.session,
        scope,
        user,
        AuditActor(actor_type="user", user_id=user.id),
        request_id(request),
    )
    return OperationResult()


@router.get("/policy", response_model=MfaPolicyView)
def read_policy(context: Administrator) -> MfaPolicyView:
    tenant = context.session.get(Tenant, context.identity.scope.tenant_id)
    return MfaPolicyView(mfa_required=bool(tenant and tenant.mfa_required))


@router.put("/policy", response_model=MfaPolicyView)
def write_policy(
    payload: MfaPolicyUpdate, context: Administrator, request: Request
) -> MfaPolicyView:
    admin_mutation_budget(request, context)
    required = set_policy(
        context.session,
        context.identity.scope,
        context.identity.user,
        payload.mfa_required,
        request_id(request),
    )
    return MfaPolicyView(mfa_required=required)
