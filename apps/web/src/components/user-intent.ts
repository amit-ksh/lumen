import { ApiFailure, type Inputs, type Outputs } from "../lib/api/client.ts";
import type { SessionController } from "../lib/session.ts";
import * as validators from "../lib/api/generated/validators.cjs";
import { ConfigurationValidation, readable } from "./configuration-values.ts";

export type UserRecord = Outputs["user_detail_api_v1_users__user_id__get"];
export type UserAction = "access" | "revoke";
export type UserIntent =
  | {
      kind: "create";
      operation: "create_user_api_v1_users_post";
      args: Inputs["create_user_api_v1_users_post"];
      tenant: string;
    }
  | {
      kind: "access";
      operation: "update_user_api_v1_users__user_id__patch";
      args: Inputs["update_user_api_v1_users__user_id__patch"];
      source: Readonly<UserRecord>;
    }
  | {
      kind: "revoke";
      operation: "revoke_sessions_api_v1_users__user_id__revoke_sessions_post";
      args: Inputs["revoke_sessions_api_v1_users__user_id__revoke_sessions_post"];
      source: Readonly<UserRecord>;
    };
export type UserReceipt = { user: UserRecord; kind: UserIntent["kind"] };

export function buildUserCreate(
  tenant: string,
  username: string,
  displayName: string,
  role: UserRecord["role"] | "",
  password: string,
  confirmation: string,
): Extract<UserIntent, { kind: "create" }> {
  if (
    !password.isWellFormed() ||
    [...password].length < 12 ||
    [...password].length > 512 ||
    password !== confirmation
  )
    throw new ConfigurationValidation(
      "Use matching passwords of 12–512 characters.",
    );
  const args = {
    body: {
      username: username.trim(),
      display_name: readable(displayName, 1, 100, "Display name"),
      role,
      password,
    },
  };
  if (!validators.request_create_user_api_v1_users_post(args))
    throw new ConfigurationValidation(
      "Check the lowercase username and choose an explicit role.",
    );
  Object.freeze(args.body);
  Object.freeze(args);
  return Object.freeze({
    kind: "create",
    operation: "create_user_api_v1_users_post",
    args: args as Inputs["create_user_api_v1_users_post"],
    tenant,
  });
}
export function buildUserChange(
  source: UserRecord,
  kind: UserAction,
  role: UserRecord["role"],
  active: boolean,
): UserIntent {
  if (
    !Number.isInteger(source.version) ||
    source.version < 1 ||
    source.version > 2 ** 31 - 1 ||
    (kind === "access" && source.version === 2 ** 31 - 1)
  )
    throw new ConfigurationValidation(
      "Confirm the current account version before drafting.",
    );
  const reference = Object.freeze({ ...source }),
    path = Object.freeze({ user_id: source.id });
  if (kind === "revoke")
    return Object.freeze({
      kind,
      operation: "revoke_sessions_api_v1_users__user_id__revoke_sessions_post",
      args: Object.freeze({ path }),
      source: reference,
    });
  const args = Object.freeze({
    path,
    body: Object.freeze({ version: source.version, role, active }),
  });
  if (!validators.request_update_user_api_v1_users__user_id__patch(args))
    throw new ConfigurationValidation(
      "Check the selected role, active state and account version.",
    );
  return Object.freeze({
    kind,
    operation: "update_user_api_v1_users__user_id__patch",
    args,
    source: reference,
  });
}
export function sameUserIdentity(
  actual: UserRecord,
  source: Readonly<UserRecord>,
) {
  return (
    actual.id === source.id &&
    actual.tenant_id === source.tenant_id &&
    actual.username === source.username &&
    actual.display_name === source.display_name
  );
}
function matches(
  row: UserRecord,
  intent: Exclude<UserIntent, { kind: "revoke" }>,
) {
  if (intent.kind === "create")
    return (
      row.tenant_id === intent.tenant &&
      row.username === intent.args.body.username &&
      row.display_name === intent.args.body.display_name &&
      row.role === intent.args.body.role &&
      row.active &&
      row.version === 1
    );
  const body = intent.args.body;
  const version =
    intent.source.version +
    (body.role === intent.source.role && body.active === intent.source.active
      ? 0
      : 1);
  return (
    sameUserIdentity(row, intent.source) &&
    row.version === version &&
    row.role === body.role &&
    row.active === body.active
  );
}
export async function sendUserIntent(
  session: SessionController,
  intent: UserIntent,
): Promise<UserReceipt> {
  const before = session.getSnapshot(),
    actor = before.user;
  if (before.status !== "ready" || !actor)
    throw new ApiFailure("session_required", "not_sent");
  if (actor.role !== "admin") throw new ApiFailure("forbidden", "not_sent");
  if (
    actor.tenant_id !==
    (intent.kind === "create" ? intent.tenant : intent.source.tenant_id)
  )
    throw new ApiFailure("session_changed", "not_sent");
  const authority = () => {
    const now = session.getSnapshot();
    if (
      now.status !== "ready" ||
      now.epoch !== before.epoch ||
      now.user?.id !== actor.id ||
      now.user.tenant_id !== actor.tenant_id ||
      now.user.role !== "admin"
    )
      throw new ApiFailure("session_changed", "unknown");
  };
  const response =
    intent.kind === "create"
      ? await session.request(intent.operation, intent.args)
      : intent.kind === "access"
        ? await session.request(intent.operation, intent.args)
        : await session.request(intent.operation, intent.args);
  try {
    authority();
    if (intent.kind === "revoke") {
      if (!("status" in response) || response.status !== "ok")
        throw new Error("invalid_acknowledgement");
      if (intent.source.id === actor.id) {
        await session.refresh();
        // Old authority is intentionally revoked. Never read back using it.
        if (session.getSnapshot().status === "ready") {
          session.verificationFailed();
          throw new Error("revocation_unconfirmed");
        }
        return { user: intent.source, kind: intent.kind };
      }
      const actual = await session.request(
        "user_detail_api_v1_users__user_id__get",
        { path: intent.args.path },
      );
      authority();
      if (!sameUserIdentity(actual, intent.source))
        throw new Error("scope_mismatch");
      return { user: actual, kind: intent.kind };
    }
    if (!("id" in response) || !matches(response, intent))
      throw new Error("user_mismatch");
    if (
      intent.kind === "access" &&
      response.id === actor.id &&
      response.version !== intent.source.version
    ) {
      await session.refresh();
      if (session.getSnapshot().status === "ready") {
        session.verificationFailed();
        throw new Error("revocation_unconfirmed");
      }
      return { user: response, kind: intent.kind };
    }
    const actual = await session.request(
      "user_detail_api_v1_users__user_id__get",
      { path: { user_id: response.id } },
    );
    authority();
    if (!matches(actual, intent) || !sameUserIdentity(actual, response))
      throw new Error("scope_mismatch");
    return { user: actual, kind: intent.kind };
  } catch (error) {
    throw new ApiFailure(
      error instanceof ApiFailure ? error.code : "invalid_response",
      "unknown",
    );
  }
}
