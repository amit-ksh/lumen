"""Browser administrator controls for reviewed source retention."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query, Request
from sqlalchemy import text

from mediguard_api.auth.dependencies import (
    Administrator,
    admin_mutation_budget,
    investigation_read_budget,
)
from mediguard_api.auth.router import ERROR_RESPONSES, request_id
from mediguard_api.errors import ApiError, ErrorEnvelope
from mediguard_api.retention import (
    configuration,
    configuration_approval,
    configuration_erasure,
    credentials,
    device_erasure,
    heartbeats,
    identity,
    identity_approval,
    identity_erasure,
    positive_erasure,
    positive_evidence,
    positive_expiry,
    reads,
    service,
    sessions,
    signal_evidence,
    signal_expiry,
    signal_observations,
)
from mediguard_api.retention.configuration_erasure_receipt import ConfigurationErasureReceipt
from mediguard_api.retention.device_erasure_receipt import DeviceErasureReceipt
from mediguard_api.retention.eligibility import current_policy
from mediguard_api.retention.identity_binding import IdentityKind
from mediguard_api.retention.schemas import (
    CredentialRetentionRunView,
    HeartbeatRetentionRunView,
    ObservationRetentionRunView,
    PositiveEvidenceApproval,
    PositiveEvidenceApprovalReceipt,
    PositiveEvidenceReview,
    RetentionCandidatePage,
    RetentionCandidateQuery,
    RetentionEligibilityView,
    RetentionPolicyPatch,
    RetentionPolicyView,
    RetentionRetry,
    RetentionRunRequest,
    RetentionRunView,
    SessionRetentionPreview,
    SessionRetentionRequest,
    SessionRetentionRunView,
    SignalEvidenceApprovalReceipt,
    SignalEvidenceReview,
)
from mediguard_api.workspace.router import no_query

router = APIRouter(prefix="/api/v1", tags=["source retention"], responses=ERROR_RESPONSES)


@router.get("/retention-policy")
def retention_policy(context: Administrator, request: Request) -> RetentionPolicyView:
    no_query(request)
    investigation_read_budget(request, context)
    scope = context.identity.scope
    return reads.policy_view(scope.tenant_id, current_policy(context.session, scope))


@router.patch("/retention-policy")
def update_retention_policy(
    payload: RetentionPolicyPatch, context: Administrator, request: Request
) -> RetentionPolicyView:
    no_query(request)
    admin_mutation_budget(request, context)
    return reads.policy_view(
        context.identity.scope.tenant_id,
        service.update_policy(context, payload, request_id(request)),
    )


@router.get(
    "/retention-configuration-revisions/{kind}/{revision_id}",
    responses={410: {"model": ErrorEnvelope}},
)
def configuration_retention_review(
    kind: configuration.ConfigurationKind,
    revision_id: UUID,
    context: Administrator,
    request: Request,
) -> configuration.ConfigurationReview:
    no_query(request)
    investigation_read_budget(request, context)
    return configuration.review(context, kind, revision_id)


@router.post(
    "/retention-configuration-revisions/{kind}/{revision_id}/approval",
    responses={410: {"model": ErrorEnvelope}},
)
def approve_configuration_retention(
    kind: configuration.ConfigurationKind,
    revision_id: UUID,
    payload: configuration_approval.ConfigurationApprovalRequest,
    context: Administrator,
    request: Request,
) -> configuration_approval.ConfigurationApprovalReceipt:
    no_query(request)
    admin_mutation_budget(request, context)
    return configuration_approval.approve(context, kind, revision_id, payload, request_id(request))


@router.get("/retention-configuration-approvals/{operation_id}")
def configuration_retention_receipt(
    operation_id: UUID, context: Administrator, request: Request
) -> configuration_approval.ConfigurationApprovalReceipt:
    no_query(request)
    investigation_read_budget(request, context)
    return configuration_approval.receipt(context, operation_id)


@router.get(
    "/retention-configuration-approvals/{operation_id}/erasure",
    responses={410: {"model": ErrorEnvelope}},
)
def configuration_erasure_plan(
    operation_id: UUID, context: Administrator, request: Request
) -> configuration_erasure.ConfigurationErasurePlan:
    no_query(request)
    investigation_read_budget(request, context)
    return configuration_erasure.plan(context, operation_id)


@router.post(
    "/retention-configuration-approvals/{operation_id}/erasure",
    responses={410: {"model": ErrorEnvelope}},
)
def erase_configuration_revision(
    operation_id: UUID,
    payload: configuration_erasure.ConfigurationErasureRequest,
    context: Administrator,
    request: Request,
) -> ConfigurationErasureReceipt:
    no_query(request)
    admin_mutation_budget(request, context)
    return configuration_erasure.erase(context, operation_id, payload, request_id(request))


@router.get("/retention-configuration-erasures/{operation_id}")
def configuration_erasure_receipt(
    operation_id: UUID, context: Administrator, request: Request
) -> ConfigurationErasureReceipt:
    no_query(request)
    investigation_read_budget(request, context)
    return configuration_erasure.erasure_receipt(context, operation_id)


@router.get("/retention-identities/{kind}/{identity_id}")
def identity_retention_review(
    kind: IdentityKind, identity_id: UUID, context: Administrator, request: Request
) -> identity.DeviceIdentityReview | identity.SourceIdentityReview:
    no_query(request)
    investigation_read_budget(request, context)
    return identity.review(context, kind, identity_id)


@router.post("/retention-identities/{kind}/{identity_id}/approval")
def approve_identity_retention(
    kind: IdentityKind,
    identity_id: UUID,
    payload: identity_approval.IdentityApprovalRequest,
    context: Administrator,
    request: Request,
) -> identity_approval.IdentityApprovalReceipt:
    no_query(request)
    admin_mutation_budget(request, context)
    return identity_approval.approve(context, kind, identity_id, payload, request_id(request))


@router.get("/retention-identity-approvals/{operation_id}")
def identity_retention_receipt(
    operation_id: UUID, context: Administrator, request: Request
) -> identity_approval.IdentityApprovalReceipt:
    no_query(request)
    investigation_read_budget(request, context)
    return identity_approval.receipt(context, operation_id)


@router.get("/retention-identity-approvals/{operation_id}/erasure")
def identity_retention_erasure_plan(
    operation_id: UUID, context: Administrator, request: Request
) -> identity_erasure.IdentityErasurePlan:
    no_query(request)
    investigation_read_budget(request, context)
    return identity_erasure.plan(context, operation_id)


@router.post("/retention-identity-approvals/{operation_id}/erasure")
def erase_retained_device(
    operation_id: UUID,
    payload: device_erasure.DeviceErasureRequest,
    context: Administrator,
    request: Request,
) -> DeviceErasureReceipt:
    no_query(request)
    admin_mutation_budget(request, context)
    return device_erasure.erase(context, operation_id, payload, request_id(request))


@router.get("/retention-device-erasures/{operation_id}")
def retained_device_erasure_receipt(
    operation_id: UUID, context: Administrator, request: Request
) -> DeviceErasureReceipt:
    no_query(request)
    investigation_read_budget(request, context)
    return device_erasure.receipt(context, operation_id)


@router.get("/retention-candidates")
def retention_candidates(
    query: Annotated[RetentionCandidateQuery, Query()], context: Administrator, request: Request
) -> RetentionCandidatePage:
    names = [name for name, _ in request.query_params.multi_items()]
    if len(names) != len(set(names)):
        raise ApiError(422, "invalid_request", "Request could not be validated")
    investigation_read_budget(request, context)
    return reads.candidates(context, query)


@router.get("/retention-candidates/{source_id}")
def retention_eligibility(
    source_id: UUID, context: Administrator, request: Request
) -> RetentionEligibilityView:
    no_query(request)
    investigation_read_budget(request, context)
    return reads.eligibility(context, source_id)


@router.get("/retention-candidates/{source_id}/positive-evidence")
def positive_evidence_review(
    source_id: UUID, context: Administrator, request: Request
) -> PositiveEvidenceReview:
    no_query(request)
    investigation_read_budget(request, context)
    context.session.execute(text("SET LOCAL transaction_timeout = '10s'"))
    return positive_evidence.review(
        context.session, context.identity.scope, source_id, context.runtime.clock()
    )


@router.post("/retention-candidates/{source_id}/positive-evidence/expiry")
def approve_positive_evidence_expiry(
    source_id: UUID, payload: PositiveEvidenceApproval, context: Administrator, request: Request
) -> PositiveEvidenceApprovalReceipt:
    no_query(request)
    admin_mutation_budget(request, context)
    return positive_expiry.approve(context, source_id, payload, request_id(request))


@router.get("/retention-positive-expiries/{operation_id}")
def positive_evidence_expiry_receipt(
    operation_id: UUID, context: Administrator, request: Request
) -> PositiveEvidenceApprovalReceipt:
    no_query(request)
    investigation_read_budget(request, context)
    context.session.execute(text("SET LOCAL transaction_timeout = '10s'"))
    return positive_expiry.receipt(context, operation_id)


@router.get("/retention-positive-expiries/{expiry_id}/erasure")
def positive_evidence_erasure_review(
    expiry_id: UUID, context: Administrator, request: Request
) -> positive_erasure.ErasureView:
    no_query(request)
    investigation_read_budget(request, context)
    return positive_erasure.view(context, expiry_id)


@router.post("/retention-positive-expiries/{expiry_id}/erasure")
def authorize_positive_evidence_erasure(
    expiry_id: UUID,
    payload: positive_erasure.ErasureAuthorization,
    context: Administrator,
    request: Request,
) -> positive_erasure.AuthorizationView:
    no_query(request)
    admin_mutation_budget(request, context)
    result = positive_erasure.authorize(context, expiry_id, payload, request_id(request))
    return positive_erasure.AuthorizationView.model_validate(result)


@router.post("/retention-runs")
def start_retention_run(
    payload: RetentionRunRequest, context: Administrator, request: Request
) -> RetentionRunView:
    no_query(request)
    admin_mutation_budget(request, context)
    return reads.run_view(service.approve_run(context, payload, request_id(request)))


@router.get("/retention-runs/{run_id}")
def retention_run(run_id: UUID, context: Administrator, request: Request) -> RetentionRunView:
    no_query(request)
    investigation_read_budget(request, context)
    return reads.run_view(service.run_for_admin(context, run_id))


@router.post("/retention-runs/{run_id}/retry")
def retry_retention_run(
    run_id: UUID, payload: RetentionRetry, context: Administrator, request: Request
) -> RetentionRunView:
    no_query(request)
    admin_mutation_budget(request, context)
    return reads.run_view(service.retry_run(context, run_id, payload, request_id(request)))


@router.get("/retention-sessions")
def session_retention_preview(context: Administrator, request: Request) -> SessionRetentionPreview:
    no_query(request)
    investigation_read_budget(request, context)
    return sessions.preview(context)


@router.post("/retention-session-runs")
def start_session_retention_run(
    payload: SessionRetentionRequest, context: Administrator, request: Request
) -> SessionRetentionRunView:
    no_query(request)
    admin_mutation_budget(request, context)
    return SessionRetentionRunView.model_validate(
        sessions.run(context, payload, request_id(request)), from_attributes=True
    )


@router.get("/retention-session-runs/{run_id}")
def session_retention_run(
    run_id: UUID, context: Administrator, request: Request
) -> SessionRetentionRunView:
    no_query(request)
    investigation_read_budget(request, context)
    return SessionRetentionRunView.model_validate(
        sessions.receipt(context, run_id), from_attributes=True
    )


@router.get("/retention-credentials")
def credential_retention_preview(
    context: Administrator, request: Request
) -> SessionRetentionPreview:
    no_query(request)
    investigation_read_budget(request, context)
    return credentials.preview(context)


@router.post("/retention-credential-runs")
def start_credential_retention_run(
    payload: SessionRetentionRequest, context: Administrator, request: Request
) -> CredentialRetentionRunView:
    no_query(request)
    admin_mutation_budget(request, context)
    return CredentialRetentionRunView.model_validate(
        credentials.run(context, payload, request_id(request)), from_attributes=True
    )


@router.get("/retention-credential-runs/{run_id}")
def credential_retention_run(
    run_id: UUID, context: Administrator, request: Request
) -> CredentialRetentionRunView:
    no_query(request)
    investigation_read_budget(request, context)
    return CredentialRetentionRunView.model_validate(
        credentials.receipt(context, run_id), from_attributes=True
    )


@router.get("/retention-heartbeats")
def heartbeat_retention_preview(
    context: Administrator, request: Request
) -> SessionRetentionPreview:
    no_query(request)
    investigation_read_budget(request, context)
    return heartbeats.preview(context)


@router.post("/retention-heartbeat-runs")
def start_heartbeat_retention_run(
    payload: SessionRetentionRequest, context: Administrator, request: Request
) -> HeartbeatRetentionRunView:
    no_query(request)
    admin_mutation_budget(request, context)
    return HeartbeatRetentionRunView.model_validate(
        heartbeats.run(context, payload, request_id(request)), from_attributes=True
    )


@router.get("/retention-heartbeat-runs/{run_id}")
def heartbeat_retention_run(
    run_id: UUID, context: Administrator, request: Request
) -> HeartbeatRetentionRunView:
    no_query(request)
    investigation_read_budget(request, context)
    return HeartbeatRetentionRunView.model_validate(
        heartbeats.receipt(context, run_id), from_attributes=True
    )


@router.get("/retention-signal-incidents/{incident_id}/evidence")
def signal_evidence_review(
    incident_id: UUID, context: Administrator, request: Request
) -> SignalEvidenceReview:
    no_query(request)
    investigation_read_budget(request, context)
    context.session.execute(text("SET LOCAL transaction_timeout = '10s'"))
    return signal_evidence.review(
        context.session, context.identity.scope, incident_id, context.runtime.clock()
    )


@router.post("/retention-signal-incidents/{incident_id}/evidence/expiry")
def approve_signal_evidence_expiry(
    incident_id: UUID, payload: PositiveEvidenceApproval, context: Administrator, request: Request
) -> SignalEvidenceApprovalReceipt:
    no_query(request)
    admin_mutation_budget(request, context)
    return signal_expiry.approve(context, incident_id, payload, request_id(request))


@router.get("/retention-signal-expiries/{operation_id}")
def signal_evidence_expiry_receipt(
    operation_id: UUID, context: Administrator, request: Request
) -> SignalEvidenceApprovalReceipt:
    no_query(request)
    investigation_read_budget(request, context)
    context.session.execute(text("SET LOCAL transaction_timeout = '10s'"))
    return signal_expiry.receipt(context, operation_id)


@router.get("/retention-dns-observations")
def dns_retention_preview(context: Administrator, request: Request) -> SessionRetentionPreview:
    no_query(request)
    investigation_read_budget(request, context)
    return signal_observations.preview(context, "dns")


@router.post("/retention-dns-observation-runs")
def start_dns_retention_run(
    payload: SessionRetentionRequest, context: Administrator, request: Request
) -> ObservationRetentionRunView:
    no_query(request)
    admin_mutation_budget(request, context)
    return ObservationRetentionRunView.model_validate(
        signal_observations.run(context, "dns", payload, request_id(request)),
        from_attributes=True,
    )


@router.get("/retention-dns-observation-runs/{run_id}")
def dns_retention_run(
    run_id: UUID, context: Administrator, request: Request
) -> ObservationRetentionRunView:
    no_query(request)
    investigation_read_budget(request, context)
    return ObservationRetentionRunView.model_validate(
        signal_observations.receipt(context, "dns", run_id), from_attributes=True
    )


@router.get("/retention-identity-observations")
def identity_observation_retention_preview(
    context: Administrator, request: Request
) -> SessionRetentionPreview:
    no_query(request)
    investigation_read_budget(request, context)
    return signal_observations.preview(context, "identity")


@router.post("/retention-identity-observation-runs")
def start_identity_observation_retention_run(
    payload: SessionRetentionRequest, context: Administrator, request: Request
) -> ObservationRetentionRunView:
    no_query(request)
    admin_mutation_budget(request, context)
    return ObservationRetentionRunView.model_validate(
        signal_observations.run(context, "identity", payload, request_id(request)),
        from_attributes=True,
    )


@router.get("/retention-identity-observation-runs/{run_id}")
def identity_observation_retention_run(
    run_id: UUID, context: Administrator, request: Request
) -> ObservationRetentionRunView:
    no_query(request)
    investigation_read_budget(request, context)
    return ObservationRetentionRunView.model_validate(
        signal_observations.receipt(context, "identity", run_id), from_attributes=True
    )
