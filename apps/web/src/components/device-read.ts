import { ApiFailure, type Inputs, type Outputs } from "../lib/api/client.ts";
import type { SessionState } from "../lib/session.ts";

export type DeviceRead =
  Outputs["device_detail_api_v1_devices__device_id__get"];
export type DevicePage = Outputs["devices_api_v1_devices_get"];
export type DeviceListQuery = NonNullable<
  Inputs["devices_api_v1_devices_get"]["query"]
>;

function invalid(): never {
  throw new ApiFailure("invalid_response", "unknown");
}

function checkedDevice(value: DeviceRead, reader: SessionState["user"]) {
  if (
    !reader ||
    value.tenant_id !== reader.tenant_id ||
    ("state" in value &&
      (value.state !== "erased" ||
        value.archived_at === null ||
        (value.erasure_id !== null) !== (reader.role === "admin")))
  )
    invalid();
  return value;
}

export function checkedDeviceDetail(
  value: DeviceRead,
  reader: SessionState["user"],
  id: string,
) {
  if (value.id !== id) invalid();
  return checkedDevice(value, reader);
}

export function checkedDevicePage(
  page: DevicePage,
  reader: SessionState["user"],
  query: DeviceListQuery,
) {
  if (
    page.items.length > (query.limit ?? 50) ||
    (page.next_cursor !== null && page.next_cursor !== page.items.at(-1)?.id)
  )
    invalid();
  let previous = query.after ?? "";
  for (const item of page.items) {
    checkedDevice(item, reader);
    if (
      item.id <= previous ||
      (!query.include_archived && item.archived_at !== null)
    )
      invalid();
    previous = item.id;
  }
  return page;
}

export function deviceOptionLabel(device: DeviceRead) {
  if ("state" in device) return `Retained device · ${device.id}`;
  return `${device.asset_tag} · ${device.name}${device.archived_at ? " · archived" : ""}`;
}
