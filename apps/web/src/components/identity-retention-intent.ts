import { ApiFailure, type Outputs } from "../lib/api/client.ts";
import type { SessionController } from "../lib/session.ts";
import { identityReviewRead, micros } from "./retention-intent.ts";

export const identityApprovalRead =
  "identity_retention_receipt_api_v1_retention_identity_approvals__operation_id__get";
const identityApprovalWrite =
  "approve_identity_retention_api_v1_retention_identities__kind___identity_id__approval_post";

export type IdentityReview = Outputs[typeof identityReviewRead];
export type IdentityReceipt = Outputs[typeof identityApprovalRead];
export type IdentityIntent = {
  review: IdentityReview;
  operationId: string;
  actor: string;
};

export type IdentityScope = {
  kind: IdentityReview["kind"];
  identityId: string;
};
const MICROS_PER_DAY = BigInt(86_400_000_000);

function invalid(): never {
  throw new ApiFailure("invalid_response", "unknown");
}

function samePeriod(basis: string, end: string, days: number) {
  return micros(end) - micros(basis) === BigInt(days) * MICROS_PER_DAY;
}

export function checkedIdentityReview(
  value: IdentityReview,
  tenant: string,
  { kind, identityId }: IdentityScope,
) {
  const { status, policy_version, retention_days, age_basis_at, review_after } =
    value.timing;
  const { latest_id, matching_id } = value.approval;
  const hasClock = status === "age_not_reached" || status === "age_reached";
  const erased = value.kind === "device" && value.state === "erased";
  if (
    value.tenant_id !== tenant ||
    value.kind !== kind ||
    value.identity_id !== identityId ||
    (value.binding.status === "erased") !== erased ||
    (!erased && (value.binding.status !== "awaiting_timing") !== hasClock) ||
    (value.binding.status === "bound") !==
      (value.binding.review_sha256 !== null) ||
    (status === "policy_disabled") !== (retention_days === null) ||
    (retention_days !== null && policy_version === 0) ||
    (status === "awaiting_archive" &&
      (kind !== "device" || value.state !== "active")) ||
    (status === "awaiting_finalization" && kind !== "source") ||
    (hasClock && kind === "device" && value.state !== "archived" && !erased) ||
    (hasClock && kind === "source" && value.state === "registered") ||
    (hasClock
      ? retention_days === null ||
        age_basis_at === null ||
        review_after === null ||
        !samePeriod(age_basis_at, review_after, retention_days)
      : age_basis_at !== null || review_after !== null) ||
    new Set<string>(value.retained_dependencies).size !==
      value.retained_dependencies.length ||
    (value.approval.status === "approved") !== (matching_id !== null) ||
    (matching_id !== null && latest_id === null) ||
    (value.approval.status !== "ineligible" &&
      (status !== "age_reached" ||
        value.binding.status !== "bound" ||
        value.state !== (kind === "device" ? "archived" : "replay_fenced")))
  )
    invalid();
  return value;
}

export function checkedIdentityReceipt(
  value: IdentityReceipt,
  tenant: string,
  scope: IdentityScope,
  reference: string,
  review?: IdentityReview,
  actor?: string,
) {
  if (
    value.tenant_id !== tenant ||
    value.kind !== scope.kind ||
    value.identity_id !== scope.identityId ||
    value.id !== reference ||
    (actor !== undefined && value.approved_by !== actor) ||
    !samePeriod(value.age_basis_at, value.review_after, value.retention_days) ||
    micros(value.approved_at) < micros(value.review_after)
  )
    invalid();
  if (
    review &&
    (value.review_sha256 !== review.binding.review_sha256 ||
      value.policy_version !== review.timing.policy_version ||
      value.retention_days !== review.timing.retention_days ||
      review.timing.age_basis_at === null ||
      review.timing.review_after === null ||
      micros(value.age_basis_at) !== micros(review.timing.age_basis_at) ||
      micros(value.review_after) !== micros(review.timing.review_after))
  )
    invalid();
  return value;
}

export async function sendIdentityApproval(
  session: SessionController,
  { review, operationId, actor }: IdentityIntent,
  current: IdentityReview | undefined,
) {
  const authority = session.getSnapshot();
  if (
    authority.status !== "ready" ||
    authority.user?.role !== "admin" ||
    authority.user.id !== actor ||
    authority.user.tenant_id !== review.tenant_id
  )
    throw new ApiFailure("session_changed", "not_sent");
  const digest = review.binding.review_sha256;
  if (
    review.approval.status !== "ready" ||
    current?.approval.status !== "ready" ||
    !digest ||
    current.tenant_id !== review.tenant_id ||
    current.kind !== review.kind ||
    current.identity_id !== review.identity_id ||
    current.binding.review_sha256 !== digest ||
    current.timing.policy_version !== review.timing.policy_version ||
    current.timing.retention_days !== review.timing.retention_days ||
    current.timing.age_basis_at !== review.timing.age_basis_at ||
    current.timing.review_after !== review.timing.review_after
  )
    throw new ApiFailure("conflict", "not_sent");
  return checkedIdentityReceipt(
    await session.request(identityApprovalWrite, {
      path: { kind: review.kind, identity_id: review.identity_id },
      body: {
        operation_id: operationId,
        policy_version: review.timing.policy_version,
        review_sha256: digest,
        confirm_approval: true,
      },
    }),
    review.tenant_id,
    { kind: review.kind, identityId: review.identity_id },
    operationId,
    review,
    actor,
  );
}
