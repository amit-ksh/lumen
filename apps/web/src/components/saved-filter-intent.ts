import { ApiFailure, type Inputs, type Outputs } from "../lib/api/client.ts";
import * as validators from "../lib/api/generated/validators.cjs";
import type { SessionController, SessionState } from "../lib/session.ts";
import {
  canonicalAddress,
  ConfigurationValidation,
} from "./configuration-values.ts";

export type SavedFilter =
  Outputs["saved_filter_api_v1_saved_filters__filter_id__get"];
export type SavedPage = Outputs["saved_filters_api_v1_saved_filters_get"];
export type SavedSelection =
  Inputs["create_saved_filter_api_v1_saved_filters_post"]["body"]["selection"];
export type SavedResource = SavedSelection["resource"];
type Actor = { id: string; tenant_id: string };
export type SavedChange =
  | { action: "create"; name: string; selection: SavedSelection }
  | {
      action: "update";
      name: string;
      selection: SavedSelection;
      source: SavedFilter;
    }
  | { action: "delete"; source: SavedFilter };
function reject(): never {
  throw new ApiFailure("invalid_response", "unknown");
}
export function savedName(raw: string) {
  if (!raw.isWellFormed() || /[\p{Cc}\p{Zl}\p{Zp}]/u.test(raw))
    throw new ConfigurationValidation(
      "Use a single-line filter name without control characters.",
    );
  // Cc/Zl/Zp are rejected above; only Zs spaces remain in Python's strip set.
  const name = raw.normalize("NFC").replace(/^\p{Zs}+|\p{Zs}+$/gu, "");
  if (![...name].length || [...name].length > 64)
    throw new ConfigurationValidation(
      "Use 1 to 64 normalized characters for the filter name.",
    );
  return name;
}
export function savedSelection(
  resource: SavedResource,
  values: Record<string, unknown>,
): SavedSelection {
  const filters = Object.fromEntries(
    Object.entries(values).filter(
      ([key, value]) =>
        key !== "limit" &&
        key !== "after" &&
        value !== null &&
        value !== undefined,
    ),
  );
  const selection = { resource, filters };
  if (
    !validators.request_create_saved_filter_api_v1_saved_filters_post({
      body: { name: "Filter", selection },
    })
  )
    throw new ConfigurationValidation(
      "Apply valid filters before saving this view.",
    );
  return Object.freeze({
    ...selection,
    filters: Object.freeze(filters),
  }) as SavedSelection;
}
// Preserve the sub-millisecond part which JavaScript Date otherwise discards.
function instant(value: string) {
  const ms = Date.parse(value);
  if (!Number.isFinite(ms)) reject();
  const fraction = /\.(\d{1,6})(?:Z|[+-]\d\d:\d\d)$/.exec(value)?.[1] ?? "";
  return BigInt(ms) * BigInt(1000) + BigInt(fraction.padEnd(6, "0").slice(3));
}
function predicate(selection: SavedSelection) {
  return JSON.stringify([
    selection.resource,
    Object.entries(selection.filters)
      .filter(([, value]) => value !== null && value !== undefined)
      .sort(([a], [b]) => a.localeCompare(b))
      .map(([key, value]) => [
        key,
        typeof value !== "string"
          ? value
          : key.endsWith("_id")
            ? value.toLowerCase()
            : key.endsWith("_ip")
              ? canonicalAddress(value)
              : /_(?:from|until)$/.test(key)
                ? instant(value).toString()
                : value,
      ]),
  ]);
}
export function checkedSavedFilter(
  value: SavedFilter,
  actor: Actor,
  resource: SavedResource,
  id?: string,
): SavedFilter {
  try {
    if (
      !validators.response_saved_filter_api_v1_saved_filters__filter_id__get(
        value,
      ) ||
      value.tenant_id !== actor.tenant_id ||
      value.owner_id !== actor.id ||
      value.selection.resource !== resource ||
      (id !== undefined && value.id !== id) ||
      savedName(value.name) !== value.name ||
      instant(value.updated_at) < instant(value.created_at)
    )
      reject();
    predicate(value.selection);
    return value;
  } catch {
    return reject();
  }
}
export function checkedSavedPage(
  value: SavedPage,
  actor: Actor,
  resource: SavedResource,
): SavedPage {
  if (!validators.response_saved_filters_api_v1_saved_filters_get(value))
    reject();
  const ids = new Set<string>(),
    names = new Set<string>();
  for (const row of value.items) {
    checkedSavedFilter(row, actor, resource);
    if (ids.has(row.id) || names.has(row.name)) reject();
    ids.add(row.id);
    names.add(row.name);
  }
  return value;
}
function authority(
  session: SessionController,
  resource: SavedResource,
  signal?: AbortSignal,
) {
  const state = session.getSnapshot();
  if (state.status !== "ready" || !state.user || signal?.aborted)
    throw new ApiFailure("session_required", "not_sent");
  if (resource === "events" && !["admin", "analyst"].includes(state.user.role))
    throw new ApiFailure("forbidden", "not_sent");
  return state as SessionState & { user: NonNullable<SessionState["user"]> };
}
function fence(
  session: SessionController,
  before: SessionState,
  signal?: AbortSignal,
) {
  if (signal?.aborted || session.getSnapshot() !== before)
    throw new ApiFailure("session_changed", "unknown");
}
function same(left: SavedFilter, right: SavedFilter) {
  return (
    left.id === right.id &&
    left.tenant_id === right.tenant_id &&
    left.owner_id === right.owner_id &&
    left.version === right.version &&
    left.schema_version === right.schema_version &&
    left.name === right.name &&
    instant(left.created_at) === instant(right.created_at) &&
    instant(left.updated_at) === instant(right.updated_at) &&
    predicate(left.selection) === predicate(right.selection)
  );
}
export async function freshSavedFilter(
  session: SessionController,
  source: SavedFilter,
  signal?: AbortSignal,
) {
  const before = authority(session, source.selection.resource, signal);
  checkedSavedFilter(source, before.user, source.selection.resource);
  const result = checkedSavedFilter(
    await session.request(
      "saved_filter_api_v1_saved_filters__filter_id__get",
      { path: { filter_id: source.id } },
      signal,
    ),
    before.user,
    source.selection.resource,
    source.id,
  );
  fence(session, before, signal);
  if (!same(result, source)) throw new ApiFailure("conflict", "rejected");
  return result;
}
export async function mutateSavedFilter(
  session: SessionController,
  change: SavedChange,
  signal?: AbortSignal,
): Promise<SavedPage> {
  const resource =
    change.action === "delete"
      ? change.source.selection.resource
      : change.selection.resource;
  const before = authority(session, resource, signal);
  const name = change.action === "delete" ? "" : savedName(change.name);
  if (change.action !== "create") {
    checkedSavedFilter(change.source, before.user, resource);
    await freshSavedFilter(session, change.source, signal);
    fence(session, before, signal);
  }
  let saved: SavedFilter | undefined;
  if (change.action === "delete") {
    const deleted = await session.request(
      "delete_saved_filter_api_v1_saved_filters__filter_id__delete",
      {
        path: { filter_id: change.source.id },
        body: { version: change.source.version },
      },
      signal,
    );
    fence(session, before, signal);
    if (
      !validators.response_delete_saved_filter_api_v1_saved_filters__filter_id__delete(
        deleted,
      ) ||
      deleted.id !== change.source.id ||
      deleted.tenant_id !== before.user.tenant_id ||
      deleted.owner_id !== before.user.id ||
      deleted.resource !== resource ||
      deleted.deleted_version !== change.source.version
    )
      reject();
  } else {
    const selection = savedSelection(resource, change.selection.filters);
    const source = change.action === "update" ? change.source : undefined;
    const changed =
      source &&
      (name !== source.name ||
        predicate(selection) !== predicate(source.selection));
    if (source && changed && source.version === 2 ** 31 - 1)
      throw new ConfigurationValidation(
        "Refresh and review this filter before another change.",
      );
    const response = source
      ? await session.request(
          "update_saved_filter_api_v1_saved_filters__filter_id__patch",
          {
            path: { filter_id: source.id },
            body: { version: source.version, name, selection },
          },
          signal,
        )
      : await session.request(
          "create_saved_filter_api_v1_saved_filters_post",
          { body: { name, selection } },
          signal,
        );
    fence(session, before, signal);
    saved = checkedSavedFilter(response, before.user, resource, source?.id);
    if (
      saved.name !== name ||
      predicate(saved.selection) !== predicate(selection) ||
      saved.version !== (source ? source.version + (changed ? 1 : 0) : 1) ||
      (source && instant(saved.created_at) !== instant(source.created_at)) ||
      (source && !changed && !same(saved, source))
    )
      reject();
  }
  try {
    const page = checkedSavedPage(
      await session.request(
        "saved_filters_api_v1_saved_filters_get",
        { query: { resource } },
        signal,
      ),
      before.user,
      resource,
    );
    fence(session, before, signal);
    if (
      saved
        ? !page.items.some((row) => same(row, saved!))
        : page.items.some(
            (row) =>
              row.id === (change.action === "delete" ? change.source.id : ""),
          )
    )
      reject();
    return page;
  } catch (error) {
    throw new ApiFailure(
      error instanceof ApiFailure ? error.code : "invalid_response",
      "unknown",
    );
  }
}
