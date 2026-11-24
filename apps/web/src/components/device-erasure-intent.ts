import { ApiFailure, type Outputs } from "../lib/api/client.ts";
import type { SessionController } from "../lib/session.ts";
import type { DeviceRead } from "./device-read.ts";
import { micros } from "./retention-intent.ts";
import type { IdentityErasurePlan } from "./identity-erasure-intent.ts";

export const deviceErasureReceiptRead =
  "retained_device_erasure_receipt_api_v1_retention_device_erasures__operation_id__get";
const deviceErasureWrite =
  "erase_retained_device_api_v1_retention_identity_approvals__operation_id__erasure_post";
export const deviceDetailRead = "device_detail_api_v1_devices__device_id__get";
export const devicePageRead = "devices_api_v1_devices_get";

export type DeviceErasureReceipt = Outputs[typeof deviceErasureReceiptRead];
export type ArchivedDeviceHeader = Pick<
  DeviceRead,
  "id" | "tenant_id" | "version" | "created_at" | "updated_at"
> & { archived_at: string };
export type RetainedDevice = Extract<DeviceRead, { state: "erased" }>;
export type DeviceErasureIntent = {
  operationId: string;
  actor: string;
  approvedAt: string;
  plan: IdentityErasurePlan;
  header: ArchivedDeviceHeader;
};
export type DeviceErasureAttempt = {
  intent: DeviceErasureIntent;
  phase: "sending" | "verify" | "verified";
};

function invalid(): never {
  throw new ApiFailure("invalid_response", "unknown");
}

export function archivedDeviceHeader(
  device?: DeviceRead,
): ArchivedDeviceHeader | undefined {
  if (!device || "state" in device || !device.archived_at) return;
  const { id, tenant_id, version, created_at, updated_at, archived_at } =
    device;
  return { id, tenant_id, version, created_at, updated_at, archived_at };
}

function sameHeader(
  actual: ArchivedDeviceHeader,
  expected: ArchivedDeviceHeader,
) {
  return (
    actual.id === expected.id &&
    actual.tenant_id === expected.tenant_id &&
    actual.version === expected.version &&
    micros(actual.created_at) === micros(expected.created_at) &&
    micros(actual.updated_at) === micros(expected.updated_at) &&
    micros(actual.archived_at) === micros(expected.archived_at)
  );
}

export function checkedDeviceErasureReceipt(
  value: DeviceErasureReceipt,
  tenant: string,
  deviceId: string,
  operationId: string,
  intent?: DeviceErasureIntent,
) {
  if (
    value.tenant_id !== tenant ||
    value.device_id !== deviceId ||
    value.id !== operationId ||
    micros(value.erased_at) < micros(value.archived_at) ||
    (intent &&
      (value.actor_id !== intent.actor ||
        value.approval_id !== intent.plan.approval_id ||
        value.plan_sha256 !== intent.plan.plan_sha256 ||
        value.device_version !== intent.header.version ||
        micros(value.archived_at) !== micros(intent.header.archived_at) ||
        micros(value.erased_at) < micros(intent.approvedAt)))
  )
    invalid();
  return value;
}

export function checkedRetainedDevice(
  value: DeviceRead,
  receipt: DeviceErasureReceipt,
  header?: ArchivedDeviceHeader,
): RetainedDevice {
  if (
    !("state" in value) ||
    value.state !== "erased" ||
    value.erasure_id !== receipt.id ||
    value.id !== receipt.device_id ||
    value.tenant_id !== receipt.tenant_id ||
    value.version !== receipt.device_version ||
    micros(value.archived_at) !== micros(receipt.archived_at) ||
    micros(value.created_at) > micros(value.archived_at) ||
    micros(value.archived_at) > micros(value.updated_at) ||
    micros(value.updated_at) > micros(receipt.erased_at) ||
    (header && !sameHeader(value, header))
  )
    invalid();
  return value;
}

export async function sendDeviceErasure(
  session: SessionController,
  { operationId, actor, plan, header, approvedAt }: DeviceErasureIntent,
  current?: IdentityErasurePlan,
) {
  const authority = session.getSnapshot();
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
    plan.kind !== "device" ||
    current.kind !== "device" ||
    header.tenant_id !== plan.tenant_id ||
    header.id !== plan.identity_id ||
    current.tenant_id !== plan.tenant_id ||
    current.identity_id !== plan.identity_id ||
    current.approval_id !== plan.approval_id ||
    current.policy_version !== plan.policy_version ||
    current.review_sha256 !== plan.review_sha256 ||
    current.plan_sha256 !== plan.plan_sha256 ||
    micros(approvedAt) < micros(header.archived_at)
  )
    throw new ApiFailure("conflict", "not_sent");
  const result = await session.request(deviceErasureWrite, {
    path: { operation_id: plan.approval_id },
    body: {
      operation_id: operationId,
      plan_sha256: plan.plan_sha256,
      confirm_erasure: true,
    },
  });
  return checkedDeviceErasureReceipt(
    result,
    plan.tenant_id,
    header.id,
    operationId,
    {
      actor,
      approvedAt,
      operationId,
      plan,
      header,
    },
  );
}
