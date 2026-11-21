import { ApiFailure, type Inputs, type Outputs } from "../lib/api/client.ts";
import { micros, owned } from "./retention-intent.ts";

export const expiryRead =
  "investigation_expiry_review_api_v1_incidents__incident_id__retention_expiry_get";
export const retireWrite =
  "retire_investigation_api_v1_incidents__incident_id__retention_expiry_post";
export const retiredRead =
  "investigation_retirement_receipt_api_v1_incidents__incident_id__retention_expiry_operations__operation_id__get";
export type Review = Outputs[typeof expiryRead];
export type Receipt = Outputs[typeof retiredRead];
export type Target = { kind: Review["kind"]; id: string };
export type Approval = {
  body: Inputs[typeof retireWrite]["body"];
  days: number;
  actor: string;
};
const day = BigInt("86400000000");

function invalid(): never {
  throw new ApiFailure("invalid_response", "unknown");
}

function checkedTarget<T extends Review | Receipt>(
  value: T,
  tenant: string,
  target: Target,
) {
  owned(value, tenant);
  if (value.kind !== target.kind || value.incident_id !== target.id) invalid();
  return value;
}

export function checkedReview(value: Review, tenant: string, target: Target) {
  checkedTarget(value, tenant, target);
  const closed = value.closed_at === null ? null : micros(value.closed_at);
  const basis =
    value.retention_age_basis_at === null
      ? null
      : micros(value.retention_age_basis_at);
  const cutoff = value.cutoff_at === null ? null : micros(value.cutoff_at);
  const held = value.hold_version % 2 === 1;
  if (
    (value.retention_days === null) !== (cutoff === null) ||
    (value.policy_version === 0 && value.retention_days !== null) ||
    (basis !== null && (closed === null || basis < closed)) ||
    (held && basis !== null)
  )
    invalid();
  const expected: Review["timing"] = held
    ? "held"
    : closed === null
      ? "not_resolved"
      : basis === null
        ? "closure_unverified"
        : cutoff === null
          ? "policy_disabled"
          : basis <= cutoff
            ? "age_reached"
            : "age_not_reached";
  if (value.timing !== expected) invalid();
  return value;
}

export function matchesApproval(view: Review, approval: Approval) {
  const body = approval.body;
  return (
    view.timing === "age_reached" &&
    view.retention_days === approval.days &&
    view.policy_version === body.policy_version &&
    view.hold_version === body.hold_version &&
    view.investigation_version === body.investigation_version &&
    view.retention_age_basis_at !== null &&
    micros(view.retention_age_basis_at) === micros(body.age_basis_at)
  );
}

export function checkedReceipt(
  value: Receipt,
  tenant: string,
  target: Target,
  operation: string,
  expected?: Approval,
) {
  checkedTarget(value, tenant, target);
  if (
    value.operation_id !== operation ||
    value.hold_version % 2 !== 0 ||
    micros(value.retired_at) - micros(value.age_basis_at) <
      BigInt(value.retention_days) * day
  )
    invalid();
  if (
    expected &&
    (value.approved_by !== expected.actor ||
      value.retention_days !== expected.days ||
      value.policy_version !== expected.body.policy_version ||
      value.investigation_version !== expected.body.investigation_version ||
      value.hold_version !== expected.body.hold_version ||
      micros(value.age_basis_at) !== micros(expected.body.age_basis_at) ||
      operation !== expected.body.operation_id)
  )
    invalid();
  return value;
}
