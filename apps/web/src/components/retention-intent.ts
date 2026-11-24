import { ApiFailure, type Outputs } from "../lib/api/client.ts";
import type { SessionController } from "../lib/session.ts";
import { ConfigurationValidation, readable } from "./configuration-values.ts";

export const MAX_RUN_VERSION = BigInt("9223372036854775807");

export const policyRead = "retention_policy_api_v1_retention_policy_get";
export const candidateRead =
  "retention_candidates_api_v1_retention_candidates_get";
export const eligibilityRead =
  "retention_eligibility_api_v1_retention_candidates__source_id__get";
export const signalEvidenceRead =
  "signal_evidence_review_api_v1_retention_signal_incidents__incident_id__evidence_get";
export const positiveEvidenceRead =
  "positive_evidence_review_api_v1_retention_candidates__source_id__positive_evidence_get";
export const identityReviewRead =
  "identity_retention_review_api_v1_retention_identities__kind___identity_id__get";
export const configurationReviewRead =
  "configuration_retention_review_api_v1_retention_configuration_revisions__kind___revision_id__get";
export const positiveErasureRead =
  "positive_evidence_erasure_review_api_v1_retention_positive_expiries__expiry_id__erasure_get";
export const positiveExpiryRead =
  "positive_evidence_expiry_receipt_api_v1_retention_positive_expiries__operation_id__get";
const positiveExpiryWrite =
  "approve_positive_evidence_expiry_api_v1_retention_candidates__source_id__positive_evidence_expiry_post";
export const runRead = "retention_run_api_v1_retention_runs__run_id__get";

export const sessionPreviewRead =
  "session_retention_preview_api_v1_retention_sessions_get";
export const sessionRunRead =
  "session_retention_run_api_v1_retention_session_runs__run_id__get";

export const credentialPreviewRead =
  "credential_retention_preview_api_v1_retention_credentials_get";
export const credentialRunRead =
  "credential_retention_run_api_v1_retention_credential_runs__run_id__get";

export const heartbeatPreviewRead =
  "heartbeat_retention_preview_api_v1_retention_heartbeats_get";
export const heartbeatRunRead =
  "heartbeat_retention_run_api_v1_retention_heartbeat_runs__run_id__get";

const batchStart = {
  session: "start_session_retention_run_api_v1_retention_session_runs_post",
  credential:
    "start_credential_retention_run_api_v1_retention_credential_runs_post",
  heartbeat:
    "start_heartbeat_retention_run_api_v1_retention_heartbeat_runs_post",
} as const;

export type Policy = Outputs[typeof policyRead];
const policyFields = [
  "completed_source_days",
  "expired_session_days",
  "revoked_credential_days",
  "heartbeat_diagnostics_days",
  "closed_investigation_days",
  "positive_evidence_days",
  "configuration_revision_days",
  "archived_device_days",
  "completed_source_identity_days",
  "dns_observation_days",
  "passive_identity_days",
  "external_import_days",
] as const;
export type PolicyField = (typeof policyFields)[number];
export type BatchKind = keyof typeof batchStart;
export type BatchPreview = Outputs[typeof sessionPreviewRead];
export type BatchRun = Outputs[
  typeof sessionRunRead | typeof credentialRunRead | typeof heartbeatRunRead];
export type BatchRunReference = Pick<
  BatchRun,
  "id" | "policy_version" | "retention_days" | "approved_by"
> & { preview_cutoff_at: string };
export type BatchCleanupIntent = {
  kind: BatchKind;
  source: BatchPreview;
  reference: BatchRunReference;
};
export type CandidatePage = Outputs[typeof candidateRead];
export type Candidate = CandidatePage["items"][number];
export type Eligibility = Outputs[typeof eligibilityRead];
export type PositiveEvidence = Outputs[typeof positiveEvidenceRead];
export type PositiveExpiryReceipt = Outputs[typeof positiveExpiryRead];
export type PositiveExpiryIntent = {
  source: PositiveEvidence;
  operationId: string;
  actor: string;
};
export type Run = Outputs[typeof runRead];
export type RunReference = Pick<Run, "id" | "source_session_id"> &
  Partial<
    Pick<
      Run,
      "completion_id" | "policy_version" | "retention_days" | "approved_by"
    >
  >;

export type RetentionIntent =
  | {
      kind: "policy";
      source: Policy;
      field: PolicyField;
      days: number | null;
      rationale: string;
    }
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
      ? policyFields.some((field) => value[field] !== null) ||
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
  if (
    value.source_session_id !== sourceId ||
    (value.positive_expiry_id !== null && value.reason !== "already_expired")
  )
    invalid();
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

