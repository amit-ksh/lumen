import assert from "node:assert/strict";
import { test } from "node:test";
import { ApiFailure } from "../../apps/web/src/lib/api/client.ts";
import type {
  SessionController,
  SessionState,
} from "../../apps/web/src/lib/session.ts";
import { ConfigurationValidation } from "../../apps/web/src/components/configuration-values.ts";
import {
  buildUserCreate,
  buildUserChange,
  sendUserIntent,
  type UserRecord,
} from "../../apps/web/src/components/user-intent.ts";

const tenant = crypto.randomUUID(),
  actor = crypto.randomUUID();
const user: UserRecord = {
  id: crypto.randomUUID(),
  tenant_id: tenant,
  username: "fictional-user",
  display_name: "Fictional User",
  role: "viewer",
  active: true,
  version: 3,
};
const password = () => crypto.randomUUID();
const detail = "user_detail_api_v1_users__user_id__get";
function harness(
  handler: (operation: string, args: unknown) => Promise<unknown>,
) {
  let state: SessionState = {
    status: "ready",
    epoch: 5,
    user: { ...user, id: actor, role: "admin" },
  };
  const calls: string[] = [];
  const session = {
    getSnapshot: () => state,
    async request(operation: string, args: unknown) {
      calls.push(operation);
      return handler(operation, args);
    },
    async refresh() {
      calls.push("refresh");
      state = { status: "anonymous", epoch: 6 };
    },
    verificationFailed() {
      state = { status: "unavailable", epoch: 6 };
    },
  } as unknown as SessionController;
  return {
    session,
    calls,
    change(next: SessionState) {
      state = next;
    },
  };
}
const unknown = (error: unknown) =>
  error instanceof ApiFailure && error.outcome === "unknown";

test("user creation freezes explicit role and supplied password without body authority", () => {
  const value = password();
  const intent = buildUserCreate(
    tenant,
    user.username,
    user.display_name,
    "viewer",
    value,
    value,
  );
  assert.ok(Object.isFrozen(intent.args));
  assert.ok(Object.isFrozen(intent.args.body));
  assert.equal(Object.hasOwn(intent.args.body, "tenant_id"), false);
  assert.ok(
    "password" in intent.args.body && intent.args.body.password === value,
  );
});
test("user draft rejects blank role, invalid name/username and mismatched or malformed password", () => {
  const value = password();
  for (const fields of [
    ["Uppercase", user.display_name, "viewer", value, value],
    [user.username, "bad\nname", "viewer", value, value],
    [user.username, user.display_name, "", value, value],
    [user.username, user.display_name, "viewer", "short", "short"],
    [user.username, user.display_name, "viewer", value, value + "x"],
    [
      user.username,
      user.display_name,
      "viewer",
      "a".repeat(513),
      "a".repeat(513),
    ],
    [
      user.username,
      user.display_name,
      "viewer",
      "\ud800".repeat(12),
      "\ud800".repeat(12),
    ],
  ] as [string, string, UserRecord["role"] | "", string, string][])
    assert.throws(
      () => buildUserCreate(tenant, ...fields),
      ConfigurationValidation,
    );
});
test("access snapshot is immutable and real changes require the next version", async () => {
  const source = { ...user };
  const intent = buildUserChange(source, "access", "analyst", false);
  source.username = "mutated";
  assert.ok("source" in intent && Object.isFrozen(intent.source));
  assert.ok("source" in intent && intent.source.username === user.username);
  const row = { ...user, version: 4, role: "analyst" as const, active: false };
  const env = harness(async () => row);
  const result = await sendUserIntent(env.session, intent);
  assert.equal(result.user.version, 4);
  assert.equal(env.calls.length, 2);
});
test("unchanged access retains its exact version and reads the owned account", async () => {
  const env = harness(async () => user);
  const result = await sendUserIntent(
    env.session,
    buildUserChange(user, "access", user.role, user.active),
  );
  assert.equal(result.user.version, 3);
  assert.equal(env.calls.at(-1), detail);
});
test("owned creation readback must match the newly active version-one account", async () => {
  const row = { ...user, version: 1 };
  const env = harness(async () => row);
  const value = password();
  const result = await sendUserIntent(
    env.session,
    buildUserCreate(
      tenant,
      user.username,
      user.display_name,
      user.role,
      value,
      value,
    ),
  );
  assert.equal(result.user.id, user.id);
  assert.equal(env.calls.length, 2);
});
for (const field of [
  "id",
  "tenant_id",
  "username",
  "display_name",
  "role",
  "active",
  "version",
] as const)
  test(`mismatched access acknowledgement ${field} cannot claim success`, async () => {
    const row = { ...user, role: "analyst" as const, version: 4 };
    const bad = {
      ...row,
      [field]:
        field === "version"
          ? 5
          : field === "active"
            ? false
            : field === "role"
              ? "admin"
              : "mismatch",
    };
    const env = harness(async () => bad);
    await assert.rejects(
      sendUserIntent(
        env.session,
        buildUserChange(user, "access", "analyst", true),
      ),
      unknown,
    );
    assert.equal(env.calls.length, 1);
  });
