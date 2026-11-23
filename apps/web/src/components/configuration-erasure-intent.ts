import { ApiFailure, type Outputs } from "../lib/api/client.ts";
import type { SessionController } from "../lib/session.ts";
import type {
  ConfigurationApproval,
  ConfigurationRevisionScope,
  ConfigurationReview,
} from "./configuration-retention-intent.ts";
import { micros } from "./retention-intent.ts";

export const configurationErasurePlanRead =
  "configuration_erasure_plan_api_v1_retention_configuration_approvals__operation_id__erasure_get";
export const configurationErasureReceiptRead =
  "configuration_erasure_receipt_api_v1_retention_configuration_erasures__operation_id__get";
const configurationErasureWrite =
  "erase_configuration_revision_api_v1_retention_configuration_approvals__operation_id__erasure_post";

export type ConfigurationErasurePlan =
  Outputs[typeof configurationErasurePlanRead];
export type ConfigurationErasureReceipt =
  Outputs[typeof configurationErasureReceiptRead];
export type RevisionIdentity = Pick<
  ConfigurationRevisionScope,
  "kind" | "parentId" | "revisionId" | "version"
>;
type Window = ConfigurationErasurePlan["selection_window"];

export type ConfigurationErasureIntent = {
  plan: ConfigurationErasurePlan;
  actor: string;
  operationId: string;
  approvedAt: string;
};

function matches(
  value: ConfigurationErasurePlan | ConfigurationErasureReceipt,
  tenant: string,
  scope: RevisionIdentity,
) {
  return (
    value.tenant_id === tenant &&
    value.kind === scope.kind &&
    value.parent_id === scope.parentId &&
    value.revision_id === scope.revisionId &&
    value.revision_version === scope.version
  );
}

function sameWindow(first: Window, second: Window) {
  if (!first || !second) return first === second;
  return (
    first.until !== null &&
    second.until !== null &&
    micros(first.start) === micros(second.start) &&
    micros(first.until) === micros(second.until) &&
    micros(first.start) < micros(first.until)
  );
}

export function checkedErasurePlan(
  plan: ConfigurationErasurePlan,
  tenant: string,
  scope: RevisionIdentity,
  approval: ConfigurationApproval,
  review: ConfigurationReview,
) {
  if (
    !matches(plan, tenant, scope) ||
    approval.id !== plan.approval_id ||
    review.matching_approval_id !== plan.approval_id ||
    review.timing.status !== "age_reached" ||
    plan.policy_version !== approval.policy_version ||
    !sameWindow(plan.selection_window, review.selection_window) ||
    (plan.selection_window?.until != null &&
      micros(plan.selection_window.until) > micros(approval.age_basis_at)) ||
    (plan.kind === "mapping" &&
      (plan.peer_rows !== 0 || plan.service_rows !== 0))
  )
    throw new ApiFailure("invalid_response", "unknown");
  return plan;
}

export function checkedErasureReceipt(
  receipt: ConfigurationErasureReceipt,
  tenant: string,
  scope: RevisionIdentity,
  operationId: string,
  intent?: ConfigurationErasureIntent,
) {
  const window = receipt.selection_window;
  if (
    !matches(receipt, tenant, scope) ||
    receipt.id !== operationId ||
    (window !== null &&
      (window.until === null ||
        micros(window.start) >= micros(window.until) ||
        micros(window.until) > micros(receipt.erased_at))) ||
    (receipt.kind === "mapping" &&
      (receipt.removed_peer_rows !== 0 ||
        receipt.removed_service_rows !== 0)) ||
    (intent !== undefined &&
      (receipt.actor_id !== intent.actor ||
        receipt.approval_id !== intent.plan.approval_id ||
        receipt.plan_sha256 !== intent.plan.plan_sha256 ||
        receipt.removed_peer_rows !== intent.plan.peer_rows ||
        receipt.removed_service_rows !== intent.plan.service_rows ||
        !sameWindow(receipt.selection_window, intent.plan.selection_window) ||
        micros(receipt.erased_at) < micros(intent.approvedAt)))
  )
    throw new ApiFailure("invalid_response", "unknown");
  return receipt;
}

export async function sendConfigurationErasure(
  session: SessionController,
  scope: RevisionIdentity,
  intent: ConfigurationErasureIntent,
  current?: ConfigurationErasurePlan,
) {
  const authority = session.getSnapshot();
  const { plan, actor, operationId } = intent;
  if (
    authority.status !== "ready" ||
    authority.user?.role !== "admin" ||
    authority.user.id !== actor ||
    authority.user.tenant_id !== plan.tenant_id
  )
    throw new ApiFailure("session_changed", "not_sent");
  if (
    !current?.execution_available ||
    !plan.execution_available ||
    !matches(plan, authority.user.tenant_id, scope) ||
    !matches(current, authority.user.tenant_id, scope) ||
    current.approval_id !== plan.approval_id ||
    current.plan_sha256 !== plan.plan_sha256 ||
    current.policy_version !== plan.policy_version ||
    current.peer_rows !== plan.peer_rows ||
    current.service_rows !== plan.service_rows ||
    !sameWindow(current.selection_window, plan.selection_window)
  )
    throw new ApiFailure("conflict", "not_sent");
  const result = await session.request(configurationErasureWrite, {
    path: { operation_id: plan.approval_id },
    body: {
      operation_id: operationId,
      confirm_erasure: true,
      plan_sha256: plan.plan_sha256,
    },
  });
  return checkedErasureReceipt(
    result,
    plan.tenant_id,
    scope,
    operationId,
    intent,
  );
}
