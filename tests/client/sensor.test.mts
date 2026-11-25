import assert from "node:assert/strict";
import { test } from "node:test";
import { ApiFailure } from "../../apps/web/src/lib/api/client.ts";
import type {
  SessionController,
  SessionState,
} from "../../apps/web/src/lib/session.ts";
import { ConfigurationValidation } from "../../apps/web/src/components/configuration-values.ts";
import {
  buildSensorCreate,
  buildSensorChange,
  sendSensorIntent,
  type Sensor,
  type SensorDraft,
} from "../../apps/web/src/components/sensor-intent.ts";
import type { Segment } from "../../apps/web/src/components/identity-draft.ts";

const tenant = "11111111-1111-4111-8111-111111111111",
  id = "22222222-2222-4222-8222-222222222222";
const segment: Segment = {
  id: "33333333-3333-4333-8333-333333333333",
  tenant_id: tenant,
  slug: "fictional-lab",
  name: "Fictional lab",
  capture_scope: "Synthetic metadata scope; coverage unverified.",
  created_at: "2026-11-07T00:00:00Z",
  description: "",
  version: 1,
  updated_at: "2026-11-07T00:00:00Z",
  archived_at: null,
  archive_reason: null,
};
const sensor: Sensor = {
  id,
  tenant_id: tenant,
  slug: "fictional-sensor",
  name: "Fictional sensor",
  capture_segment_id: segment.id,
  capture_scope: segment.capture_scope,
  capture_mode: "fixture",
  sensor_interface: null,
  version: 5,
  created_at: segment.created_at,
  last_seen_at: null,
  heartbeat_sequence: 0,
  credential_status: "active",
  health: {
    state: "unknown",
    reason: "awaiting_first_heartbeat",
    heartbeat_age_seconds: null,
  },
  reported_diagnostics: null,
  coverage_note: "Heartbeat contact only; coverage unverified.",
};
const draft = (): SensorDraft => ({
  slug: sensor.slug,
  name: sensor.name,
  mode: "fixture",
  sensorInterface: "",
});
// Deliberately invalid cryptographic proof; only opaque transport shape is tested here.
const token = "mgs1." + "A".repeat(150);
const detail = "sensor_detail_api_v1_sensors__sensor_id__get";
function harness(
  handler: (operation: string, args: unknown) => Promise<unknown>,
) {
  let state: SessionState = {
    status: "ready",
    epoch: 8,
    user: {
      id: "44444444-4444-4444-8444-444444444444",
      tenant_id: tenant,
      username: "fictional",
      display_name: "Fictional admin",
      role: "admin",
      active: true,
      version: 1,
    },
  };
  const calls: string[] = [];
  const session = {
    getSnapshot: () => state,
    async request(operation: string, args: unknown) {
      calls.push(operation);
      return handler(operation, args);
    },
  } as unknown as SessionController;
  return {
    session,
    calls,
    change: (next: SessionState) => {
      state = next;
    },
  };
}
const unknown = (error: unknown) =>
  error instanceof ApiFailure && error.outcome === "unknown";

for (const mode of ["fixture", "pcap_replay", "live"] as const)
  test(`sensor ${mode} remains a reviewed declared mode without body authority`, () => {
    const intent = buildSensorCreate(tenant, segment, { ...draft(), mode });
    assert.equal(intent.kind, "create");
    assert.ok(Object.isFrozen(intent.args.body));
    assert.ok("scope" in intent && Object.isFrozen(intent.scope));
    assert.equal(Object.hasOwn(intent.args.body, "tenant_id"), false);
    assert.ok(
      "capture_mode" in intent.args.body &&
        intent.args.body.capture_mode === mode,
    );
  });