test("failed fresh account read is an unknown write and never retried", async () => {
  const env = harness(async (operation) => {
    if (operation === detail)
      throw new ApiFailure("unavailable", "rejected", 503);
    return { ...user, version: 4, active: false };
  });
  await assert.rejects(
    sendUserIntent(
      env.session,
      buildUserChange(user, "access", "viewer", false),
    ),
    unknown,
  );
  assert.equal(env.calls.length, 2);
});
test("newer competing account state cannot silently acknowledge the reviewed snapshot", async () => {
  const env = harness(async (operation) => ({
    ...user,
    version: operation === detail ? 5 : 4,
    role: operation === detail ? "admin" : "analyst",
  }));
  await assert.rejects(
    sendUserIntent(
      env.session,
      buildUserChange(user, "access", "analyst", true),
    ),
    unknown,
  );
});
test("other-user revocation returns only its limited scoped acknowledgement", async () => {
  const env = harness(async (operation) =>
    operation === detail ? user : { status: "ok" },
  );
  const result = await sendUserIntent(
    env.session,
    buildUserChange(user, "revoke", user.role, user.active),
  );
  assert.equal(result.kind, "revoke");
  assert.equal(Object.hasOwn(result, "revoked_count"), false);
  assert.equal(env.calls.length, 2);
});
test("revocation readback cannot redirect to another owned account", async () => {
  const env = harness(async (operation) =>
    operation === detail
      ? { ...user, id: crypto.randomUUID() }
      : { status: "ok" },
  );
  await assert.rejects(
    sendUserIntent(
      env.session,
      buildUserChange(user, "revoke", user.role, user.active),
    ),
    unknown,
  );
});
for (const kind of ["access", "revoke"] as const)
  test(`self ${kind} revalidates old authority without using it for a detail read`, async () => {
    const self = { ...user, id: actor, role: "admin" as const };
    const env = harness(async () =>
      kind === "access"
        ? { ...self, role: "viewer", version: 4 }
        : { status: "ok" },
    );
    await sendUserIntent(
      env.session,
      buildUserChange(self, kind, "viewer", true),
    );
    assert.equal(env.session.getSnapshot().status, "anonymous");
    assert.equal(env.calls.at(-1), "refresh");
    assert.ok(!env.calls.includes(detail));
  });
test("unchanged self-access does not invalidate the current session", async () => {
  const self = { ...user, id: actor, role: "admin" as const };
  const env = harness(async () => self);
  await sendUserIntent(
    env.session,
    buildUserChange(self, "access", "admin", true),
  );
  assert.equal(env.session.getSnapshot().status, "ready");
  assert.ok(!env.calls.includes("refresh"));
});
test("unexpected still-ready self revocation hides authority and is uncertain", async () => {
  const env = harness(async () => ({ status: "ok" }));
  env.session.refresh = async () => {};
  await assert.rejects(
    sendUserIntent(
      env.session,
      buildUserChange({ ...user, id: actor }, "revoke", "viewer", true),
    ),
    unknown,
  );
  assert.equal(env.session.getSnapshot().status, "unavailable");
});
test("lost responses and conflicts are not automatically retried", async () => {
  for (const problem of [
    new ApiFailure("network", "unknown"),
    new ApiFailure("conflict", "rejected", 409),
  ]) {
    const env = harness(async () => {
      throw problem;
    });
    await assert.rejects(
      sendUserIntent(
        env.session,
        buildUserChange(user, "access", "analyst", true),
      ),
      (e) => e === problem,
    );
    assert.equal(env.calls.length, 1);
  }
});
test("session epoch transition stops later reads and acknowledgement", async () => {
  const env = harness(async () => {
    env.change({ status: "anonymous", epoch: 6 });
    return { ...user, role: "analyst", version: 4 };
  });
  await assert.rejects(
    sendUserIntent(
      env.session,
      buildUserChange(user, "access", "analyst", true),
    ),
    unknown,
  );
  assert.equal(env.calls.length, 1);
});
test("role and tenant authority are checked before account mutations", async () => {
  for (const patch of [
    { role: "viewer" as const },
    { tenant_id: crypto.randomUUID() },
  ]) {
    const env = harness(async () => {
      throw new Error("must_not_send");
    });
    const state = env.session.getSnapshot();
    env.change({ ...state, user: { ...state.user!, ...patch } });
    await assert.rejects(
      sendUserIntent(
        env.session,
        buildUserChange(user, "revoke", "viewer", true),
      ),
      (e) => e instanceof ApiFailure && e.outcome === "not_sent",
    );
    assert.equal(env.calls.length, 0);
  }
});
test("session revocation remains available at the maximum account version", () => {
  assert.equal(
    buildUserChange({ ...user, version: 2 ** 31 - 1 }, "revoke", "viewer", true)
      .kind,
    "revoke",
  );
});
