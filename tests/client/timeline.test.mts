import assert from "node:assert/strict";
import { test } from "node:test";
import {
  buildTimeline,
  type History,
  type LinkedAlert,
  type NoteRecord,
} from "../../apps/web/src/components/incident-timeline-model.ts";

const id = (n: number) =>
  `12345678-1234-4234-8234-${String(n).padStart(12, "0")}`;
const state = (status: "open" | "under_review" | "resolved") => ({
  assigned_user_id: null,
  resolution_reason: null,
  resolved_at: null,
  status,
  version: 1,
});
function history(n: number, action: History["action"], at: string): History {
  return {
    action,
    actor_id: id(90),
    actor_name: "Analyst",
    after_state: state(action === "status_changed" ? "under_review" : "open"),
    alert_ref: null,
    before_state: action === "created" ? null : state("open"),
    created_at: at,
    id: id(n),
    note_id: null,
    operation_id: id(n + 100),
    rationale: "Reviewing evidence",
    version: n,
  } as History;
}

test("timeline orders by time, keeps clocks separate and merges notes", () => {
  const noted = {
    ...history(2, "noted", "2026-01-01T10:05:00Z"),
    note_id: id(50),
  };
  const note = {
    actor_id: id(90),
    actor_name: "Analyst",
    body: "Peer looks like a lab laptop",
    body_format: "plain_text",
    created_at: "2026-01-01T10:05:00Z",
    id: id(50),
    operation_id: id(150),
    version: 2,
  } as NoteRecord;
  const network = {
    kind: "network",
    id: id(70),
    rule_id: "NET-001",
    description: "New peer",
    first_seen_at: "2026-01-01T09:00:00Z",
    last_seen_at: "2026-01-01T09:30:00Z",
    created_at: "2026-01-01T09:31:00Z",
  } as LinkedAlert;
  const sensor = {
    kind: "sensor",
    id: id(71),
    rule_id: "SYS-001",
    title: "Heartbeat gap",
    created_at: "2026-01-01T10:10:00Z",
    episode: { detected_at: "2026-01-01T10:09:00Z" },
  } as LinkedAlert;
  const entries = buildTimeline({
    history: [
      history(3, "status_changed", "2026-01-01T10:20:00Z"),
      noted,
      history(1, "created", "2026-01-01T10:00:00Z"),
    ],
    notes: [note],
    alerts: [sensor, network],
  });
  assert.deepEqual(
    entries.map((entry) => entry.kind),
    ["alert", "created", "noted", "alert", "status_changed"],
  );
  assert.equal(entries[0]!.basis, "source_event");
  assert.equal(entries[0]!.recordedAt, "2026-01-01T09:31:00Z");
  assert.equal(entries[3]!.basis, "server_record");
  assert.equal(entries[2]!.note?.body, "Peer looks like a lab laptop");
  assert.match(entries[4]!.text!, /open to under review/);
});

test("a note without a visible history entry still appears once", () => {
  const note = {
    actor_name: "A",
    body: "x",
    body_format: "plain_text",
    created_at: "2026-01-01T10:05:00Z",
    id: id(51),
  } as NoteRecord;
  const entries = buildTimeline({ history: [], notes: [note], alerts: [] });
  assert.equal(entries.length, 1);
  assert.equal(entries[0]!.kind, "noted");
});
