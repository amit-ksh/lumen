import { ApiFailure, type Inputs, type Outputs } from "../lib/api/client.ts";
import type { SessionController } from "../lib/session.ts";
import * as validators from "../lib/api/generated/validators.cjs";
import { ConfigurationValidation, readable } from "./configuration-values.ts";
import type { Segment } from "./identity-draft.ts";

export type Sensor = Outputs["sensor_detail_api_v1_sensors__sensor_id__get"];
export type SensorAction = "rename" | "rotate" | "revoke";
export type SensorDraft = {
  slug: string;
  name: string;
  mode: Sensor["capture_mode"];
  sensorInterface: string;
};
type Reference = Pick<
  Sensor,
  | "id"
  | "tenant_id"
  | "slug"
  | "name"
  | "capture_segment_id"
  | "capture_scope"
  | "capture_mode"
  | "sensor_interface"
  | "version"
  | "created_at"
  | "credential_status"
  | "heartbeat_sequence"
>;
export type SensorIntent =
  | {
      kind: "create";
      operation: "create_sensor_api_v1_sensors_post";
      args: Inputs["create_sensor_api_v1_sensors_post"];
      scope: Readonly<{
        tenant: string;
        segment: string;
        captureScope: string;
      }>;
    }
  | {
      kind: "rename";
      operation: "rename_sensor_api_v1_sensors__sensor_id__patch";
      args: Inputs["rename_sensor_api_v1_sensors__sensor_id__patch"];
      source: Readonly<Reference>;
    }
  | {
      kind: "rotate";
      operation: "rotate_token_api_v1_sensors__sensor_id__rotate_token_post";
      args: Inputs["rotate_token_api_v1_sensors__sensor_id__rotate_token_post"];
      source: Readonly<Reference>;
    }
  | {
      kind: "revoke";
      operation: "revoke_token_api_v1_sensors__sensor_id__revoke_token_post";
      args: Inputs["revoke_token_api_v1_sensors__sensor_id__revoke_token_post"];
      source: Readonly<Reference>;
    };
export type SensorReceipt = { sensor: Sensor; token?: string };

export function buildSensorCreate(
  tenant: string,
  segment: Segment,
  draft: SensorDraft,
): SensorIntent {
  if (segment.tenant_id !== tenant)
    throw new ConfigurationValidation(
      "The current capture scope must belong to this workspace.",
    );
  const args: Inputs["create_sensor_api_v1_sensors_post"] = {
    body: {
      slug: draft.slug.trim(),
      name: readable(draft.name, 1, 100, "Sensor name"),
      capture_segment_id: segment.id,
      capture_mode: draft.mode,
      sensor_interface: draft.sensorInterface.trim()
        ? readable(draft.sensorInterface, 1, 100, "Declared interface")
        : null,
    },
  };
  if (!validators.request_create_sensor_api_v1_sensors_post(args))
    throw new ConfigurationValidation(
      "Check the stable slug, name, declared mode and capture segment.",
    );
  Object.freeze(args.body);
  Object.freeze(args);
  return Object.freeze({
    kind: "create",
    operation: "create_sensor_api_v1_sensors_post",
    args,
    scope: Object.freeze({
      tenant,
      segment: segment.id,
      captureScope: segment.capture_scope,
    }),
  });
}

export function buildSensorChange(
  source: Sensor,
  kind: SensorAction,
  value: string,
): SensorIntent {
  if (
    !Number.isInteger(source.version) ||
    source.version < 1 ||
    source.version >= 2 ** 31 - 1
  )
    throw new ConfigurationValidation(
      "The current registry version must be confirmed before editing.",
    );
  const {
    id,
    tenant_id,
    slug,
    name,
    capture_segment_id,
    capture_scope,
    capture_mode,
    sensor_interface,
    version,
    created_at,
    credential_status,
    heartbeat_sequence,
  } = source;
  const reference = Object.freeze({
    id,
    tenant_id,
    slug,
    name,
    capture_segment_id,
    capture_scope,
    capture_mode,
    sensor_interface,
    version,
    created_at,
    credential_status,
    heartbeat_sequence,
  });
  const path = Object.freeze({ sensor_id: id });
  if (kind === "rename") {
    const args = {
      path,
      body: Object.freeze({
        version,
        name: readable(value, 1, 100, "Sensor name"),
      }),
    };
    if (
      !validators.request_rename_sensor_api_v1_sensors__sensor_id__patch(args)
    )
      throw new ConfigurationValidation(
        "Check the sensor and registry version.",
      );
    return Object.freeze({
      kind,
      operation: "rename_sensor_api_v1_sensors__sensor_id__patch",
      args: Object.freeze(args),
      source: reference,
    });
  }
  const args = Object.freeze({
    path,
    body: Object.freeze({
      version,
      rationale: readable(value, 10, 500, "Credential rationale"),
    }),
  });
  if (
    !validators.request_rotate_token_api_v1_sensors__sensor_id__rotate_token_post(
      args,
    )
  )
    throw new ConfigurationValidation(
      "Check the sensor, version and rationale.",
    );
  return kind === "rotate"
    ? Object.freeze({
        kind,
        operation: "rotate_token_api_v1_sensors__sensor_id__rotate_token_post",
        args,
        source: reference,
      })
    : Object.freeze({
        kind,
        operation: "revoke_token_api_v1_sensors__sensor_id__revoke_token_post",
        args,
        source: reference,
      });
}

