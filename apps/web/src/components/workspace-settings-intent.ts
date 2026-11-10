import { ApiFailure, type Inputs, type Outputs } from "../lib/api/client.ts";
import * as validators from "../lib/api/generated/validators.cjs";
import type { SessionController } from "../lib/session.ts";
import { ConfigurationValidation, readable } from "./configuration-values.ts";

export type WorkspaceContext =
  Outputs["workspace_context_api_v1_workspace_context_get"];
export type WorkspaceSettings =
  Outputs["workspace_settings_api_v1_settings_get"];
export type SettingsIntent = Readonly<{
  source: Readonly<WorkspaceSettings>;
  args: Inputs["update_workspace_settings_api_v1_settings_patch"];
}>;
export type SettingsReceipt = {
  settings: WorkspaceSettings;
  context: WorkspaceContext;
};
function reject(): never {
  throw new ApiFailure("invalid_response", "unknown");
}
function validLabel(label: string) {
  return (
    label.isWellFormed() &&
    label.trim().length > 0 &&
    [...label].length <= 100 &&
    !/\p{Cc}/u.test(label)
  );
}
export function checkedWorkspaceContext(
  value: WorkspaceContext,
  tenant: string,
): WorkspaceContext {
  if (
    !validators.response_workspace_context_api_v1_workspace_context_get(
      value,
    ) ||
    value.tenant_id !== tenant ||
    !validLabel(value.display_label)
  )
    reject();
  return value;
}
export function checkedWorkspaceSettings(
  value: WorkspaceSettings,
  tenant: string,
): WorkspaceSettings {
  if (
    !validators.response_workspace_settings_api_v1_settings_get(value) ||
    value.tenant_id !== tenant ||
    !validLabel(value.display_label) ||
    (value.origin === "administrator_override" &&
      value.display_label !== value.display_label.trim())
  )
    reject();
  return value;
}
export function buildSettingsChange(
  source: WorkspaceSettings,
  rawLabel: string,
): SettingsIntent {
  checkedWorkspaceSettings(source, source.tenant_id);
  const label = readable(rawLabel, 1, 100, "Workspace label");
  if (!validLabel(label))
    throw new ConfigurationValidation(
      "Use a workspace label without control characters.",
    );
  if (source.version === 2 ** 31 - 1 && label !== source.display_label)
    throw new ConfigurationValidation(
      "This settings version needs maintenance before another change.",
    );
  const reference = Object.freeze({
    ...source,
    boundaries: Object.freeze({ ...source.boundaries }),
  });
  const args = Object.freeze({
    body: Object.freeze({ version: source.version, display_label: label }),
  });
  if (!validators.request_update_workspace_settings_api_v1_settings_patch(args))
    throw new ConfigurationValidation(
      "Check the workspace label and current version.",
    );
  return Object.freeze({ source: reference, args });
}
function sameContext(left: WorkspaceContext, right: WorkspaceContext) {
  return (
    left.tenant_id === right.tenant_id &&
    left.display_label === right.display_label &&
    Object.keys(left.boundaries).every(
      (key) =>
        left.boundaries[key as keyof WorkspaceContext["boundaries"]] ===
        right.boundaries[key as keyof WorkspaceContext["boundaries"]],
    )
  );
}
function sameSettings(
  left: WorkspaceSettings,
  right: Readonly<WorkspaceSettings>,
) {
  return (
    sameContext(left, right) &&
    left.version === right.version &&
    left.origin === right.origin &&
    left.updated_by === right.updated_by &&
    left.updated_at === right.updated_at
  );
}
export async function sendSettingsIntent(
  session: SessionController,
  intent: SettingsIntent,
): Promise<SettingsReceipt> {
  const before = session.getSnapshot(),
    actor = before.user;
  if (before.status !== "ready" || !actor)
    throw new ApiFailure("session_required", "not_sent");
  if (actor.role !== "admin") throw new ApiFailure("forbidden", "not_sent");
  if (actor.tenant_id !== intent.source.tenant_id)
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
  const response = await session.request(
    "update_workspace_settings_api_v1_settings_patch",
    intent.args,
  );
  try {
    authority();
    const saved = checkedWorkspaceSettings(response, actor.tenant_id);
    const changed =
      intent.args.body.display_label !== intent.source.display_label;
    if (changed) {
      if (
        saved.display_label !== intent.args.body.display_label ||
        saved.version !== intent.source.version + 1 ||
        saved.origin !== "administrator_override" ||
        saved.updated_by !== actor.id
      )
        reject();
    } else if (!sameSettings(saved, intent.source)) reject();
    const current = checkedWorkspaceSettings(
      await session.request("workspace_settings_api_v1_settings_get", {}),
      actor.tenant_id,
    );
    authority();
    if (!sameSettings(current, saved)) reject();
    const context = checkedWorkspaceContext(
      await session.request(
        "workspace_context_api_v1_workspace_context_get",
        {},
      ),
      actor.tenant_id,
    );
    authority();
    if (!sameContext(context, saved)) reject();
    return { settings: saved, context };
  } catch (error) {
    throw new ApiFailure(
      error instanceof ApiFailure ? error.code : "invalid_response",
      "unknown",
    );
  }
}