test("sensor creation validates immutable scope, safe names and bounded interfaces", () => {
  for (const patch of [
    { slug: "Uppercase" },
    { slug: "a" },
    { name: "\u0000bad" },
    { name: "a".repeat(101) },
    { sensorInterface: "x\ny" },
    { mode: "unsupported" },
  ] as Partial<SensorDraft>[])
    assert.throws(
      () => buildSensorCreate(tenant, segment, { ...draft(), ...patch }),
      ConfigurationValidation,
    );
  assert.throws(
    () => buildSensorCreate(crypto.randomUUID(), segment, draft()),
    ConfigurationValidation,
  );
  const intent = buildSensorCreate(tenant, segment, {
    ...draft(),
    name: " Fictional <img src=x> ",
    sensorInterface: " lab0 ",
  });
  assert.ok(
    "sensor_interface" in intent.args.body &&
      intent.args.body.sensor_interface === "lab0",
  );
});
test("sensor change freezes reference fields without aliasing the source", () => {
  const original = { ...sensor };
  const intent = buildSensorChange(
    original,
    "rotate",
    "Human approval of fictional rotation.",
  );
  assert.ok("source" in intent && Object.isFrozen(intent.source));
  assert.ok(Object.isFrozen(intent.args));
  original.name = "Other name";
  assert.ok("source" in intent && intent.source.name === sensor.name);
  for (const version of [0, 1.5, 2 ** 31 - 1])
    assert.throws(
      () =>
        buildSensorChange({ ...sensor, version }, "rotate", "Human approval."),
      ConfigurationValidation,
    );
  assert.throws(
    () => buildSensorChange(sensor, "revoke", "short"),
    ConfigurationValidation,
  );
});
test("registration delivery requires owned current metadata before returning a token", async () => {
  const row = { ...sensor, version: 1 };
  const env = harness(async (operation) =>
    operation === detail ? row : { sensor: row, token },
  );
  const result = await sendSensorIntent(
    env.session,
    buildSensorCreate(tenant, segment, draft()),
  );
  assert.ok(result.token === token);
  assert.deepEqual(env.calls, ["create_sensor_api_v1_sensors_post", detail]);
});
for (const status of [
  "active",
  "revoked",
  "key_unavailable",
  "rotation_required",
] as const)
  test(`explicit rotation recovers ${status} status at the next exact version`, async () => {
    const source = { ...sensor, credential_status: status },
      row = { ...sensor, version: 6 };
    const env = harness(async (operation) =>
      operation === detail ? row : { sensor: row, token },
    );
    const result = await sendSensorIntent(
      env.session,
      buildSensorChange(
        source,
        "rotate",
        "Human explicit fictional credential rotation.",
      ),
    );
    assert.ok(result.token === token);
    assert.equal(result.sensor.version, 6);
    assert.equal(env.calls.length, 2);
  });
test("unchanged rename and already-revoked no-op preserve existing server semantics", async () => {
  for (const kind of ["rename", "revoke"] as const) {
    const row =
      kind === "rename"
        ? sensor
        : { ...sensor, credential_status: "revoked" as const };
    const env = harness(async () => row);
    const result = await sendSensorIntent(
      env.session,
      buildSensorChange(
        row,
        kind,
        kind === "rename" ? row.name : "Human repeat fictional revocation.",
      ),
    );
    assert.equal(result.sensor.version, 5);
    assert.equal(result.token, undefined);
  }
});
test("changed rename and revocation require exact version/name/status without a token", async () => {
  for (const kind of ["rename", "revoke"] as const) {
    const row = {
      ...sensor,
      version: 6,
      name: kind === "rename" ? "Reviewed new name" : sensor.name,
      credential_status:
        kind === "revoke" ? ("revoked" as const) : ("active" as const),
    };
    const env = harness(async () => row);
    const result = await sendSensorIntent(
      env.session,
      buildSensorChange(
        sensor,
        kind,
        kind === "rename" ? row.name : "Human fictional revocation approval.",
      ),
    );
    assert.equal(result.sensor.version, 6);
    assert.equal(result.token, undefined);
  }
});
for (const field of [
  "id",
  "tenant_id",
  "capture_segment_id",
  "capture_scope",
  "slug",
  "capture_mode",
  "sensor_interface",
  "name",
  "version",
  "created_at",
  "credential_status",
] as const)
  test(`mismatched issued ${field} discards delivery without a followup read`, async () => {
    const row = { ...sensor, version: 6 };
    const invalid = {
      ...row,
      [field]:
        field === "version"
          ? 7
          : field === "credential_status"
            ? "revoked"
            : "mismatch",
    };
    const env = harness(async () => ({ sensor: invalid, token }));
    await assert.rejects(
      sendSensorIntent(
        env.session,
        buildSensorChange(
          sensor,
          "rotate",
          "Reviewed fictional rotation approval.",
        ),
      ),
      unknown,
    );
    assert.equal(env.calls.length, 1);
  });