export function checkedPositiveEvidence(
  value: PositiveEvidence,
  tenant: string,
  sourceId: string,
) {
  owned(value, tenant);
  if (
    value.source_session_id !== sourceId ||
    value.source_count < 1 ||
    value.unfinalized_source_count > value.source_count ||
    value.network_investigation_count > value.alert_count ||
    value.unretired_network_count > value.network_investigation_count ||
    value.held_network_count > value.network_investigation_count ||
    value.held_manual_count > value.attached_manual_count ||
    (!value.alert_count &&
      (value.source_count !== 1 || value.attached_manual_count > 0))
  )
    invalid();
  const { timing } = value;
  const measured =
    timing.status === "age_not_reached" || timing.status === "age_reached";
  const pending = !value.alert_count
    ? "no_positive_evidence"
    : timing.retention_days === null
      ? "policy_disabled"
      : value.held_network_count || value.held_manual_count
        ? "held"
        : value.unretired_network_count || value.attached_manual_count
          ? "investigation_pending"
          : value.unfinalized_source_count
            ? "source_work_incomplete"
            : null;
  if (
    (timing.retention_days !== null && timing.policy_version < 1) ||
    (pending === null ? !measured : timing.status !== pending) ||
    (measured
      ? !timing.age_basis_at ||
        !timing.eligible_at ||
        !timing.component_sha256 ||
        timing.retention_days === null ||
        !samePeriod(
          timing.age_basis_at,
          timing.eligible_at,
          timing.retention_days,
        )
      : timing.age_basis_at !== null ||
        timing.eligible_at !== null ||
        timing.component_sha256 !== null)
  )
    invalid();
  return value;
}

function samePeriod(basis: string, end: string, days: number) {
  return micros(end) - micros(basis) === BigInt(days) * BigInt(86_400_000_000);
}

export function checkedPositiveExpiryReceipt(
  value: PositiveExpiryReceipt,
  tenant: string,
  operationId: string,
  attempt?: PositiveExpiryIntent,
) {
  owned(value, tenant);
  if (
    value.id !== operationId ||
    value.source_count < 1 ||
    value.case_count < 1 ||
    value.case_count > value.alert_count ||
    value.source_count + value.case_count + value.alert_count > 10_000 ||
    !samePeriod(value.age_basis_at, value.eligible_at, value.retention_days) ||
    micros(value.approved_at) < micros(value.eligible_at)
  )
    invalid();
  if (attempt) {
    const { source } = attempt;
    const { timing } = source;
    if (
      attempt.operationId !== value.id ||
      source.tenant_id !== tenant ||
      source.source_session_id !== value.review_source_id ||
      attempt.actor !== value.approved_by ||
      timing.policy_version !== value.policy_version ||
      timing.retention_days !== value.retention_days ||
      timing.component_sha256 !== value.component_sha256 ||
      !timing.age_basis_at ||
      !timing.eligible_at ||
      micros(timing.age_basis_at) !== micros(value.age_basis_at) ||
      micros(timing.eligible_at) !== micros(value.eligible_at) ||
      source.source_count !== value.source_count ||
      source.network_investigation_count !== value.case_count ||
      source.alert_count !== value.alert_count
    )
      invalid();
  }
  return value;
}

