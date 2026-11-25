import { ApiFailure, type Inputs, type Outputs } from "../lib/api/client.ts";
import * as validators from "../lib/api/generated/validators.cjs";
import { ConfigurationValidation } from "./configuration-values.ts";

export type AuditRecord =
  Outputs["audit_event_detail_api_v1_audit_events__event_id__get"];
export type AuditPage = Outputs["audit_events_api_v1_audit_events_get"];
export type AuditFilters = NonNullable<
  Inputs["audit_events_api_v1_audit_events_get"]["query"]
>;
export type AuditAnchors = Outputs["audit_anchors_api_v1_audit_anchors_get"];
export type AuditVerification =
  Outputs["audit_verification_api_v1_audit_verify_get"];

function reject(): never {
  throw new ApiFailure("invalid_response", "unknown");
}
const maximumSequence = BigInt("9223372036854775807");
export function auditFilters(
  values: Partial<
    Record<"action" | "resource_type" | "resource_id" | "actor_id", string>
  >,
): AuditFilters {
  const query: Record<string, string> = {};
  for (const name of [
    "action",
    "resource_type",
    "resource_id",
    "actor_id",
  ] as const) {
    const value = (values[name] ?? "").trim();
    if (value) query[name] = name.endsWith("_id") ? value.toLowerCase() : value;
  }
  if (!validators.request_audit_events_api_v1_audit_events_get({ query }))
    throw new ConfigurationValidation(
      "Use a supported recorded action/type and complete UUID references.",
    );
  return query as AuditFilters;
}
function sequence(value: string, minimum = BigInt(0)): bigint {
  if (!/^(?:0|[1-9][0-9]{0,18})$/.test(value)) reject();
  const integer = BigInt(value);
  if (integer < minimum || integer > maximumSequence) reject();
  return integer;
}
export function checkedAuditRecord(
  row: AuditRecord,
  tenant: string,
  id?: string,
): AuditRecord {
  const positiveApproval =
    row.action === "retention.positive_evidence_approved";
  const positiveErasure =
    row.action === "retention.positive_evidence_erasure_authorized";
  const positiveChunk = row.action === "retention.positive_erasure_chunk";
  const configuration =
    row.action === "retention.configuration_revision_approved";
  const configurationErasure =
    row.action === "retention.configuration_revision_erased";
  const identityApproval = row.action === "retention.identity_approved";
  const deviceErasure = row.action === "retention.device_content_erased";
  const epochSeal = row.action === "retention.audit_epoch_sealed";
  if (
    row.tenant_id !== tenant ||
    (id !== undefined && row.id !== id) ||
    (row.actor_type === "user") !== (row.actor_id !== null) ||
    (row.action === "export.prepared") !== "export" in row.metadata ||
    (row.action === "export.prepared") !==
      (row.resource_type === "metadata_export") ||
    (row.action === "retention.investigation_content_erased") !==
      "investigation_retirement_sha256" in row.metadata ||
    (row.action === "retention.investigation_content_erased") !==
      (row.resource_type === "investigation_retirement") ||
    positiveApproval !== "positive_evidence_approval_sha256" in row.metadata ||
    positiveApproval !== (row.resource_type === "positive_evidence_expiry") ||
    (positiveErasure || positiveChunk) !==
      "positive_evidence_erasure_sha256" in row.metadata ||
    positiveChunk !== (row.resource_type === "positive_erasure_chunk") ||
    positiveErasure !== (row.resource_type === "positive_evidence_erasure") ||
    configuration !== "configuration_approval_sha256" in row.metadata ||
    configuration !==
      (row.resource_type === "configuration_retention_approval") ||
    configurationErasure !== "configuration_erasure_sha256" in row.metadata ||
    configurationErasure !==
      (row.resource_type === "configuration_revision_erasure") ||
    identityApproval !== "identity_approval_sha256" in row.metadata ||
    identityApproval !==
      (row.resource_type === "identity_retention_approval") ||
    deviceErasure !== "device_erasure_sha256" in row.metadata ||
    deviceErasure !== (row.resource_type === "device_identity_erasure") ||
    epochSeal !== "audit_epoch_seal_sha256" in row.metadata ||
    epochSeal !== (row.resource_type === "audit_epoch_seal") ||
    ((row.action === "retention.investigation_content_erased" ||
      positiveApproval ||
      positiveErasure ||
      positiveChunk ||
      configuration ||
      configurationErasure ||
      identityApproval ||
      deviceErasure ||
      epochSeal) &&
      (row.actor_type !== (positiveChunk ? "system" : "user") ||
        row.metadata.outcome !== "success" ||
        row.metadata.reason_code !== "retention_approved" ||
        row.metadata.fields_changed.length > 0))
  )
    reject();
  sequence(row.sequence, BigInt(1));
  return row;
}
export function checkedAuditPage(
  page: AuditPage,
  tenant: string,
  filters: AuditFilters,
): AuditPage {
  if (
    page.items.length > (filters.limit ?? 50) ||
    (page.next_cursor && !page.items.length)
  )
    reject();
  const ids = new Set<string>();
  let previous = maximumSequence + BigInt(1);
  for (const row of page.items) {
    checkedAuditRecord(row, tenant);
    const at = sequence(row.sequence, BigInt(1));
    if (ids.has(row.id) || at >= previous) reject();
    ids.add(row.id);
    previous = at;
    for (const name of [
      "action",
      "resource_type",
      "resource_id",
      "actor_id",
    ] as const)
      if (filters[name] !== undefined && row[name] !== filters[name]) reject();
  }
  return page;
}
export function checkedAuditVerification(
  result: AuditVerification,
  tenant: string,
  bound: number,
): AuditVerification {
  if (
    result.tenant_id !== tenant ||
    result.max_entries !== bound ||
    !Number.isSafeInteger(result.checked_count) ||
    result.checked_count < 0 ||
    result.checked_count > bound
  )
    reject();
  const head = sequence(result.head_sequence);
  if (result.status === "verified" && head !== BigInt(result.checked_count))
    reject();
  if (
    result.status === "incomplete" &&
    (head <= BigInt(bound) || result.checked_count !== 0)
  )
    reject();
  // Invalid head/count may disagree; that discrepancy is the actual evidence.
  return result;
}
export function checkedAuditAnchors(result: AuditAnchors): AuditAnchors {
  let previous = BigInt(0);
  let index = Number.MAX_SAFE_INTEGER;
  if (result.items.length > 50) reject();
  for (const item of [...result.items].reverse()) {
    const at = sequence(item.last_sequence, BigInt(1));
    if (at <= previous) reject();
    previous = at;
  }
  for (const item of result.items) {
    if (!Number.isSafeInteger(item.anchor_index) || item.anchor_index >= index)
      reject();
    index = item.anchor_index;
  }
  const status = result.status;
  if (
    (status.state === "none") !== (result.items.length === 0) ||
    status.anchor_count < result.items.length ||
    (status.anchored_sequence !== null &&
      result.items.length > 0 &&
      status.anchored_sequence !== result.items[0].last_sequence)
  )
    reject();
  return result;
}