export function sameSensorBinding(row: Sensor, source: Readonly<Reference>) {
  return (
    row.id === source.id &&
    row.tenant_id === source.tenant_id &&
    row.slug === source.slug &&
    row.capture_segment_id === source.capture_segment_id &&
    row.capture_scope === source.capture_scope &&
    row.capture_mode === source.capture_mode &&
    row.sensor_interface === source.sensor_interface &&
    row.created_at === source.created_at &&
    row.heartbeat_sequence >= source.heartbeat_sequence
  );
}
function matches(row: Sensor, intent: SensorIntent) {
  if (intent.kind === "create")
    return (
      row.tenant_id === intent.scope.tenant &&
      row.capture_segment_id === intent.scope.segment &&
      row.capture_scope === intent.scope.captureScope &&
      row.slug === intent.args.body.slug &&
      row.name === intent.args.body.name &&
      row.capture_mode === intent.args.body.capture_mode &&
      row.sensor_interface === intent.args.body.sensor_interface &&
      row.version === 1 &&
      row.credential_status === "active"
    );
  const expectedVersion =
    intent.source.version +
    ((intent.kind === "rename" &&
      intent.args.body.name === intent.source.name) ||
    (intent.kind === "revoke" && intent.source.credential_status === "revoked")
      ? 0
      : 1);
  return (
    sameSensorBinding(row, intent.source) &&
    row.version === expectedVersion &&
    row.name ===
      (intent.kind === "rename" ? intent.args.body.name : intent.source.name) &&
    (intent.kind === "rename" ||
      row.credential_status ===
        (intent.kind === "rotate" ? "active" : "revoked"))
  );
}

export async function sendSensorIntent(
  session: SessionController,
  intent: SensorIntent,
): Promise<SensorReceipt> {
  const before = session.getSnapshot(),
    user = before.user;
  if (before.status !== "ready" || !user)
    throw new ApiFailure("session_required", "not_sent");
  if (user.role !== "admin") throw new ApiFailure("forbidden", "not_sent");
  if (
    user.tenant_id !==
    (intent.kind === "create" ? intent.scope.tenant : intent.source.tenant_id)
  )
    throw new ApiFailure("session_changed", "not_sent");
  const currentAuthority = () => {
    const current = session.getSnapshot();
    if (
      current.status !== "ready" ||
      current.epoch !== before.epoch ||
      current.user?.id !== user.id ||
      current.user.tenant_id !== user.tenant_id ||
      current.user.role !== "admin"
    )
      throw new ApiFailure("session_changed", "unknown");
  };
  // These APIs have no operation receipt. A sent request is never replayed here.
  const result =
    intent.kind === "create"
      ? await session.request(intent.operation, intent.args)
      : intent.kind === "rotate"
        ? await session.request(intent.operation, intent.args)
        : intent.kind === "rename"
          ? await session.request(intent.operation, intent.args)
          : await session.request(intent.operation, intent.args);
  try {
    currentAuthority();
    const issued = "token" in result;
    const row = issued ? result.sensor : result;
    if (
      issued !== (intent.kind === "create" || intent.kind === "rotate") ||
      !matches(row, intent)
    )
      throw new Error("acknowledgement_mismatch");
    if (issued && !/^mgs1\.[A-Za-z0-9_-]{150}$/.test(result.token))
      throw new Error("credential_shape");
    const actual = await session.request(
      "sensor_detail_api_v1_sensors__sensor_id__get",
      { path: { sensor_id: row.id } },
    );
    currentAuthority();
    // Exact current version is required before presenting a one-time credential.
    // New heartbeat receipts may legitimately advance contact without an edit.
    if (
      !matches(actual, intent) ||
      !sameSensorBinding(actual, row) ||
      actual.name !== row.name ||
      actual.version !== row.version
    )
      throw new Error("registry_changed");
    return issued
      ? { sensor: actual, token: result.token }
      : { sensor: actual };
  } catch (problem) {
    throw new ApiFailure(
      problem instanceof ApiFailure ? problem.code : "invalid_response",
      "unknown",
    );
  }
}
