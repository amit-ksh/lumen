import assert from "node:assert/strict";
import test from "node:test";
import { ApiFailure } from "../../apps/web/src/lib/api/client.ts";
import { ConfigurationValidation } from "../../apps/web/src/components/configuration-values.ts";
import {
  auditFilters,
  checkedAuditPage,
  checkedAuditRecord,
  checkedAuditVerification,
  type AuditRecord,
  type AuditVerification,
} from "../../apps/web/src/components/audit-read.ts";
import { id } from "./fixtures.mts";

const other = "385ee757-3205-499e-aac3-01ddaf4d5f0b";
function record(changes: Partial<AuditRecord> = {}): AuditRecord {
  return {
    id,
    tenant_id: id,
    sequence: "9223372036854775807",
    encoding_version: 1,
    actor_type: "system",
    actor_id: null,
    action: "tenant.created",
    resource_type: "tenant",
    resource_id: id,
    occurred_at: "2026-11-09T00:00:00.123456Z",
    request_id: id,
    metadata: {
      outcome: "success",
      fields_changed: [],
      reason_code: "synthetic_test",
    },
    previous_hash: "0".repeat(64),
    entry_hash: "a".repeat(64),
    ...changes,
  };
}
function verified(changes: Partial<AuditVerification> = {}): AuditVerification {
  return {
    status: "verified",
    failure_code: null,
    tenant_id: id,
    checked_at: "2026-11-09T00:00:00.123456Z",
    checked_count: 1,
    max_entries: 10000,
    head_sequence: "1",
    head_hash: "a".repeat(64),
    assurance: "local_chain_only",
    anchor_status: {
      state: "none",
      anchor_count: 0,
      anchored_sequence: null,
      anchored_at: null,
      retain_until: null,
      events_since_anchor: null,
      custody: "local_lab_not_independent",
    },
    ...changes,
  } as AuditVerification;
}
function invalid(work: () => unknown) {
  assert.throws(
    work,
    (error) => error instanceof ApiFailure && error.code === "invalid_response",
  );
}

test("audit filters trim, normalize UUID case and validate supported closed values", () => {
  assert.deepEqual(
    auditFilters({
      action: " user.created ",
      resource_type: " user ",
      actor_id: id.toUpperCase(),
      resource_id: " ",
    }),
    { action: "user.created", resource_type: "user", actor_id: id },
  );
  assert.deepEqual(auditFilters({ action: " ", actor_id: "" }), {});
  for (const values of [
    { action: "unknown.action" },
    { resource_type: "unknown" },
    { resource_id: "not-a-uuid" },
    { actor_id: "not-a-uuid" },
  ])
    assert.throws(() => auditFilters(values), ConfigurationValidation);
});

test("exact maximum bigint text, page order and owned details remain unchanged", () => {
  const row = record();
  assert.equal(checkedAuditRecord(row, id, id), row);
  const page = {
    items: [row, record({ id: other, sequence: "9223372036854775806" })],
    next_cursor: null,
  };
  assert.equal(
    checkedAuditPage(page, id, { limit: 2, action: "tenant.created" }),
    page,
  );
  assert.equal(row.sequence, "9223372036854775807");
});

for (const change of [
  { tenant_id: other },
  { sequence: "0" },
  { sequence: "01" },
  { sequence: "1e3" },
  { sequence: "9223372036854775808" },
  { actor_id: id },
  { actor_type: "user", actor_id: null },
] as Partial<AuditRecord>[]) {
  test("audit record rejects wrong scope, impossible actor or inexact sequence", () => {
    invalid(() => checkedAuditRecord(record(change), id));
  });
}
test("audit detail and each requested filter bind exact owned metadata", () => {
  invalid(() => checkedAuditRecord(record(), id, other));
  for (const filters of [
    { action: "user.created" },
    { resource_type: "user" },
    { resource_id: other },
    { actor_id: other },
  ] as const)
    invalid(() =>
      checkedAuditPage({ items: [record()], next_cursor: null }, id, filters),
    );
});
test("duplicate, unordered, overlong and empty continued pages cannot enter display", () => {
  for (const items of [
    [record(), record()],
    [record({ id: other, sequence: "1" }), record()],
  ])
    invalid(() => checkedAuditPage({ items, next_cursor: null }, id, {}));
  invalid(() =>
    checkedAuditPage(
      {
        items: [record(), record({ id: other, sequence: "1" })],
        next_cursor: null,
      },
      id,
      { limit: 1 },
    ),
  );
  invalid(() =>
    checkedAuditPage({ items: [], next_cursor: "a." + "a".repeat(64) }, id, {}),
  );
});

