import assert from "node:assert/strict";
import { test } from "node:test";
import * as validators from "../../apps/web/src/lib/api/generated/validators.cjs";

// Local lab only; external gate open. These shapes are the browser-visible import contracts.
const id = crypto.randomUUID();
const now = "2026-11-24T10:00:00.123456Z";
const summary = {
  rows: 1,
  add: 1,
  change: 0,
  unchanged: 0,
  unmatched: 0,
  suggestions_new: 1,
};
const batch = {
  id,
  tenant_id: crypto.randomUUID(),
  kind: "nac_endpoints" as const,
  contract_version: 1,
  digest: "a".repeat(64),
  status: "previewed" as const,
  row_count: 1,
  summary,
  created_by: crypto.randomUUID(),
  created_at: now,
  applied_by: null,
  applied_at: null,
  scope_note: "local lab only; external gate open",
  entries: [
    {
      row: 1,
      key: "=HYPERLINK(1) / 02:00:5e:20:00:01",
      outcome: "add",
      suggestion: "new",
      changes: [
        {
          attribute: "nac_posture",
          qualifier: "",
          old_value: null,
          new_value: "@SUM(A1)",
        },
      ],
    },
  ],
  duplicate: false,
};

test("an import request is closed and bounded", () => {
  const request = validators.request_preview_import_api_v1_imports_post;
  const body = { kind: "cmms_assets", format: "csv", content: "a,b\n1,2\n" };
  assert.equal(request({ body }), true);
  for (const bad of [
    { ...body, kind: "vendor_api" },
    { ...body, format: "xlsx" },
    { ...body, content: "" },
    { ...body, content: "x".repeat(200_001) },
    { ...body, url: "http://example.invalid" },
  ])
    assert.equal(request({ body: bad }), false);
});

test("formula-looking values stay ordinary text in responses", () => {
  const response = validators.response_preview_import_api_v1_imports_post;
  assert.equal(response(batch), true);
  assert.equal(response({ ...batch, status: "approved" }), false);
  assert.equal(response({ ...batch, extra: true }), false);
});

test("suggestion decisions need a rationale and show only synthetic hardware addresses", () => {
  const request =
    validators.request_approve_binding_suggestion_api_v1_binding_suggestions__suggestion_id__approve_post;
  assert.equal(
    request({
      path: { suggestion_id: id },
      body: { rationale: "Confirmed against the synthetic lab sheet" },
    }),
    true,
  );
  assert.equal(
    request({ path: { suggestion_id: id }, body: { rationale: "no" } }),
    false,
  );
  const page =
    validators.response_binding_suggestions_api_v1_binding_suggestions_get;
  const item = {
    id,
    tenant_id: batch.tenant_id,
    batch_id: id,
    device_id: id,
    capture_segment_id: id,
    mac: "02:00:5e:20:00:01",
    ip: "192.0.2.5",
    status: "pending",
    binding_id: null,
    decided_by: null,
    decided_at: null,
    decision_rationale: null,
    created_at: now,
  };
  assert.equal(page({ items: [item], next_cursor: null }), true);
  assert.equal(
    page({ items: [{ ...item, mac: "00:1a:2b:3c:4d:5e" }], next_cursor: null }),
    false,
  );
});
