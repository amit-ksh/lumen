import { ApiFailure } from "../lib/api/client.ts";
import type { Outputs } from "../lib/api/client.ts";
import type { SessionController } from "../lib/session.ts";
import type { Incident } from "./investigation-common";

export type Assistance =
  Outputs["investigation_assistance_api_v1_incidents__incident_id__assistance_post"];
export type AssistancePoll =
  Outputs["investigation_assistance_state_api_v1_incidents__incident_id__assistance_get"];
export type Generation = Assistance["generation"];
export type AssistanceTarget = Pick<Incident, "id" | "kind" | "version">;

/** POST: the deterministic explanation now; an AI summary is queued when AI is enabled. */
export function prepareAssistance(
  session: SessionController,
  target: AssistanceTarget,
  signal?: AbortSignal,
): Promise<Assistance> {
  return assistance(session, target, signal, "post");
}

/** GET: read-only poll of the AI summary state; it never queues anything. */
export function pollAssistance(
  session: SessionController,
  target: AssistanceTarget,
  signal?: AbortSignal,
): Promise<AssistancePoll> {
  return assistance(session, target, signal, "get");
}

async function assistance(
  session: SessionController,
  target: AssistanceTarget,
  signal: AbortSignal | undefined,
  method: "post" | "get",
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
  const result: Assistance = await session.request(
    method === "post"
      ? "investigation_assistance_api_v1_incidents__incident_id__assistance_post"
      : "investigation_assistance_state_api_v1_incidents__incident_id__assistance_get",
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
  const ai = result.generation.ai_analysis;
  const groups = [analysis, ...(ai ? [ai] : [])].flatMap((item) => [
    item.observed_facts,
    item.explanations,
    item.hypotheses,
    item.missing_evidence,
    item.recommended_checks,
  ]);
  if (
    result.generation.state === "succeeded"
      ? !ai ||
        ai.mode !== "ai_assisted" ||
        ai.reason !== null ||
        !ai.model_version?.trim() ||
        ai.facts_sha256 !== bundle.facts_sha256 ||
        !ai.summary.trim() ||
        !ai.draft.trim()
      : ai !== null
  )
    throw new ApiFailure("invalid_response", "rejected");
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
    analysis.mode !== "deterministic" ||
    analysis.reason === null ||
    analysis.model_version !== null
  )
    throw new ApiFailure("invalid_response", "rejected");
  if (source.version !== version)
    throw new ApiFailure("conflict", "rejected", 409);
  return result;
}
