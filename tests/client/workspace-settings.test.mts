import assert from "node:assert/strict";
import test from "node:test";
import { ApiFailure } from "../../apps/web/src/lib/api/client.ts";
import type {
  SessionController,
  SessionState,
} from "../../apps/web/src/lib/session.ts";
import { ConfigurationValidation } from "../../apps/web/src/components/configuration-values.ts";
import {
  buildSettingsChange,
  checkedWorkspaceContext,
  checkedWorkspaceSettings,
  sendSettingsIntent,
  type WorkspaceContext,
  type WorkspaceSettings,
} from "../../apps/web/src/components/workspace-settings-intent.ts";
import { id } from "./fixtures.mts";

const actor = "385ee757-3205-499e-aac3-01ddaf4d5f0b";
const settingsRead = "workspace_settings_api_v1_settings_get";
const contextRead = "workspace_context_api_v1_workspace_context_get";
const write = "update_workspace_settings_api_v1_settings_patch";
function inherited(): WorkspaceSettings {
  return {
    tenant_id: id,
    display_label: "Fictional registration",
    version: 0,
    origin: "tenant_registration",
    updated_at: null,
    updated_by: null,
    boundaries: {
      data_mode: "synthetic_metadata_only",
      external_ai: "disabled_pending_review",
      source_registration: "reviewed_fixtures_only",
      dns_sni: "unavailable_pending_boundary_review",
      theme: "light",
      retention: "not_configured",
    },
  };
}
function configured(): WorkspaceSettings {
  return {
    ...inherited(),
    origin: "administrator_override",
    version: 1,
    display_label: "Fictional reviewed workspace",
    updated_by: actor,
    updated_at: "2026-11-10T00:00:00.123456Z",
  };
}
function minimal(value: WorkspaceSettings): WorkspaceContext {
  return {
    tenant_id: value.tenant_id,
    display_label: value.display_label,
    boundaries: value.boundaries,
  };
}
function harness(handler: (operation: string) => Promise<unknown>) {
  let state = {
    status: "ready",
    epoch: 5,
    user: { id: actor, tenant_id: id, role: "admin" },
  } as SessionState;
  const calls: string[] = [];
  return {
    session: {
      getSnapshot: () => state,
      async request(operation: string) {
        calls.push(operation);
        return handler(operation);
      },
    } as unknown as SessionController,
    calls,
    change(changes: Partial<SessionState>) {
      state = { ...state, ...changes };
    },
  };
}
const unknown = (error: unknown) =>
  error instanceof ApiFailure && error.outcome === "unknown";

test("settings intent freezes actual inherited provenance and closed normalized label", () => {
  const source = inherited();
  const intent = buildSettingsChange(
    source,
    " Fictional <script>文書</script> ",
  );
  source.display_label = "mutated";
  assert.equal(intent.source.display_label, "Fictional registration");
  for (const value of [
    intent,
    intent.source,
    intent.source.boundaries,
    intent.args,
    intent.args.body,
  ])
    assert.ok(Object.isFrozen(value));
  assert.deepEqual(intent.args.body, {
    version: 0,
    display_label: "Fictional <script>文書</script>",
  });
});
test("workspace label rejects invalid Unicode, blanks, control characters and codepoint overflow", () => {
  for (const raw of [" ", "x\ny", "x\u0085y", "\ud800", "😀".repeat(101)])
    assert.throws(
      () => buildSettingsChange(inherited(), raw),
      ConfigurationValidation,
    );
  assert.equal(
    [
      ...buildSettingsChange(inherited(), "😀".repeat(100)).args.body
        .display_label,
    ].length,
    100,
  );
});
test("inherited whitespace is actual provenance while overrides require normalized labels", () => {
  const row = { ...inherited(), display_label: " Fictional registration " };
  assert.equal(checkedWorkspaceSettings(row, id), row);
  assert.throws(
    () =>
      checkedWorkspaceSettings(
        { ...configured(), display_label: " padded " },
        id,
      ),
    ApiFailure,
  );
});
test("maximum settings version permits unchanged review and rejects a real change", () => {
  const row = { ...configured(), version: 2 ** 31 - 1 } as WorkspaceSettings;
  assert.equal(
    buildSettingsChange(row, row.display_label).args.body.version,
    2 ** 31 - 1,
  );
  assert.throws(
    () => buildSettingsChange(row, "Fictional changed"),
    ConfigurationValidation,
  );
});
test("minimal context cannot carry approval metadata, wrong scope or malformed labels", () => {
  const row = minimal(inherited());
  assert.equal(checkedWorkspaceContext(row, id), row);
  for (const changes of [
    { tenant_id: actor },
    { display_label: "x\u0085y" },
    { display_label: " " },
    { version: 0 },
  ])
    assert.throws(
      () =>
        checkedWorkspaceContext({ ...row, ...changes } as WorkspaceContext, id),
      ApiFailure,
    );
});
test("settings reads reject invented approval, wrong tenant and enabled boundary facts", () => {
  for (const changes of [
    { tenant_id: actor },
    { updated_by: actor },
    { version: 1 },
    { boundaries: { ...inherited().boundaries, external_ai: "enabled" } },
  ])
    assert.throws(
      () =>
        checkedWorkspaceSettings(
          { ...inherited(), ...changes } as WorkspaceSettings,
          id,
        ),
      ApiFailure,
    );
});
test("changed settings require exact current actor and independent full/minimal readbacks", async () => {
  const row = configured();
  const env = harness(async (operation) =>
    operation === contextRead ? minimal(row) : row,
  );
  const receipt = await sendSettingsIntent(
    env.session,
    buildSettingsChange(inherited(), row.display_label),
  );
  assert.deepEqual(receipt, { settings: row, context: minimal(row) });
  assert.deepEqual(env.calls, [write, settingsRead, contextRead]);
});
for (const source of [inherited(), configured()])
  test(`unchanged ${source.origin} preserves actual version and update provenance`, async () => {
    const env = harness(async (operation) =>
      operation === contextRead ? minimal(source) : source,
    );
    const result = await sendSettingsIntent(
      env.session,
      buildSettingsChange(source, source.display_label),
    );
    assert.deepEqual(result.settings, source);
  });
