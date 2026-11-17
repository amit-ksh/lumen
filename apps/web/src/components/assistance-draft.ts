import { ApiFailure } from "../lib/api/client.ts";
import type { Outputs } from "../lib/api/client.ts";
import type { SessionController } from "../lib/session.ts";
import type { Incident } from "./investigation-common";

export type Assistance =
  Outputs["investigation_assistance_api_v1_incidents__incident_id__assistance_post"];
export type AssistanceTarget = Pick<Incident, "id" | "kind" | "version">;

export async function prepareAssistance(
  session: SessionController,
  target: AssistanceTarget,
  signal?: AbortSignal,
): Promise<Assistance> {
  const before = session.getSnapshot();
  if (before.status !== "ready" || !before.user)
    throw new ApiFailure("session_required", "not_sent");
  if (!before.user.active || !["admin", "analyst"].includes(before.user.role))
    throw new ApiFailure("forbidden", "not_sent");
  if (signal?.aborted) throw new ApiFailure("aborted", "not_sent");
  const epoch = before.epoch;
  const actor = before.user.id;
  const tenant = before.user.tenant_id;
  const role = before.user.role;
  const { id, kind, version } = target;
  const result = await session.request(
    "investigation_assistance_api_v1_incidents__incident_id__assistance_post",
    { path: { incident_id: id }, query: { kind } },
    signal,
  );
  if (signal?.aborted) throw new ApiFailure("aborted", "unknown");
  const current = session.getSnapshot();
  if (
    current.status !== "ready" ||
    current.epoch !== epoch ||
    current.user?.id !== actor ||
    current.user.tenant_id !== tenant ||
    current.user.role !== role ||
    !current.user.active
  )
    throw new ApiFailure("session_changed", "unknown");
  if (target.id !== id || target.kind !== kind || target.version !== version)
    throw new ApiFailure("conflict", "rejected", 409);
  const { bundle, analysis } = result;
  const source = bundle.minimized_evidence.case;
  const local = new Map(
    bundle.local_references.map((entry) => [entry.ref, entry]),
  );
  const origin = local.get(source.ref);
  const alerts = new Set(
    bundle.local_references
      .filter((entry) => entry.resource === "alert")
      .map((entry) => entry.kind + ":" + entry.record_id),
  );
  const groups = [
    analysis.observed_facts,
    analysis.explanations,
    analysis.hypotheses,
    analysis.missing_evidence,
    analysis.recommended_checks,
  ];
  if (
    source.kind !== kind ||
    origin?.resource !== "incident" ||
    origin.kind !== kind ||
    origin.record_id !== id ||
    bundle.local_references.filter((entry) => entry.resource === "incident")
      .length !== 1 ||
    local.size !== bundle.local_references.length ||
    bundle.facts_sha256 !== analysis.facts_sha256 ||
    groups.some((items) =>
      items.some((item) => item.references.some((ref) => !local.has(ref))),
    ) ||
    bundle.local_references.some(
      (entry) =>
        entry.parent_alert_id !== null &&
        !alerts.has(entry.kind + ":" + entry.parent_alert_id),
    ) ||
    !analysis.summary.trim() ||
    !analysis.draft.trim() ||
    (analysis.mode === "deterministic"
      ? analysis.reason === null || analysis.model_version !== null
      : analysis.reason !== null || !analysis.model_version?.trim())
  )
    throw new ApiFailure("invalid_response", "rejected");
  if (source.version !== version)
    throw new ApiFailure("conflict", "rejected", 409);
  return result;
}