test("only coherent local verification reaches its exact requested owned head", () => {
  assert.equal(
    checkedAuditVerification(verified(), id, 10000).status,
    "verified",
  );
  assert.equal(
    checkedAuditVerification(
      verified({ head_sequence: "0", checked_count: 0 }),
      id,
      10000,
    ).status,
    "verified",
  );
  assert.equal(
    checkedAuditVerification(
      verified({
        status: "invalid",
        failure_code: "head_mismatch",
        head_sequence: "0",
        checked_count: 5,
      }),
      id,
      10000,
    ).status,
    "invalid",
  );
  const limited = verified({
    status: "incomplete",
    failure_code: "verification_limit",
    head_sequence: "9223372036854775807",
    checked_count: 0,
  });
  assert.equal(
    checkedAuditVerification(limited, id, 10000).head_sequence,
    "9223372036854775807",
  );
});
for (const change of [
  { tenant_id: other },
  { head_sequence: "2" },
  { head_sequence: "01" },
  { head_sequence: "9223372036854775808" },
  { checked_count: -1 },
  { checked_count: 1.5 },
  { checked_count: 10001 },
  { max_entries: 1 },
  {
    status: "incomplete",
    failure_code: "verification_limit",
    head_sequence: "10000",
    checked_count: 0,
  },
  {
    status: "incomplete",
    failure_code: "verification_limit",
    head_sequence: "10001",
    checked_count: 1,
  },
] as Partial<AuditVerification>[]) {
  test("incoherent scope, count or bound cannot become a local verification badge", () => {
    invalid(() => checkedAuditVerification(verified(change), id, 10000));
  });
}

test("export audit facts agree with their action and resource without weakening existing checks", () => {
  const row = record({
    action: "export.prepared",
    resource_type: "metadata_export",
    metadata: {
      ...record().metadata,
      export: {
        resource: "events",
        record_count: 1,
        columns_version: 1,
        content_sha256: "a".repeat(64),
        selection_sha256: "b".repeat(64),
      },
    },
  });
  assert.equal(checkedAuditRecord(row, id), row);
  invalid(() => checkedAuditRecord({ ...row, action: "tenant.created" }, id));
  invalid(() => checkedAuditRecord({ ...row, resource_type: "tenant" }, id));
  invalid(() =>
    checkedAuditRecord({ ...row, metadata: record().metadata }, id),
  );
});

for (const [action, resource, metadata] of [
  [
    "retention.investigation_content_erased",
    "investigation_retirement",
    { investigation_retirement_sha256: "a".repeat(64) },
  ],
  [
    "retention.positive_evidence_approved",
    "positive_evidence_expiry",
    { positive_evidence_approval_sha256: "b".repeat(64) },
  ],
  [
    "retention.positive_evidence_erasure_authorized",
    "positive_evidence_erasure",
    { positive_evidence_erasure_sha256: "c".repeat(64) },
  ],
  [
    "retention.configuration_revision_approved",
    "configuration_retention_approval",
    { configuration_approval_sha256: "e".repeat(64) },
  ],
  [
    "retention.configuration_revision_erased",
    "configuration_revision_erasure",
    { configuration_erasure_sha256: "f".repeat(64) },
  ],
] as const) {
  test(`${action} requires the corresponding receipt and an administrator event`, () => {
    const row = record({
      action,
      resource_type: resource,
      actor_type: "user",
      actor_id: id,
      metadata: {
        outcome: "success",
        fields_changed: [],
        reason_code: "retention_approved",
        ...metadata,
      },
    });
    assert.equal(checkedAuditRecord(row, id), row);
    invalid(() => checkedAuditRecord({ ...row, action: "tenant.created" }, id));
    invalid(() => checkedAuditRecord({ ...row, resource_type: "tenant" }, id));
    invalid(() =>
      checkedAuditRecord({ ...row, metadata: record().metadata }, id),
    );
    invalid(() =>
      checkedAuditRecord({ ...row, actor_type: "system", actor_id: null }, id),
    );
  });
}

test("evidence removal progress requires its scoped system audit proof", () => {
  const row = record({
    action: "retention.positive_erasure_chunk",
    resource_type: "positive_erasure_chunk",
    actor_type: "system",
    actor_id: null,
    metadata: {
      outcome: "success",
      fields_changed: [],
      reason_code: "retention_approved",
      positive_evidence_erasure_sha256: "d".repeat(64),
    },
  });
  assert.equal(checkedAuditRecord(row, id), row);
  invalid(() =>
    checkedAuditRecord({ ...row, actor_type: "user", actor_id: id }, id),
  );
  invalid(() =>
    checkedAuditRecord({ ...row, resource_type: "retention_run" }, id),
  );
  invalid(() =>
    checkedAuditRecord({ ...row, metadata: record().metadata }, id),
  );
});
