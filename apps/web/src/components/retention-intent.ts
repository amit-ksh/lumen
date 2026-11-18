import { ApiFailure, type Outputs } from "../lib/api/client.ts";
import type { SessionController } from "../lib/session.ts";
import { ConfigurationValidation, readable } from "./configuration-values.ts";

export const MAX_RUN_VERSION = BigInt("9223372036854775807");

export const policyRead = "retention_policy_api_v1_retention_policy_get";
export const candidateRead =
  "retention_candidates_api_v1_retention_candidates_get";
export const eligibilityRead =
  "retention_eligibility_api_v1_retention_candidates__source_id__get";
export const runRead = "retention_run_api_v1_retention_runs__run_id__get";

export type Policy = Outputs[typeof policyRead];
export type CandidatePage = Outputs[typeof candidateRead];
export type Candidate = CandidatePage["items"][number];
export type Eligibility = Outputs[typeof eligibilityRead];
export type Run = Outputs[typeof runRead];
export type RunReference = Pick<Run, "id" | "source_session_id"> &
  Partial<
    Pick<
      Run,
      "completion_id" | "policy_version" | "retention_days" | "approved_by"
    >
  >;

export type RetentionIntent =
  | { kind: "policy"; source: Policy; days: number | null; rationale: string }
  | { kind: "start"; source: Eligibility; days: number; id: string }
  | { kind: "retry"; source: Run };

function invalid(): never {
  throw new ApiFailure("invalid_response", "unknown");
}

export function owned<T extends { tenant_id: string }>(
  value: T,
  tenant: string,
): T {
  if (value.tenant_id !== tenant) invalid();
  return value;
}

export function checkedPolicy(value: Policy, tenant: string): Policy {
  owned(value, tenant);
  if (
    value.version === 0
      ? value.completed_source_days !== null ||
        value.approved_by !== null ||
        value.approved_at !== null ||
        value.rationale !== null
      : !value.approved_at || !value.approved_by || !value.rationale
  )
    invalid();
  return value;
}

export function checkedPage(
  value: CandidatePage,
  tenant: string,
  after: string,
  limit: number,
) {
  owned(value, tenant);
  if (
    value.items.length > limit ||
    value.items.some(
      (item, index) =>
        item.source_session_id <=
        (index ? value.items[index - 1].source_session_id : after),
    )
  )
    invalid();
  if (
    value.next_after !== null &&
    (value.items.length !== limit ||
      value.items.at(-1)?.source_session_id !== value.next_after)
  )
    invalid();
  return value;
}

export function checkedEligibility(
  value: Eligibility,
  tenant: string,
  sourceId: string,
) {
  owned(value, tenant);
  if (value.source_session_id !== sourceId) invalid();
  if (
    value.reason === "eligible" &&
    (!value.policy_version ||
      !value.completion_id ||
      !value.source_ready_at ||
      !value.eligible_after)
  )
    invalid();
  return value;
}

export function checkedRun(
  value: Run,
  tenant: string,
  reference: RunReference,
): Run {
  owned(value, tenant);
  if (
    BigInt(value.version) > MAX_RUN_VERSION ||
    value.id !== reference.id ||
    value.source_session_id !== reference.source_session_id ||
    (reference.completion_id !== undefined &&
      value.completion_id !== reference.completion_id) ||
    (reference.policy_version !== undefined &&
      value.policy_version !== reference.policy_version) ||
    (reference.retention_days !== undefined &&
      value.retention_days !== reference.retention_days) ||
    (reference.approved_by !== undefined &&
      value.approved_by !== reference.approved_by) ||
    (value.state === "done") !== (value.phase === 9) ||
    (value.state === "done") !== (value.finished_at !== null) ||
    (value.state === "failed" && !value.error_code)
  )
    invalid();
  return value;
}

export function policyIntent(
  source: Policy,
  enabled: boolean,
  rawDays: string,
  rawRationale: string,
): RetentionIntent {
  const text = rawDays.trim();
  const days = enabled ? Number(text) : null;
  if (days !== null && (!/^[0-9]{1,4}$/.test(text) || days < 1 || days > 3650))
    throw new ConfigurationValidation(
      "Use a whole number of days from 1 to 3650.",
    );
  if (days === source.completed_source_days)
    throw new ConfigurationValidation(
      "Choose a different retention period or policy state.",
    );
  if (source.version === 2 ** 31 - 1)
    throw new ConfigurationValidation(
      "This policy version requires maintenance.",
    );
  const rationale = readable(rawRationale, 10, 500, "Rationale");
  if (/\p{Cc}/u.test(rationale))
    throw new ConfigurationValidation(
      "Use a rationale without control characters.",
    );
  return { kind: "policy", source, days, rationale };
}

