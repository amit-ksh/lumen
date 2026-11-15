import assert from "node:assert/strict";
import { test } from "node:test";
import type { Inputs } from "../../apps/web/src/lib/api/client.ts";
import * as validators from "../../apps/web/src/lib/api/generated/validators.cjs";
import {
  buildIntent,
  DraftValidation,
  ReceiptMismatch,
  sendIntent,
} from "../../apps/web/src/components/workflow-intent.ts";
import type {
  Incident,
  Receipt,
} from "../../apps/web/src/components/investigation-common.tsx";
import type { SessionController } from "../../apps/web/src/lib/session.ts";

const target: Incident = {
  kind: "manual",
  id: crypto.randomUUID(),
  title: "Synthetic manual case",
  summary: "Review of fictional network metadata only.",
  status: "open",
  version: 7,
  assigned_user_id: null,
  resolved_at: null,
  resolution_reason: null,
  severity_max: null,
  alert_count: 0,
  time_basis: "human_record_time",
  created_at: "2026-11-06T00:00:00Z",
  updated_at: "2026-11-06T00:00:00Z",
};
function form(values: Record<string, string>) {
  const data = new FormData();
  for (const [name, value] of Object.entries(values)) data.set(name, value);
  return data;
}
function note(body: string) {
  return buildIntent(
    { type: "note" },
    crypto.randomUUID(),
    target,
    form({ body }),
  );
}
test("the full 4000 emoji note allowance survives the UI intent boundary", () => {
  const result = note("😀".repeat(4000));
  assert.equal(
    result.operation,
    "add_note_api_v1_incidents__incident_id__notes_post",
  );
  if (result.operation !== "add_note_api_v1_incidents__incident_id__notes_post")
    throw new Error("Wrong operation");
  assert.equal([...result.args.body.body].length, 4000);
  assert.equal(
    new TextEncoder().encode(result.args.body.body).byteLength,
    16000,
  );
  assert.throws(() => note("😀".repeat(4001)), DraftValidation);
});
test("length checks run after NFC normalization, including expansion and Hangul composition", () => {
  assert.doesNotThrow(() => note("\u1100\u1161\u11A8".repeat(4000)));
  assert.throws(() => note("\u0344".repeat(4000)), DraftValidation);
  const result = note("e\u0301");
  if (result.operation !== "add_note_api_v1_incidents__incident_id__notes_post")
    throw new Error("Wrong operation");
  assert.equal(result.args.body.body, "é");
});
test("plain note controls, whitespace and malformed Unicode are rejected before sending", () => {
  for (const value of ["  ", "a\u0000b", "a\u0007b", "a\u007Fb"])
    assert.throws(() => note(value), DraftValidation);
  // Native FormData converts lone surrogates to replacement characters before
  // get(). Override only this synthetic getter to exercise the raw-text guard.
  class MalformedText extends FormData {
    override get(): string {
      return "a\uD800b";
    }
  }
  assert.throws(
    () =>
      buildIntent(
        { type: "note" },
        crypto.randomUUID(),
        target,
        new MalformedText(),
      ),
    DraftValidation,
  );
  const result = note(" first\r\n\tsecond ");
  if (result.operation !== "add_note_api_v1_incidents__incident_id__notes_post")
    throw new Error("Wrong operation");
  assert.equal(result.args.body.body, "first\n\tsecond");
});
test("reason text is a bounded single paragraph", () => {
  for (const rationale of [
    "short",
    "first line\nsecond line",
    "\u0000".repeat(12),
    "a".repeat(501),
  ])
    assert.throws(
      () =>
        buildIntent(
          { type: "reopen" },
          crypto.randomUUID(),
          target,
          form({ rationale }),
        ),
      DraftValidation,
    );
});
test("the fetched typed parent supplies version and identity, never arbitrary form fields", () => {
  const operation = crypto.randomUUID();
  const result = buildIntent(
    { type: "note" },
    operation,
    target,
    form({
      body: "Synthetic human note",
      expected_version: "900",
      incident_id: crypto.randomUUID(),
      tenant_id: crypto.randomUUID(),
      kind: "sensor",
      severity: "high",
      actor_id: crypto.randomUUID(),
    }),
  );
  assert.equal(
    result.operation,
    "add_note_api_v1_incidents__incident_id__notes_post",
  );
  if (result.operation !== "add_note_api_v1_incidents__incident_id__notes_post")
    throw new Error("Wrong operation");
  assert.deepEqual(result.args.path, { incident_id: target.id });
  assert.deepEqual(result.args.query, { kind: "manual" });
  assert.deepEqual(result.args.body, {
    operation_id: operation,
    expected_version: 7,
    body: "Synthetic human note",
  });
});
test("manual creation counts scalar characters rather than UTF-16 code units", () => {
  assert.throws(
    () =>
      buildIntent(
        { type: "create" },
        crypto.randomUUID(),
        undefined,
        form({ title: "😀😀", summary: "Synthetic summary" }),
      ),
    DraftValidation,
  );
  assert.doesNotThrow(() =>
    buildIntent(
      { type: "create" },
      crypto.randomUUID(),
      undefined,
      form({ title: "😀".repeat(120), summary: "Synthetic summary" }),
    ),
  );
});
test("attachment needs explicit typed selection and a manual case", () => {
  assert.throws(
    () =>
      buildIntent(
        { type: "attach" },
        crypto.randomUUID(),
        target,
        form({ rationale: "Synthetic reviewed relationship" }),
      ),
    DraftValidation,
  );
  const selected = { kind: "sensor" as const, id: crypto.randomUUID() };
  const result = buildIntent(
    { type: "attach" },
    crypto.randomUUID(),
    target,
    form({ rationale: "Synthetic reviewed relationship" }),
    { alert: selected },
  );
  if (
    result.operation !==
    "attach_alert_api_v1_incidents__incident_id__alerts_post"
  )
    throw new Error("Wrong operation");
  assert.equal(result.args.body.alert_kind, "sensor");
  assert.equal(result.args.body.alert_id, selected.id);
});
test("unassignment must be explicit and differs from an unselected field", () => {
  const data = form({ rationale: "Human assignment review complete" });
  assert.throws(
    () => buildIntent({ type: "assign" }, crypto.randomUUID(), target, data),
    DraftValidation,
  );
  const result = buildIntent(
    { type: "assign" },
    crypto.randomUUID(),
    target,
    data,
    { assignee: null },
  );
  if (
    result.operation !==
    "assign_incident_api_v1_incidents__incident_id__assignment_patch"
  )
    throw new Error("Wrong operation");
  assert.equal(result.args.body.assigned_user_id, null);
});
test("a transport failure never automatically retries; explicit retry retains the exact intent", async () => {
  const attempts: unknown[] = [];
  const transport: Pick<SessionController, "request"> = {
    request: async (operation, args) => {
      attempts.push([operation, args]);
      throw new Error("Synthetic lost response");
    },
  };
  const original = note("Synthetic retry annotation");
  await assert.rejects(
    sendIntent(transport, original),
    /Synthetic lost response/,
  );
  assert.equal(attempts.length, 1);
  await assert.rejects(
    sendIntent(transport, original),
    /Synthetic lost response/,
  );
  assert.equal(attempts.length, 2);
  assert.deepEqual(attempts[0], attempts[1]);
});
function receiptForNote(operationId: string): Receipt {
  return {
    operation_id: operationId,
    kind: "manual",
    incident_id: target.id,
    action: "noted",
    resulting_version: target.version + 1,
    recorded_at: "2026-11-06T00:00:01Z",
  };
}
function response(receipt: Receipt): Pick<SessionController, "request"> {
  // This fake represents an already schema-validated write response. Its
  // narrow purpose is to test semantic receipt/intent binding after decoding.
  return { request: async () => receipt } as unknown as Pick<
    SessionController,
    "request"
  >;
}
test("a matching acknowledgement is returned without pretending it is the latest incident", async () => {
  const intent = note("Synthetic acknowledgement");
  const receipt = receiptForNote(intent.args.body.operation_id);
  assert.equal(await sendIntent(response(receipt), intent), receipt);
  assert.equal(receipt.resulting_version, 8);
});
for (const [label, changes] of [
  ["operation", { operation_id: crypto.randomUUID() }],
  ["typed parent", { kind: "network" }],
  ["parent identifier", { incident_id: crypto.randomUUID() }],
  ["action", { action: "reopened" }],
  ["resulting version", { resulting_version: 9 }],
] as const) {
  test(
    "a schema-valid mismatched " + label + " is an uncertain response",
    async () => {
      const intent = note("Synthetic receipt mismatch");
      const receipt = {
        ...receiptForNote(intent.args.body.operation_id),
        ...changes,
      };
      await assert.rejects(
        sendIntent(response(receipt), intent),
        ReceiptMismatch,
      );
    },
  );
}
test("creation acknowledgements must describe a new version-one manual case", async () => {
  const intent = buildIntent(
    { type: "create" },
    crypto.randomUUID(),
    undefined,
    form({
      title: "Synthetic creation",
      summary: "Human review of fictional lab metadata.",
    }),
  );
  const receipt: Receipt = {
    operation_id: intent.args.body.operation_id,
    kind: "manual",
    incident_id: crypto.randomUUID(),
    action: "created",
    resulting_version: 1,
    recorded_at: "2026-11-06T00:00:01Z",
  };
  assert.equal(await sendIntent(response(receipt), intent), receipt);
  for (const invalid of [
    { ...receipt, kind: "sensor" as const },
    { ...receipt, resulting_version: 2 },
  ])
    await assert.rejects(
      sendIntent(response(invalid), intent),
      ReceiptMismatch,
    );
});

