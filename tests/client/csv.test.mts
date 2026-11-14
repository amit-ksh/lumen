import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { test } from "node:test";
import { ApiFailure } from "../../apps/web/src/lib/api/client.ts";
import {
  csvBytes,
  csvSelection,
  type CsvFile,
  type CsvRecord,
} from "../../apps/web/src/components/csv-file.ts";

const id = "12345678-1234-4234-8234-123456789abc";
const other = "12345678-1234-4234-8234-123456789def";
const incidentColumns =
  "data_scope,kind,id,title,summary,status,version,assigned_user_id,resolved_at,resolution_reason,created_at,updated_at,first_seen_at,last_seen_at,time_basis,severity_max,alert_count";
function receipt(): CsvFile {
  const selection = csvSelection("incidents", [{ kind: "manual", id }]);
  const title = '\'=SUM(1,2) "🩺"\nLiteral synthetic text';
  const content =
    "\ufeff" +
    incidentColumns
      .split(",")
      .map((value) => '"' + value + '"')
      .join(",") +
    "\r\n" +
    ["'synthetic_lab", "'manual", "'" + id, title, ...Array(13).fill("")]
      .map((value) => '"' + value.replaceAll('"', '""') + '"')
      .join(",") +
    "\r\n";
  return {
    ...selection,
    data_scope: "synthetic_lab",
    export_id: other,
    prepared_at: "2026-11-14T00:00:00Z",
    columns_version: 1,
    filename: "mediguard-incidents.csv",
    media_type: "text/csv;charset=utf-8",
    row_count: 1,
    byte_length: Buffer.byteLength(content),
    csv_content: content,
    content_sha256: createHash("sha256").update(content, "utf8").digest("hex"),
  };
}
function invalid(failure: unknown) {
  assert.ok(failure instanceof ApiFailure);
  assert.equal(failure.code, "invalid_response");
  return true;
}

test("selection canonicalizes owned page references without mutating the page", () => {
  const original = [{ kind: "event" as const, id: id.toUpperCase() }];
  assert.deepEqual(csvSelection("events", original), {
    resource: "events",
    records: [{ kind: "event", id }],
  });
  assert.equal(original[0].id, id.toUpperCase());
  assert.equal(
    csvSelection("incidents", [
      { kind: "network", id },
      { kind: "sensor", id },
      { kind: "manual", id },
    ]).records.length,
    3,
  );
});
for (const [name, resource, records] of [
  ["empty", "events", []],
  [
    "duplicate normalized IDs",
    "events",
    [
      { kind: "event", id },
      { kind: "event", id: id.toUpperCase() },
    ],
  ],
  ["incident on event page", "events", [{ kind: "manual", id }]],
  ["event on incident page", "incidents", [{ kind: "event", id }]],
  ["unknown kind", "incidents", [{ kind: "alert", id }]],
  ["invalid ID", "events", [{ kind: "event", id: "private-invalid-sentinel" }]],
  [
    "101 records",
    "events",
    Array.from({ length: 101 }, (_, index) => ({
      kind: "event",
      id: "12345678-1234-4234-8234-" + index.toString(16).padStart(12, "0"),
    })),
  ],
] as const) {
  test("selection rejects " + name + " before transport", () => {
    assert.throws(
      () => csvSelection(resource, records as readonly CsvRecord[]),
      (error) =>
        error instanceof ApiFailure &&
        error.code === "invalid_request" &&
        error.outcome === "not_sent" &&
        !error.message.includes("private-invalid-sentinel"),
    );
  });
}

test("verified download bytes preserve exact UTF8, BOM, quotes and embedded newlines", async () => {
  const file = receipt();
  assert.ok(file.byte_length > file.csv_content.length);
  const bytes = await csvBytes(
    file,
    csvSelection("incidents", [{ kind: "manual", id }]),
  );
  assert.deepEqual(Buffer.from(bytes), Buffer.from(file.csv_content, "utf8"));
  assert.deepEqual([...bytes.slice(0, 3)], [239, 187, 191]);
});
for (const [name, change] of [
  ["wrong resource", { resource: "events" }],
  ["different selection", { records: [{ kind: "manual", id: other }] }],
  ["wrong kind", { records: [{ kind: "network", id }] }],
  ["different filename", { filename: "mediguard-events.csv" }],
  ["foreign filename", { filename: "private.html" }],
  ["wrong MIME", { media_type: "text/html" }],
  ["unlabelled scope", { data_scope: "production" }],
  ["wrong columns version", { columns_version: 2 }],
  ["row count mismatch", { row_count: 2 }],
  ["byte count mismatch", { byte_length: 1 }],
  ["over byte cap", { byte_length: 131073 }],
  ["boolean row count", { row_count: true }],
  ["invalid preparation time", { prepared_at: "not-a-time" }],
  ["digest mismatch", { content_sha256: "0".repeat(64) }],
  ["unknown receipt field", { private_value: "private-receipt-sentinel" }],
] as const) {
  test("download refuses " + name, async () => {
    await assert.rejects(
      csvBytes(
        { ...receipt(), ...change } as CsvFile,
        csvSelection("incidents", [{ kind: "manual", id }]),
      ),
      invalid,
    );
  });
}
for (const [name, transform] of [
  ["missing BOM", (value: string) => value.slice(1)],
  [
    "different header",
    (value: string) => value.replace('"data_scope"', '"unreviewed"'),
  ],
  ["missing final CRLF", (value: string) => value.slice(0, -2)],
  ["unpaired surrogate", (value: string) => value.replace("🩺", "\uD800")],
] as const) {
  test("matching hash cannot excuse " + name, async () => {
    const file = receipt();
    file.csv_content = transform(file.csv_content);
    file.byte_length = Buffer.byteLength(file.csv_content);
    file.content_sha256 = createHash("sha256")
      .update(file.csv_content)
      .digest("hex");
    await assert.rejects(
      csvBytes(file, csvSelection("incidents", [{ kind: "manual", id }])),
      invalid,
    );
  });
}

test("equal row counts cannot acknowledge a reordered selection", async () => {
  const file = receipt();
  file.row_count = 2;
  file.records = [
    { kind: "manual", id: other },
    { kind: "manual", id },
  ];
  await assert.rejects(
    csvBytes(
      file,
      csvSelection("incidents", [
        { kind: "manual", id },
        { kind: "manual", id: other },
      ]),
    ),
    invalid,
  );
});
