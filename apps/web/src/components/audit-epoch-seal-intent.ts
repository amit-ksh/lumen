import { ApiFailure, type Outputs } from "../lib/api/client.ts";
import type { SessionController, SessionState } from "../lib/session.ts";
import { checkedAuditRecord, type AuditRecord } from "./audit-read.ts";
import { micros } from "./retention-intent.ts";

export const epochPreviewRead =
  "audit_epoch_preview_api_v1_audit_epoch_preview_get";
export const epochReceiptRead =
  "audit_epoch_seal_receipt_api_v1_audit_epoch_seals__operation_id__get";
export const epochSealWrite =
  "approve_audit_epoch_api_v1_audit_epoch_seals_post";
export const epochAuditDetail =
  "audit_event_detail_api_v1_audit_events__event_id__get";
export const epochAuditList = "audit_events_api_v1_audit_events_get";
export const epochSealAction = "retention.audit_epoch_sealed";
export const epochSealResource = "audit_epoch_seal";

export type EpochPreview = Outputs[typeof epochPreviewRead];
export type EpochReceipt = Outputs[typeof epochReceiptRead];
export type EpochSealIntent = {
  readonly operationId: string;
  readonly actor: string;
  readonly epoch: number;
  readonly tenant: string;
  readonly preview: EpochPreview & {
    prefix: NonNullable<EpochPreview["prefix"]>;
    seal_plan_sha256: string;
  };
};
export type EpochSealAttempt = {
  intent: EpochSealIntent;
  phase: "sending" | "verify";
};

const dayMicros = BigInt(86_400_000_000);
const secondMicros = BigInt(1_000_000);

function invalid(): never {
  throw new ApiFailure("invalid_response", "unknown");
}

function utcMicros(value: string) {
  const stamp = micros(value);
  const fraction = ((stamp % secondMicros) + secondMicros) % secondMicros;
  const whole = new Date(
    Number((stamp - fraction) / BigInt(1000)),
  ).toISOString();
  return (
    whole.slice(0, -5) + "." + String(fraction).padStart(6, "0") + "+00:00"
  );
}

async function fingerprint(domain: string, facts: object) {
  const bytes = new TextEncoder().encode(JSON.stringify([domain, facts]));
  const digest = await crypto.subtle.digest("SHA-256", bytes);
  return Array.from(new Uint8Array(digest), (value) =>
    value.toString(16).padStart(2, "0"),
  ).join("");
}

function planFingerprint(
  input: Pick<
    EpochReceipt,
    | "tenant_id"
    | "retention_days"
    | "max_entries"
    | "head_sequence"
    | "head_hash"
    | "through_sequence"
    | "through_hash"
    | "latest_occurred_at"
    | "dependency_sha256"
  >,
) {
  return fingerprint("audit-epoch-plan-v1", [
    input.tenant_id,
    input.retention_days,
    input.max_entries,
    input.head_sequence,
    input.head_hash,
    input.through_sequence,
    input.through_hash,
    utcMicros(input.latest_occurred_at),
    input.dependency_sha256,
  ]);
}

function matchesAuthority(state: SessionState, intent: EpochSealIntent) {
  return (
    state.status === "ready" &&
    state.epoch === intent.epoch &&
    state.user?.role === "admin" &&
    state.user.id === intent.actor &&
    state.user.tenant_id === intent.tenant
  );
}