export async function sendPositiveExpiry(
  session: SessionController,
  intent: PositiveExpiryIntent,
  latest: PositiveEvidence | undefined,
) {
  const { source, actor, operationId } = intent;
  const authority = retentionActor(session, source.tenant_id);
  if (authority.id !== actor)
    throw new ApiFailure("session_changed", "not_sent");
  const { timing } = source;
  if (
    !latest ||
    latest.tenant_id !== source.tenant_id ||
    latest.source_session_id !== source.source_session_id ||
    timing.status !== "age_reached" ||
    latest.timing.status !== "age_reached" ||
    !timing.component_sha256 ||
    latest.timing.component_sha256 !== timing.component_sha256 ||
    latest.timing.policy_version !== timing.policy_version ||
    latest.timing.retention_days !== timing.retention_days ||
    latest.timing.age_basis_at !== timing.age_basis_at ||
    latest.timing.eligible_at !== timing.eligible_at ||
    latest.source_count !== source.source_count ||
    latest.alert_count !== source.alert_count ||
    latest.network_investigation_count !== source.network_investigation_count
  )
    throw new ApiFailure("conflict", "not_sent");
  return checkedPositiveExpiryReceipt(
    await session.request(positiveExpiryWrite, {
      path: { source_id: source.source_session_id },
      body: {
        confirm_expiry: true,
        operation_id: operationId,
        policy_version: timing.policy_version,
        component_sha256: timing.component_sha256,
      },
    }),
    source.tenant_id,
    operationId,
    intent,
  );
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
  field: PolicyField = "completed_source_days",
): RetentionIntent {
  const text = rawDays.trim();
  const days = enabled ? Number(text) : null;
  if (days !== null && (!/^[0-9]{1,4}$/.test(text) || days < 1 || days > 3650))
    throw new ConfigurationValidation(
      "Use a whole number of days from 1 to 3650.",
    );
  if (days === source[field])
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
  return { kind: "policy", source, field, days, rationale };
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

function retentionActor(session: SessionController, tenant: string) {
  const authority = session.getSnapshot();
  if (authority.status !== "ready" || !authority.user)
    throw new ApiFailure("session_required", "not_sent");
  const actor = authority.user;
  if (actor.role !== "admin") throw new ApiFailure("forbidden", "not_sent");
  if (tenant !== actor.tenant_id)
    throw new ApiFailure("session_changed", "not_sent");

  return actor;
}

export async function sendRetentionIntent(
  session: SessionController,
  intent: RetentionIntent,
): Promise<
  { kind: "policy"; policy: Policy } | { kind: "start" | "retry"; run: Run }
> {
  const actor = retentionActor(session, intent.source.tenant_id);

  if (intent.kind === "policy") {
    const policy = checkedPolicy(
      await session.request(
        "update_retention_policy_api_v1_retention_policy_patch",
        {
          body: {
            version: intent.source.version,
            [intent.field]: intent.days,
            rationale: intent.rationale,
          },
        },
      ),
      actor.tenant_id,
    );
    if (
      policy.version !== intent.source.version + 1 ||
      policy[intent.field] !== intent.days ||
      policyFields.some(
        (field) =>
          field !== intent.field && policy[field] !== intent.source[field],
      ) ||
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

export function checkedBatchPreview(value: BatchPreview, tenant: string) {
  owned(value, tenant);
  if (
    (value.cutoff_at === null &&
      (value.eligible_in_next_batch !== 0 || value.more_eligible)) ||
    (value.cutoff_at !== null && value.policy_version === 0) ||
    (value.more_eligible && value.eligible_in_next_batch !== 100)
  )
    invalid();
  return value;
}

export function micros(value: string) {
  const milliseconds = Date.parse(value);
  if (!Number.isFinite(milliseconds)) invalid();
  const fraction = /\.(\d{1,6})(?:Z|[+-]\d\d:\d\d)$/.exec(value)?.[1] ?? "";
  return (
    BigInt(milliseconds) * BigInt(1000) +
    BigInt(fraction.padEnd(6, "0").slice(3))
  );
}

export function checkedBatchRun(
  value: BatchRun,
  tenant: string,
  kind: BatchKind,
  reference: BatchRunReference,
) {
  checkedBatchReceipt(value, tenant, kind, reference.id);
  if (
    value.policy_version !== reference.policy_version ||
    value.retention_days !== reference.retention_days ||
    value.approved_by !== reference.approved_by ||
    micros(value.cutoff_at) < micros(reference.preview_cutoff_at)
  )
    invalid();
  return value;
}

export function checkedBatchReceipt(
  value: BatchRun,
  tenant: string,
  kind: BatchKind,
  reference: string,
) {
  owned(value, tenant);
  const receiptKind =
    "diagnostics_erased" in value
      ? "heartbeat"
      : "proofs_erased" in value
        ? "credential"
        : "session";
  if (
    value.id !== reference ||
    receiptKind !== kind ||
    micros(value.executed_at) - micros(value.cutoff_at) !==
      BigInt(value.retention_days) * BigInt(86_400_000_000)
  )
    invalid();
  return value;
}

export async function sendBatchCleanup(
  session: SessionController,
  intent: BatchCleanupIntent,
) {
  const actor = retentionActor(session, intent.source.tenant_id);
  const { kind, reference } = intent;
  if (
    reference.approved_by !== actor.id ||
    intent.source.policy_version !== reference.policy_version ||
    intent.source.cutoff_at !== reference.preview_cutoff_at ||
    !intent.source.eligible_in_next_batch
  )
    throw new ApiFailure("invalid_request", "not_sent");
  return checkedBatchRun(
    await session.request(batchStart[kind], {
      body: {
        operation_id: reference.id,
        policy_version: reference.policy_version,
      },
    }),
    actor.tenant_id,
    kind,
    reference,
  );
}