test("note contracts preserve omitted plain requests and require an explicit known read format", () => {
  const request =
    validators.request_add_note_api_v1_incidents__incident_id__notes_post;
  const response =
    validators.response_incident_notes_api_v1_incidents__incident_id__notes_get;
  const args: Inputs["add_note_api_v1_incidents__incident_id__notes_post"] = {
    path: { incident_id: target.id },
    query: { kind: "manual" },
    body: {
      operation_id: crypto.randomUUID(),
      expected_version: 1,
      body: "**Synthetic** annotation",
    },
  };
  assert.equal(request(args), true);
  for (const body_format of ["plain_text", "markdown"])
    assert.equal(
      request({ ...args, body: { ...args.body, body_format } }),
      true,
    );
  for (const body_format of ["html", "MARKDOWN", null, true])
    assert.equal(
      request({ ...args, body: { ...args.body, body_format } }),
      false,
    );
  const note = {
    id: crypto.randomUUID(),
    actor_id: crypto.randomUUID(),
    actor_name: "Fictional analyst",
    operation_id: args.body.operation_id,
    version: 2,
    body: args.body.body,
    created_at: "2026-11-14T00:00:00Z",
  };
  assert.equal(response({ items: [note], next_cursor: null }), false);
  for (const body_format of ["plain_text", "markdown"])
    assert.equal(
      response({ items: [{ ...note, body_format }], next_cursor: null }),
      true,
    );
  for (const body_format of ["html", null, true])
    assert.equal(
      response({ items: [{ ...note, body_format }], next_cursor: null }),
      false,
    );
});

