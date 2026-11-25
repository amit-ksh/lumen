import { ApiFailure, type Outputs } from "../lib/api/client.ts";
import type { IdentityReceipt } from "./identity-retention-intent.ts";

export const identityErasurePlanRead =
  "identity_retention_erasure_plan_api_v1_retention_identity_approvals__operation_id__erasure_get";

export type IdentityErasurePlan = Outputs[typeof identityErasurePlanRead];

export const deviceClearLabels = {
  asset_tag: "Asset tag",
  name: "Name",
  profile: "Profile",
  description: "Description",
  archive_reason: "Archive rationale",
} as const;

const retainedDeviceFields = [
  "id",
  "tenant_id",
  "version",
  "created_at",
  "updated_at",
  "archived_at",
];
const retainedSourceFields = [
  "id",
  "tenant_id",
  "sensor_id",
  "capture_segment_id",
  "created_credential_id",
  "fixture_id",
  "simulation_run_id",
  "source_type",
  "provenance",
  "manifest_sha256",
  "content_sha256",
  "record_count",
  "synthetic_start_at",
  "synthetic_end_at",
  "created_at",
];

function exactFields(actual: readonly string[], expected: readonly string[]) {
  return (
    actual.length === expected.length &&
    actual.every((field, i) => field === expected[i])
  );
}

export function checkedIdentityErasurePlan(
  value: IdentityErasurePlan,
  tenant: string,
  receipt: IdentityReceipt,
) {
  const device = receipt.kind === "device";
  if (
    value.tenant_id !== tenant ||
    receipt.tenant_id !== tenant ||
    value.approval_id !== receipt.id ||
    value.kind !== receipt.kind ||
    value.identity_id !== receipt.identity_id ||
    value.policy_version !== receipt.policy_version ||
    value.review_sha256 !== receipt.review_sha256 ||
    (!device && value.execution_available) ||
    !exactFields(
      value.clear_fields,
      device ? Object.keys(deviceClearLabels) : [],
    ) ||
    !exactFields(
      value.preserved_fields,
      device ? retainedDeviceFields : retainedSourceFields,
    )
  )
    throw new ApiFailure("invalid_response", "unknown");
  return value;
}