for (const changes of [
  { version: 2 },
  { updated_by: id },
  { tenant_id: actor },
  { display_label: "Wrong label" },
])
  test(`wrong acknowledgement ${Object.keys(changes)[0]} cannot claim settings approval`, async () => {
    const row = configured();
    const env = harness(async () => ({ ...row, ...changes }));
    await assert.rejects(
      sendSettingsIntent(
        env.session,
        buildSettingsChange(inherited(), row.display_label),
      ),
      unknown,
    );
    assert.deepEqual(env.calls, [write]);
  });
test("no-op acknowledgement cannot invent an approval or advance a version", async () => {
  const source = inherited(),
    row = { ...configured(), display_label: source.display_label };
  const env = harness(async () => row);
  await assert.rejects(
    sendSettingsIntent(
      env.session,
      buildSettingsChange(source, source.display_label),
    ),
    unknown,
  );
  assert.deepEqual(env.calls, [write]);
});
for (const phase of [settingsRead, contextRead])
  test(`wrong ${phase} readback requires fresh review without another mutation`, async () => {
    const row = configured();
    const env = harness(async (operation) => {
      if (operation === phase)
        return {
          ...(phase === settingsRead ? row : minimal(row)),
          display_label: "Concurrent label",
        };
      return operation === contextRead ? minimal(row) : row;
    });
    await assert.rejects(
      sendSettingsIntent(
        env.session,
        buildSettingsChange(inherited(), row.display_label),
      ),
      unknown,
    );
    assert.equal(
      env.calls.filter((operation) => operation === write).length,
      1,
    );
  });
test("lost write response is never retried or replaced with a read-based success", async () => {
  const env = harness(async () => {
    throw new ApiFailure("network", "unknown");
  });
  await assert.rejects(
    sendSettingsIntent(
      env.session,
      buildSettingsChange(inherited(), "Fictional changed"),
    ),
    unknown,
  );
  assert.deepEqual(env.calls, [write]);
});
for (const phase of [write, settingsRead, contextRead])
  test(`session change during ${phase} cannot publish old authority`, async () => {
    const row = configured();
    const env = harness(async (operation) => {
      if (operation === phase) env.change({ epoch: 6 });
      return operation === contextRead ? minimal(row) : row;
    });
    await assert.rejects(
      sendSettingsIntent(
        env.session,
        buildSettingsChange(inherited(), row.display_label),
      ),
      unknown,
    );
  });
test("missing, wrong role and foreign tenant authority cannot send a settings mutation", async () => {
  for (const state of [
    { status: "anonymous", epoch: 6 },
    {
      status: "ready",
      epoch: 6,
      user: { id: actor, tenant_id: id, role: "viewer" },
    },
    {
      status: "ready",
      epoch: 6,
      user: { id: actor, tenant_id: actor, role: "admin" },
    },
  ] as SessionState[]) {
    const env = harness(async () => configured());
    env.change(state);
    await assert.rejects(
      sendSettingsIntent(
        env.session,
        buildSettingsChange(inherited(), "Fictional changed"),
      ),
      ApiFailure,
    );
    assert.deepEqual(env.calls, []);
  }
});