export async function reviewedEpochSeal(
  state: SessionState,
  preview: EpochPreview,
  operationId: string,
): Promise<EpochSealIntent> {
  const { verification, prefix, seal_plan_sha256: plan } = preview;
  const user = state.user;
  if (
    state.status !== "ready" ||
    user?.role !== "admin" ||
    user.tenant_id !== verification.tenant_id ||
    !preview.seal_execution_available ||
    verification.status !== "verified" ||
    !prefix ||
    !plan
  )
    throw new ApiFailure("forbidden", "not_sent");
  const digest = await planFingerprint({
    tenant_id: user.tenant_id,
    retention_days: preview.retention_days,
    max_entries: verification.max_entries,
    head_sequence: verification.head_sequence,
    head_hash: verification.head_hash,
    through_sequence: prefix.through_sequence,
    through_hash: prefix.through_hash,
    latest_occurred_at: prefix.latest_occurred_at,
    dependency_sha256: prefix.dependency_sha256,
  });
  if (digest !== plan) invalid();
  return {
    operationId,
    actor: user.id,
    epoch: state.epoch,
    tenant: user.tenant_id,
    preview: { ...preview, prefix, seal_plan_sha256: plan },
  };
}

export async function checkedEpochReceipt(
  value: EpochReceipt,
  tenant: string,
  operationId: string,
  intent?: EpochSealIntent,
) {
  const head = BigInt(value.head_sequence);
  const through = BigInt(value.through_sequence);
  const cutoff = micros(value.cutoff);
  if (
    value.tenant_id !== tenant ||
    value.id !== operationId ||
    through < BigInt(1) ||
    through > head ||
    head >= BigInt(10_000) ||
    head > BigInt(value.max_entries) ||
    (head === through && value.head_hash !== value.through_hash) ||
    micros(value.latest_occurred_at) > cutoff ||
    micros(value.checked_at) - cutoff !==
      BigInt(value.retention_days) * dayMicros ||
    (intent &&
      (value.actor_id !== intent.actor ||
        value.plan_sha256 !== intent.preview.seal_plan_sha256))
  )
    invalid();
  if ((await planFingerprint(value)) !== value.plan_sha256) invalid();
  return value;
}

export async function checkedEpochAudit(
  audit: AuditRecord,
  receipt: EpochReceipt,
) {
  checkedAuditRecord(audit, receipt.tenant_id, receipt.audit_id);
  if (
    audit.action !== epochSealAction ||
    audit.resource_type !== epochSealResource ||
    audit.resource_id !== receipt.id ||
    audit.actor_id !== receipt.actor_id ||
    BigInt(audit.sequence) !== BigInt(receipt.head_sequence) + BigInt(1) ||
    audit.previous_hash !== receipt.head_hash ||
    !("audit_epoch_seal_sha256" in audit.metadata)
  )
    invalid();
  // Pydantic's JSON-mode receipt uses sorted ASCII keys and UTC time strings.
  const canonical = Object.fromEntries(
    Object.entries(receipt).sort(([left], [right]) =>
      left < right ? -1 : left > right ? 1 : 0,
    ),
  );
  if (
    (await fingerprint("audit-epoch-receipt-v1", canonical)) !==
    audit.metadata.audit_epoch_seal_sha256
  )
    invalid();
  return receipt;
}

export async function sendEpochSeal(
  session: SessionController,
  intent: EpochSealIntent,
  current?: EpochPreview,
) {
  const authority = session.getSnapshot();
  if (!matchesAuthority(authority, intent))
    throw new ApiFailure("session_changed", "not_sent");
  if (
    !current ||
    !current.seal_execution_available ||
    current.seal_plan_sha256 !== intent.preview.seal_plan_sha256
  )
    throw new ApiFailure("conflict", "not_sent");
  const checked = await reviewedEpochSeal(
    authority,
    current,
    intent.operationId,
  );
  if (session.getSnapshot() !== authority || checked.actor !== intent.actor)
    throw new ApiFailure("session_changed", "not_sent");
  const receipt = await session.request(epochSealWrite, {
    body: {
      operation_id: intent.operationId,
      retention_days: intent.preview.retention_days,
      max_entries: intent.preview.verification.max_entries,
      plan_sha256: intent.preview.seal_plan_sha256,
      confirm_seal: true,
    },
  });
  return checkedEpochReceipt(
    receipt,
    intent.tenant,
    intent.operationId,
    intent,
  );
}
