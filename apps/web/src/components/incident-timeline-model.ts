/**
 * Pure merge of an investigation's recorded history, notes and linked alerts
 * into one time-ordered list. Each entry says which clock it uses: source
 * event time (when the observation happened, as reported) or server record
 * time (when Lumen stored it). The two are never blended.
 */
import type { Outputs } from "../lib/api/client.ts";

export type History =
  Outputs["incident_history_api_v1_incidents__incident_id__history_get"]["items"][number];
export type NoteRecord =
  Outputs["incident_notes_api_v1_incidents__incident_id__notes_get"]["items"][number];
export type LinkedAlert =
  Outputs["incident_alerts_api_v1_incidents__incident_id__alerts_get"]["items"][number];

export type TimeBasis = "source_event" | "server_record";
export type TimelineKind =
  | "created"
  | "attached"
  | "noted"
  | "status_changed"
  | "reopened"
  | "assigned"
  | "alert";

export type TimelineEntry = {
  key: string;
  kind: TimelineKind;
  /** The time used for ordering, ISO 8601 as returned by the API. */
  at: string;
  basis: TimeBasis;
  /** Server record time when `at` is a source event time. */
  recordedAt?: string;
  /** Last observation when the alert covers a window. */
  until?: string;
  title: string;
  text?: string;
  actor?: string;
  note?: NoteRecord;
  alert?: { kind: LinkedAlert["kind"]; id: string };
};

const actionTitles: Record<History["action"], string> = {
  created: "Investigation created",
  attached: "Alert attached",
  noted: "Note added",
  status_changed: "Status changed",
  reopened: "Investigation reopened",
  assigned: "Assignment changed",
};

export function alertEntry(alert: LinkedAlert): TimelineEntry {
  const common = {
    kind: "alert" as const,
    alert: { kind: alert.kind, id: alert.id },
    recordedAt: alert.created_at,
  };
  if (alert.kind === "sensor") {
    return {
      ...common,
      key: "alert:" + alert.id,
      at: alert.episode.detected_at,
      basis: "server_record",
      recordedAt: undefined,
      title: `${alert.rule_id} · ${alert.title}`,
      text: "Sensor visibility alert. Time is the server's detection time; no source clock is involved.",
    };
  }
  return {
    ...common,
    key: "alert:" + alert.id,
    at: alert.first_seen_at,
    until: alert.last_seen_at,
    basis: "source_event",
    title: `${alert.rule_id} · ${alert.kind === "network" ? "Network" : "Signal"} alert`,
    text: alert.description,
  };
}

function statusText(entry: History): string | undefined {
  const before = entry.before_state?.status;
  const after = entry.after_state.status;
  if (entry.action === "status_changed" || entry.action === "reopened")
    return `${before ? before.replace("_", " ") : "none"} to ${after.replace("_", " ")}. ${entry.rationale}`;
  return entry.rationale || undefined;
}

export function buildTimeline(input: {
  history: History[];
  notes: NoteRecord[];
  alerts: LinkedAlert[];
}): TimelineEntry[] {
  const notes = new Map(input.notes.map((note) => [note.id, note]));
  const entries: TimelineEntry[] = input.history.map((entry) => {
    const note = entry.note_id ? notes.get(entry.note_id) : undefined;
    return {
      key: "history:" + entry.id,
      kind: entry.action,
      at: entry.created_at,
      basis: "server_record",
      title: actionTitles[entry.action],
      text: note ? undefined : statusText(entry),
      actor: entry.actor_name,
      note,
      alert: entry.alert_ref ?? undefined,
    };
  });
  const attachedNotes = new Set(
    input.history.map((entry) => entry.note_id).filter(Boolean),
  );
  // A note whose history entry is on another page still belongs in the list.
  for (const note of input.notes)
    if (!attachedNotes.has(note.id))
      entries.push({
        key: "note:" + note.id,
        kind: "noted",
        at: note.created_at,
        basis: "server_record",
        title: actionTitles.noted,
        actor: note.actor_name,
        note,
      });
  for (const alert of input.alerts) entries.push(alertEntry(alert));
  return entries.sort(
    (a, b) => Date.parse(a.at) - Date.parse(b.at) || a.key.localeCompare(b.key),
  );
}