export function runReference(
  intent: Exclude<RetentionIntent, { kind: "policy" }>,
  actor: string,
): RunReference {
  return intent.kind === "retry"
    ? {
        id: intent.source.id,
        source_session_id: intent.source.source_session_id,
        completion_id: intent.source.completion_id,
        policy_version: intent.source.policy_version,
        retention_days: intent.source.retention_days,
        approved_by: intent.source.approved_by,
      }
    : {
        id: intent.id,
        source_session_id: intent.source.source_session_id,
        completion_id: intent.source.completion_id ?? undefined,
        policy_version: intent.source.policy_version,
        retention_days: intent.days,
        approved_by: actor,
      };
}

export async function sendRetentionIntent(
  session: SessionController,
  intent: RetentionIntent,
): Promise<
  { kind: "policy"; policy: Policy } | { kind: "start" | "retry"; run: Run }
> {
  const authority = session.getSnapshot();
  if (authority.status !== "ready" || !authority.user)
    throw new ApiFailure("session_required", "not_sent");
  const actor = authority.user;
  if (actor.role !== "admin") throw new ApiFailure("forbidden", "not_sent");
  if (intent.source.tenant_id !== actor.tenant_id)
    throw new ApiFailure("session_changed", "not_sent");

  if (intent.kind === "policy") {
    const policy = checkedPolicy(
      await session.request(
        "update_retention_policy_api_v1_retention_policy_patch",
        {
          body: {
            version: intent.source.version,
            completed_source_days: intent.days,
            rationale: intent.rationale,
          },
        },
      ),
      actor.tenant_id,
    );
    if (
      policy.version !== intent.source.version + 1 ||
      policy.completed_source_days !== intent.days ||
      policy.rationale !== intent.rationale ||
      policy.approved_by !== actor.id
    )
      invalid();
    return { kind: "policy", policy };
  }

  const reference = runReference(intent, actor.id);
  if (intent.kind === "start") {
    if (
      intent.source.reason !== "eligible" ||
      !intent.source.completion_id ||
      !intent.source.source_ready_at ||
      !intent.source.eligible_after
    )
      throw new ApiFailure("invalid_request", "not_sent");
    const run = checkedRun(
      await session.request("start_retention_run_api_v1_retention_runs_post", {
        body: {
          operation_id: intent.id,
          policy_version: intent.source.policy_version,
          source_session_id: intent.source.source_session_id,
        },
      }),
      actor.tenant_id,
      reference,
    );
    if (
      run.version !== "1" ||
      run.state !== "pending" ||
      run.phase !== 0 ||
      run.attempts !== 0 ||
      run.error_code !== null ||
      Object.values(run.counts).some((count) => count !== "0") ||
      run.source_ready_at !== intent.source.source_ready_at ||
      run.eligible_after !== intent.source.eligible_after
    )
      invalid();
    return { kind: intent.kind, run };
  }

  const prior = intent.source;
  if (prior.state !== "failed" || BigInt(prior.version) >= MAX_RUN_VERSION)
    throw new ApiFailure("invalid_request", "not_sent");
  const run = checkedRun(
    await session.request(
      "retry_retention_run_api_v1_retention_runs__run_id__retry_post",
      {
        path: { run_id: prior.id },
        body: { expected_version: prior.version },
      },
    ),
    actor.tenant_id,
    reference,
  );
  if (
    BigInt(run.version) !== BigInt(prior.version) + BigInt(1) ||
    run.state !== "pending" ||
    run.phase !== prior.phase ||
    run.attempts !== 0 ||
    run.error_code !== null ||
    run.fenced_at !== prior.fenced_at ||
    run.source_ready_at !== prior.source_ready_at ||
    run.eligible_after !== prior.eligible_after ||
    Object.entries(prior.counts).some(
      ([key, count]) => run.counts[key as keyof Run["counts"]] !== count,
    )
  )
    invalid();
  return { kind: intent.kind, run };
}