test("explicit Markdown intent binds format and normalized source", () => {
  const result = buildIntent(
    { type: "note" },
    crypto.randomUUID(),
    target,
    form({
      body: "  ## Cafe\u0301\r\n\r\n**Fictional** evidence  ",
      body_format: "markdown",
    }),
  );
  assert.equal(
    result.operation,
    "add_note_api_v1_incidents__incident_id__notes_post",
  );
  if (result.operation !== "add_note_api_v1_incidents__incident_id__notes_post")
    throw new Error("Wrong operation");
  assert.equal(result.args.query.kind, target.kind);
  assert.equal(result.args.body.body_format, "markdown");
  assert.equal(result.args.body.body, "## Café\n\n**Fictional** evidence");
  assert.equal(result.args.body.expected_version, target.version);
});

test("note representation is a closed human choice and keeps the existing source bounds", () => {
  for (const body_format of ["", "html", "MARKDOWN", "markdown "])
    assert.throws(
      () =>
        buildIntent(
          { type: "note" },
          crypto.randomUUID(),
          target,
          form({ body: "Synthetic note", body_format }),
        ),
      (error: unknown) =>
        error instanceof DraftValidation && error.field === "body_format",
    );
  for (const body_format of ["plain_text", "markdown"]) {
    assert.doesNotThrow(() =>
      buildIntent(
        { type: "note" },
        crypto.randomUUID(),
        target,
        form({ body: "😀".repeat(4000), body_format }),
      ),
    );
    assert.throws(
      () =>
        buildIntent(
          { type: "note" },
          crypto.randomUUID(),
          target,
          form({ body: "😀".repeat(4001), body_format }),
        ),
      DraftValidation,
    );
    assert.throws(
      () =>
        buildIntent(
          { type: "note" },
          crypto.randomUUID(),
          target,
          form({ body: "a\u0000b", body_format }),
        ),
      DraftValidation,
    );
  }
});

test("workflow canonical whitespace preserves FEFF and agrees with API source bounds in both formats", () => {
  for (const body_format of ["plain_text", "markdown"]) {
    const intendedBody = (raw: string) => {
      const result = buildIntent(
        { type: "note" },
        crypto.randomUUID(),
        target,
        form({ body: raw, body_format }),
      );
      if (
        result.operation !==
        "add_note_api_v1_incidents__incident_id__notes_post"
      )
        throw new Error("Wrong operation");
      return result.args.body.body;
    };
    assert.equal(intendedBody("\u0085\u2003**Cafe\u0301**\u0085"), "**Café**");
    assert.equal(
      intendedBody("\uFEFF**Fictional**\uFEFF"),
      "\uFEFF**Fictional**\uFEFF",
    );
    const full = "\uFEFF" + "a".repeat(3998) + "\uFEFF";
    assert.equal(intendedBody(full), full);
    assert.equal(intendedBody(" ".repeat(60000) + "a" + " ".repeat(5000)), "a");
    assert.throws(
      () => intendedBody("a" + " ".repeat(60000) + "b"),
      DraftValidation,
    );
    assert.throws(() => intendedBody("\u0085"), DraftValidation);
    assert.throws(
      () => intendedBody("\uFEFF" + "a".repeat(3999) + "\uFEFF"),
      DraftValidation,
    );
  }
});
