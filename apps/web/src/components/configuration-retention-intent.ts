import { ApiFailure, type Outputs } from "../lib/api/client.ts";
import type { SessionController } from "../lib/session.ts";
import { configurationReviewRead, micros } from "./retention-intent.ts";

export const configurationApprovalRead =
  "configuration_retention_receipt_api_v1_retention_configuration_approvals__operation_id__get";
const configurationApprovalWrite =
  "approve_configuration_retention_api_v1_retention_configuration_revisions__kind___revision_id__approval_post";

export type ConfigurationReview = Outputs[typeof configurationReviewRead];
export type ConfigurationApproval = Outputs[typeof configurationApprovalRead];
export type ConfigurationRevisionScope = {
  kind: ConfigurationReview["kind"];
  parentId: string;
  revisionId: string;
  deviceId: string;
  segmentId: string;
  version: number;
};
export type ConfigurationApprovalIntent = {
  source: ConfigurationReview;
  operationId: string;
  actor: string;
};

function invalid(): never {
  throw new ApiFailure("invalid_response", "unknown");
}

function samePeriod(basis: string, end: string, days: number) {
  return micros(end) - micros(basis) === BigInt(days) * BigInt(86_400_000_000);
}

function sameScope(
  value: ConfigurationReview | ConfigurationApproval,
  tenant: string,
  kind: ConfigurationReview["kind"],
  parentId: string,
  revisionId: string,
) {
  return (
    value.tenant_id === tenant &&
    value.kind === kind &&
    value.parent_id === parentId &&
    value.revision_id === revisionId
  );
}

function hasDependencies(value: ConfigurationReview) {
  return (
    value.has_retained_events ||
    value.has_identity_candidates ||
    value.has_truncated_candidate_evidence ||
    value.has_overlapping_source ||
    value.overlapping_reviewed_fixtures > 0
  );
}

export function checkedConfigurationReview(
  value: ConfigurationReview,
  tenant: string,
  scope: ConfigurationRevisionScope,
) {
  const timing = value.timing;
  const hasAge =
    timing.status === "age_not_reached" || timing.status === "age_reached";
  if (
    !sameScope(value, tenant, scope.kind, scope.parentId, scope.revisionId) ||
    value.device_id !== scope.deviceId ||
    value.capture_segment_id !== scope.segmentId ||
    value.version !== scope.version ||
    value.published_version < scope.version ||
    (timing.retention_days === null) !==
      (timing.status === "policy_disabled") ||
    (timing.retention_days !== null && timing.policy_version < 1) ||
    hasAge !== (timing.age_basis_at !== null) ||
    hasAge !== (timing.review_after !== null) ||
    (hasAge && !hasDependencies(value)) !== (timing.review_sha256 !== null) ||
    (hasAge &&
      (value.selected_now ||
        value.published_version <= value.version ||
        timing.retention_days === null ||
        !samePeriod(
          timing.age_basis_at!,
          timing.review_after!,
          timing.retention_days,
        ))) ||
    (value.matching_approval_id !== null &&
      (value.latest_approval_id === null || timing.review_sha256 === null))
  )
    invalid();
  return value;
}

export function configurationIsApprovable(
  review: ConfigurationReview | undefined,
): review is ConfigurationReview {
  return (
    review !== undefined &&
    review.timing.status === "age_reached" &&
    review.timing.review_sha256 !== null &&
    !hasDependencies(review) &&
    review.matching_approval_id === null
  );
}

export function checkedConfigurationApproval(
  value: ConfigurationApproval,
  tenant: string,
  scope: Pick<ConfigurationRevisionScope, "kind" | "revisionId" | "parentId">,
  operationId: string,
  source?: ConfigurationReview,
  actor?: string,
) {
  if (
    !sameScope(value, tenant, scope.kind, scope.parentId, scope.revisionId) ||
    value.id !== operationId ||
    (actor !== undefined && actor !== value.approved_by) ||
    !samePeriod(value.age_basis_at, value.review_after, value.retention_days) ||
    micros(value.approved_at) < micros(value.review_after)
  )
    invalid();
  if (source) {
    const timing = source.timing;
    if (
      !sameScope(
        source,
        tenant,
        value.kind,
        value.parent_id,
        value.revision_id,
      ) ||
      source.published_version !== value.published_version ||
      timing.policy_version !== value.policy_version ||
      timing.retention_days !== value.retention_days ||
      timing.review_sha256 !== value.review_sha256 ||
      !timing.age_basis_at ||
      !timing.review_after ||
      micros(timing.age_basis_at) !== micros(value.age_basis_at) ||
      micros(timing.review_after) !== micros(value.review_after)
    )
      invalid();
  }
  return value;
}

export async function sendConfigurationApproval(
  session: SessionController,
  intent: ConfigurationApprovalIntent,
  current: ConfigurationReview | undefined,
) {
  const { source, operationId, actor } = intent;
  const authority = session.getSnapshot();
  if (
    authority.status !== "ready" ||
    authority.user?.role !== "admin" ||
    authority.user.tenant_id !== source.tenant_id ||
    authority.user.id !== actor
  )
    throw new ApiFailure("session_changed", "not_sent");
  const timing = source.timing;
  if (
    !configurationIsApprovable(source) ||
    !configurationIsApprovable(current) ||
    !timing.review_sha256 ||
    !sameScope(
      current,
      source.tenant_id,
      source.kind,
      source.parent_id,
      source.revision_id,
    ) ||
    current.device_id !== source.device_id ||
    current.capture_segment_id !== source.capture_segment_id ||
    current.version !== source.version ||
    current.published_version !== source.published_version ||
    current.timing.review_sha256 !== timing.review_sha256 ||
    current.timing.policy_version !== timing.policy_version ||
    current.timing.retention_days !== timing.retention_days ||
    current.timing.age_basis_at !== timing.age_basis_at ||
    current.timing.review_after !== timing.review_after
  )
    throw new ApiFailure("conflict", "not_sent");
  return checkedConfigurationApproval(
    await session.request(configurationApprovalWrite, {
      path: { kind: source.kind, revision_id: source.revision_id },
      body: {
        confirm_approval: true,
        operation_id: operationId,
        policy_version: timing.policy_version,
        review_sha256: timing.review_sha256,
      },
    }),
    source.tenant_id,
    {
      kind: source.kind,
      parentId: source.parent_id,
      revisionId: source.revision_id,
    },
    operationId,
    source,
    actor,
  );
}