test("a newer competing registry version discards the one-time credential", async () => {
  const row = { ...sensor, version: 6 };
  const env = harness(async (operation) =>
    operation === detail ? { ...row, version: 7 } : { sensor: row, token },
  );
  await assert.rejects(
    sendSensorIntent(
      env.session,
      buildSensorChange(
        sensor,
        "rotate",
        "Reviewed fictional rotation approval.",
      ),
    ),
    unknown,
  );
  assert.equal(env.calls.length, 2);
});
test("fresh registry binding/name/status mismatches and failed reads are uncertain writes", async () => {
  const row = { ...sensor, version: 6 };
  for (const patch of [
    { name: "other" },
    { capture_segment_id: crypto.randomUUID() },
    { credential_status: "revoked" },
    { created_at: "2027-01-01T00:00:00Z" },
    { heartbeat_sequence: -1 },
  ]) {
    const env = harness(async (operation) =>
      operation === detail ? { ...row, ...patch } : { sensor: row, token },
    );
    await assert.rejects(
      sendSensorIntent(
        env.session,
        buildSensorChange(
          sensor,
          "rotate",
          "Reviewed fictional rotation approval.",
        ),
      ),
      unknown,
    );
  }
  const env = harness(async (operation) => {
    if (operation === detail)
      throw new ApiFailure("unavailable", "rejected", 503);
    return { sensor: row, token };
  });
  await assert.rejects(
    sendSensorIntent(
      env.session,
      buildSensorChange(
        sensor,
        "rotate",
        "Reviewed fictional rotation approval.",
      ),
    ),
    unknown,
  );
});
test("a new actual heartbeat can advance between metadata reads without a registry edit", async () => {
  const row = { ...sensor, version: 6 },
    newer = {
      ...row,
      heartbeat_sequence: 1,
      last_seen_at: "2026-11-07T00:00:03Z",
    };
  const env = harness(async (operation) =>
    operation === detail ? newer : { sensor: row, token },
  );
  const result = await sendSensorIntent(
    env.session,
    buildSensorChange(
      sensor,
      "rotate",
      "Reviewed fictional rotation approval.",
    ),
  );
  assert.equal(result.sensor.heartbeat_sequence, 1);
  assert.equal(env.calls.length, 2);
});
test("malformed opaque credential responses cannot be delivered or retried", async () => {
  for (const value of ["", "mgs1.bad", token + "\n"]) {
    const env = harness(async () => ({
      sensor: { ...sensor, version: 6 },
      token: value,
    }));
    await assert.rejects(
      sendSensorIntent(
        env.session,
        buildSensorChange(
          sensor,
          "rotate",
          "Reviewed fictional rotation approval.",
        ),
      ),
      unknown,
    );
    assert.equal(env.calls.length, 1);
  }
});
test("lost write responses and version conflicts never trigger an automatic retry", async () => {
  for (const problem of [
    new ApiFailure("network", "unknown"),
    new ApiFailure("conflict", "rejected", 409),
  ]) {
    const env = harness(async () => {
      throw problem;
    });
    await assert.rejects(
      sendSensorIntent(
        env.session,
        buildSensorChange(
          sensor,
          "rotate",
          "Reviewed fictional rotation approval.",
        ),
      ),
      (error) => error === problem,
    );
    assert.equal(env.calls.length, 1);
  }
});
test("current authority and tenant checks stop transport before a secret request", async () => {
  for (const change of ["anonymous", "role", "tenant"] as const) {
    const env = harness(async () => {
      throw new Error("must_not_send");
    });
    const state = env.session.getSnapshot();
    env.change(
      change === "anonymous"
        ? { status: "anonymous", epoch: 9 }
        : {
            ...state,
            user: {
              ...state.user!,
              ...(change === "role"
                ? { role: "viewer" as const }
                : { tenant_id: crypto.randomUUID() }),
            },
          },
    );
    await assert.rejects(
      sendSensorIntent(
        env.session,
        buildSensorChange(
          sensor,
          "rotate",
          "Reviewed fictional rotation approval.",
        ),
      ),
      (error) => error instanceof ApiFailure && error.outcome === "not_sent",
    );
    assert.equal(env.calls.length, 0);
  }
});
for (const transition of ["after_write", "after_read"] as const)
  test(`${transition} session transition prevents raw credential delivery`, async () => {
    const row = { ...sensor, version: 6 };
    const env = harness(async (operation) => {
      if (transition === "after_write" || operation === detail)
        env.change({ status: "anonymous", epoch: 9 });
      return operation === detail ? row : { sensor: row, token };
    });
    await assert.rejects(
      sendSensorIntent(
        env.session,
        buildSensorChange(
          sensor,
          "rotate",
          "Reviewed fictional rotation approval.",
        ),
      ),
      unknown,
    );
    assert.equal(env.calls.length, transition === "after_write" ? 1 : 2);
  });
