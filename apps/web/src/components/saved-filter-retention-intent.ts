import { ApiFailure, type Outputs } from "../lib/api/client.ts";
import type { SessionController, SessionState } from "../lib/session.ts";
import { checkedBatchPreview, micros } from "./retention-intent.ts";

const policyRead =
  "saved_filter_retention_policy_api_v1_saved_filters_retention_get";
const previewRead =
  "saved_filter_retention_preview_api_v1_saved_filters_retention_preview_get";
const policyWrite =
  "update_saved_filter_retention_policy_api_v1_saved_filters_retention_patch";
const runStart =
  "start_saved_filter_retention_run_api_v1_saved_filters_retention_runs_post";
const runRead =
  "saved_filter_retention_run_api_v1_saved_filters_retention_runs__run_id__get";

export type PersonalPolicy = Outputs[typeof policyRead];
export type PersonalPreview = Outputs[typeof previewRead];
export type PersonalReceipt = Outputs[typeof runRead];
type Actor = NonNullable<SessionState["user"]>;
export type PersonalApproval = Pick<
  PersonalReceipt,
  | "id"
  | "owner_id"
  | "tenant_id"
  | "policy_version"
  | "retention_days"
  | "includes_events"
> & {
  cutoff: string;
  eligible: number;
};

function current(session: SessionController, authority: SessionState): Actor {
  const live = session.getSnapshot();
  if (live !== authority || live.status !== "ready" || !live.user)
    throw new ApiFailure("session_changed", "not_sent");
  return live.user;
}

function invalid(): never {
  throw new ApiFailure("invalid_response", "unknown");
}

function owned(
  value: Pick<PersonalPolicy, "tenant_id" | "owner_id">,
  actor: Actor,
) {
  if (value.tenant_id !== actor.tenant_id || value.owner_id !== actor.id)
    invalid();
}

function checkedPolicy(policy: PersonalPolicy, actor: Actor) {
  owned(policy, actor);
  if (
    (policy.version === 0 &&
      (policy.approved_at !== null || policy.retention_days !== null)) ||
    (policy.version > 0 && policy.approved_at === null)
  )
    invalid();
  if (policy.approved_at) micros(policy.approved_at);
  return policy;
}

export async function readPersonalRetention(
  session: SessionController,
  authority: SessionState,
  signal?: AbortSignal,
) {
  const actor = current(session, authority);
  const [policy, preview] = await Promise.all([
    session.request(policyRead, {}, signal),
    session.request(previewRead, {}, signal),
  ]);
  checkedPolicy(policy, actor);
  owned(preview, actor);
  checkedBatchPreview(preview, actor.tenant_id);
  if (
    preview.policy_version !== policy.version ||
    (preview.cutoff_at === null) !== (policy.retention_days === null)
  )
    invalid();
  if (
    policy.approved_at &&
    preview.cutoff_at &&
    policy.retention_days !== null &&
    micros(preview.cutoff_at) +
      BigInt(policy.retention_days) * BigInt(86_400_000_000) <
      micros(policy.approved_at)
  )
    invalid();
  return { policy, preview };
}

export async function savePersonalPeriod(
  session: SessionController,
  authority: SessionState,
  before: PersonalPolicy,
  days: number | null,
) {
  const actor = current(session, authority);
  if (
    before.owner_id !== actor.id ||
    before.tenant_id !== actor.tenant_id ||
    before.retention_days === days
  )
    throw new ApiFailure("invalid_request", "not_sent");
  const after = checkedPolicy(
    await session.request(policyWrite, {
      body: { version: before.version, retention_days: days },
    }),
    actor,
  );
  if (
    after.version !== before.version + 1 ||
    after.retention_days !== days ||
    (before.approved_at &&
      after.approved_at &&
      micros(after.approved_at) < micros(before.approved_at))
  )
    invalid();
}

function checkReceipt(
  value: PersonalReceipt,
  actor: Actor,
  reference: string,
  approval?: PersonalApproval,
) {
  owned(value, actor);
  if (
    value.id !== reference ||
    micros(value.executed_at) - micros(value.cutoff_at) !==
      BigInt(value.retention_days) * BigInt(86_400_000_000) ||
    (approval &&
      (value.policy_version !== approval.policy_version ||
        value.retention_days !== approval.retention_days ||
        value.includes_events !== approval.includes_events ||
        micros(value.cutoff_at) < micros(approval.cutoff)))
  )
    invalid();
  return value;
}

export async function readPersonalReceipt(
  session: SessionController,
  authority: SessionState,
  reference: string,
  approval?: PersonalApproval,
  signal?: AbortSignal,
) {
  const actor = current(session, authority);
  return checkReceipt(
    await session.request(runRead, { path: { run_id: reference } }, signal),
    actor,
    reference,
    approval,
  );
}

export async function sendPersonalApproval(
  session: SessionController,
  authority: SessionState,
  approval: PersonalApproval,
) {
  const actor = current(session, authority);
  if (
    approval.owner_id !== actor.id ||
    approval.tenant_id !== actor.tenant_id ||
    approval.includes_events !== (actor.role !== "viewer") ||
    approval.eligible < 1
  )
    throw new ApiFailure("invalid_request", "not_sent");
  return checkReceipt(
    await session.request(runStart, {
      body: {
        operation_id: approval.id,
        policy_version: approval.policy_version,
      },
    }),
    actor,
    approval.id,
    approval,
  );
}
