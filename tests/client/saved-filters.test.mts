import assert from "node:assert/strict";
import test from "node:test";
import { ApiFailure } from "../../apps/web/src/lib/api/client.ts";
import type {
  SessionController,
  SessionState,
} from "../../apps/web/src/lib/session.ts";
import { ConfigurationValidation } from "../../apps/web/src/components/configuration-values.ts";
import {
  checkedSavedFilter,
  checkedSavedPage,
  freshSavedFilter,
  mutateSavedFilter,
  savedName,
  savedSelection,
  type SavedFilter,
} from "../../apps/web/src/components/saved-filter-intent.ts";
import {
  readPersonalRetention,
  sendPersonalApproval,
  type PersonalApproval,
  type PersonalReceipt,
} from "../../apps/web/src/components/saved-filter-retention-intent.ts";
import { id } from "./fixtures.mts";
const actor = { id: "385ee757-3205-499e-aac3-01ddaf4d5f0b", tenant_id: id };
const filterId = "1a065ab3-65df-441e-9838-262e3e453095";
const list = "saved_filters_api_v1_saved_filters_get",
  detail = "saved_filter_api_v1_saved_filters__filter_id__get",
  create = "create_saved_filter_api_v1_saved_filters_post",
  update = "update_saved_filter_api_v1_saved_filters__filter_id__patch",
  remove = "delete_saved_filter_api_v1_saved_filters__filter_id__delete";
function row(changes: Partial<SavedFilter> = {}): SavedFilter {
  return {
    id: filterId,
    tenant_id: id,
    owner_id: actor.id,
    name: "Fictional view",
    selection: { resource: "events", filters: {} },
    schema_version: 1,
    version: 1,
    created_at: "2026-11-14T00:00:00.123456Z",
    updated_at: "2026-11-14T00:00:00.123456Z",
    ...changes,
  };
}
function harness(handler: (op: string, args: unknown) => Promise<unknown>) {
  let state = {
    status: "ready",
    epoch: 1,
    user: { ...actor, role: "analyst" },
  } as SessionState;
  const calls: string[] = [];
  return {
    session: {
      getSnapshot: () => state,
      async request(op: string, args: unknown) {
        calls.push(op);
        return handler(op, args);
      },
    } as unknown as SessionController,
    calls,
    change: () => {
      state = { ...state, epoch: state.epoch + 1 };
    },
    role: (role: "viewer" | "admin") => {
      state = { ...state, user: { ...state.user!, role } };
    },
  };
}
const uncertain = (error: unknown) =>
  error instanceof ApiFailure && error.outcome === "unknown";
test("saved selection excludes pagination and preserves zero without accepting unknown resource fields", () => {
  assert.deepEqual(
    savedSelection("events", {
      limit: 20,
      after: "cursor",
      origin_port: 0,
      responder_ip: null,
    }),
    { resource: "events", filters: { origin_port: 0 } },
  );
  for (const values of [
    { origin_port: true },
    { origin_port: 65536 },
    { unknown: "x" },
  ])
    assert.throws(
      () => savedSelection("events", values),
      ConfigurationValidation,
    );
  assert.throws(
    () => savedSelection("alerts", { kind: "manual" }),
    ConfigurationValidation,
  );
});
test("saved names count normalized Unicode scalars and reject single-line boundary violations", () => {
  assert.equal(savedName("  Cafe\u0301  "), "Caf\u00e9");
  assert.equal(savedName("😀".repeat(64)), "😀".repeat(64));
  assert.equal(savedName("\uFEFFCafe\u0301\u00a0"), "\uFEFFCaf\u00e9");
  assert.equal(
    checkedSavedFilter(row({ name: "\uFEFFFictional view" }), actor, "events")
      .name,
    "\uFEFFFictional view",
  );
  for (const text of [
    "",
    " ",
    "😀".repeat(65),
    "x\u0085x",
    "x\u2028x",
    "x\u2029x",
    "\ud800",
  ])
    assert.throws(() => savedName(text), ConfigurationValidation);
});
for (const changes of [
  { owner_id: id },
  { tenant_id: actor.id },
  { name: " untrimmed " },
  { selection: { resource: "alerts", filters: {} } },
  { updated_at: "2026-11-13T00:00:00Z" },
])
  test("private saved read rejects mismatched scope, resource, name or provenance", () => {
    assert.throws(
      () =>
        checkedSavedFilter(
          row(changes as Partial<SavedFilter>),
          actor,
          "events",
        ),
      uncertain,
    );
  });
test("private list rejects duplicate IDs and duplicate names before exposing choices", () => {
  assert.deepEqual(
    checkedSavedPage({ items: [row()] }, actor, "events").items,
    [row()],
  );
  assert.throws(
    () => checkedSavedPage({ items: [row(), row()] }, actor, "events"),
    uncertain,
  );
  assert.throws(
    () =>
      checkedSavedPage({ items: [row(), row({ id: id })] }, actor, "events"),
    uncertain,
  );
});
test("create checks exact normalized predicate semantics including offset time and microseconds", async () => {
  const selection = savedSelection("events", {
    device_id: id.toUpperCase(),
    origin_ip: "2001:0db8::1",
    origin_port: 0,
    observed_from: "2026-11-14T05:30:00.123456+05:30",
  });
  const ack = row({
    selection: {
      resource: "events",
      filters: {
        device_id: id,
        origin_ip: "2001:db8::1",
        origin_port: 0,
        observed_from: "2026-11-14T00:00:00.123456Z",
      },
    },
  });
  const h = harness(async (op) => (op === create ? ack : { items: [ack] }));
  assert.deepEqual(
    await mutateSavedFilter(h.session, {
      action: "create",
      name: ack.name,
      selection,
    }),
    { items: [ack] },
  );
  assert.deepEqual(h.calls, [create, list]);
});
for (const field of ["name", "version", "owner", "predicate", "microsecond"])
  test(
    "schema-valid wrong create acknowledgement is uncertain and never repeated: " +
      field,
    async () => {
      const selection = savedSelection("events", {
        observed_from: "2026-11-14T00:00:00.123456Z",
      });
      const ack = row({ selection });
      if (field === "name") ack.name = "Other";
      if (field === "version") ack.version = 2;
      if (field === "owner") ack.owner_id = id;
      if (field === "predicate")
        ack.selection = { resource: "events", filters: { origin_port: 0 } };
      if (field === "microsecond")
        ack.selection = {
          resource: "events",
          filters: { observed_from: "2026-11-14T00:00:00.123457Z" },
        };
      const h = harness(async () => ack);
      await assert.rejects(
        mutateSavedFilter(h.session, {
          action: "create",
          name: "Fictional view",
          selection,
        }),
        uncertain,
      );
      assert.deepEqual(h.calls, [create]);
    },
  );
test("versioned replacement reads the selected snapshot then confirms the exact current record", async () => {
  const source = row(),
    ack = row({ name: "Reviewed", version: 2 });
  const h = harness(async (op) =>
    op === detail ? source : op === update ? ack : { items: [ack] },
  );
  assert.deepEqual(
    await mutateSavedFilter(h.session, {
      action: "update",
      source,
      name: ack.name,
      selection: ack.selection,
    }),
    { items: [ack] },
  );
  assert.deepEqual(h.calls, [detail, update, list]);
});
test("stale selection cannot apply or issue a replacement", async () => {
  const h = harness(async () => row({ version: 2 }));
  await assert.rejects(
    freshSavedFilter(h.session, row()),
    (error: unknown) =>
      error instanceof ApiFailure && error.code === "conflict",
  );
  await assert.rejects(
    mutateSavedFilter(h.session, {
      action: "update",
      source: row(),
      name: "Reviewed",
      selection: row().selection,
    }),
  );
  assert.deepEqual(h.calls, [detail, detail]);
});
test("maximum version permits exact no-op and deletion with matching readback", async () => {
  const source = row({ version: 2 ** 31 - 1 });
  const h = harness(async (op) =>
    op === detail || op === update
      ? source
      : op === remove
        ? {
            id: source.id,
            tenant_id: id,
            owner_id: actor.id,
            resource: "events",
            deleted_version: source.version,
          }
        : { items: h.calls.includes(remove) ? [] : [source] },
  );
  await mutateSavedFilter(h.session, {
    action: "update",
    source,
    name: source.name,
    selection: source.selection,
  });
  await mutateSavedFilter(h.session, { action: "delete", source });
  assert.deepEqual(h.calls, [detail, update, list, detail, remove, list]);
});
test("mismatched fresh list cannot confirm a successful create", async () => {
  const h = harness(async (op) => (op === create ? row() : { items: [] }));
  await assert.rejects(
    mutateSavedFilter(h.session, {
      action: "create",
      name: row().name,
      selection: row().selection,
    }),
    uncertain,
  );
  assert.deepEqual(h.calls, [create, list]);
});
test("network failures and authority changes are never automatically retried", async () => {
  const h = harness(async () => {
    throw new ApiFailure("network", "unknown");
  });
  await assert.rejects(
    mutateSavedFilter(h.session, {
      action: "create",
      name: row().name,
      selection: row().selection,
    }),
    uncertain,
  );
  assert.deepEqual(h.calls, [create]);
  const late = harness(async () => {
    late.change();
    return row();
  });
  await assert.rejects(
    mutateSavedFilter(late.session, {
      action: "create",
      name: row().name,
      selection: row().selection,
    }),
    uncertain,
  );
  assert.deepEqual(late.calls, [create]);
});
test("viewer event writes and cross-owner sources fail before mutation", async () => {
  const h = harness(async () => row());
  h.role("viewer");
  await assert.rejects(
    mutateSavedFilter(h.session, {
      action: "create",
      name: row().name,
      selection: row().selection,
    }),
  );
  assert.deepEqual(h.calls, []);
  h.role("admin");
  await assert.rejects(
    mutateSavedFilter(h.session, {
      action: "delete",
      source: row({ owner_id: id }),
    }),
  );
  assert.deepEqual(h.calls, []);
});

test("create accepts ordered timestamps from the API's two clock reads", async () => {
  const ack = row({ updated_at: "2026-11-14T00:00:00.123457Z" });
  const h = harness(async (op) => (op === create ? ack : { items: [ack] }));
  assert.deepEqual(
    await mutateSavedFilter(h.session, {
      action: "create",
      name: ack.name,
      selection: ack.selection,
    }),
    { items: [ack] },
  );
});

for (const at of [create, list])
  test(
    "session change during " + at + " cannot confirm a saved filter",
    async () => {
      const h = harness(async (op) => {
        if (op === at) h.change();
        return op === create ? row() : { items: [row()] };
      });
      await assert.rejects(
        mutateSavedFilter(h.session, {
          action: "create",
          name: row().name,
          selection: row().selection,
        }),
        uncertain,
      );
      assert.equal(h.calls.filter((op) => op === create).length, 1);
    },
  );
for (const invalid of ["version", "owner", "present"])
  test(
    "deletion needs an exact private receipt and fresh absence: " + invalid,
    async () => {
      const source = row();
      const h = harness(async (op) =>
        op === detail
          ? source
          : op === remove
            ? {
                id: source.id,
                tenant_id: id,
                owner_id: invalid === "owner" ? id : actor.id,
                resource: "events",
                deleted_version: invalid === "version" ? 2 : 1,
              }
            : { items: invalid === "present" ? [source] : [] },
      );
      await assert.rejects(
        mutateSavedFilter(h.session, { action: "delete", source }),
        uncertain,
      );
      assert.equal(h.calls.filter((op) => op === remove).length, 1);
    },
  );
test("an aborted operation cannot send a mutation", async () => {
  const h = harness(async () => row()),
    controller = new AbortController();
  controller.abort();
  await assert.rejects(
    mutateSavedFilter(
      h.session,
      { action: "create", name: row().name, selection: row().selection },
      controller.signal,
    ),
  );
  assert.deepEqual(h.calls, []);
});
test("viewer can save approved alert preferences without gaining event access", async () => {
  const ack = row({
    selection: { resource: "alerts", filters: { severity: "low" } },
  });
  const h = harness(async (op) => (op === create ? ack : { items: [ack] }));
  h.role("viewer");
  await mutateSavedFilter(h.session, {
    action: "create",
    name: ack.name,
    selection: ack.selection,
  });
  assert.deepEqual(h.calls, [create, list]);
});
test("a true change at the maximum version cannot issue a write", async () => {
  const source = row({ version: 2 ** 31 - 1 });
  const h = harness(async () => source);
  await assert.rejects(
    mutateSavedFilter(h.session, {
      action: "update",
      source,
      name: "Changed",
      selection: source.selection,
    }),
    ConfigurationValidation,
  );
  assert.deepEqual(h.calls, [detail]);
});

const approval: PersonalApproval = {
  id: filterId,
  tenant_id: actor.tenant_id,
  owner_id: actor.id,
  policy_version: 1,
  retention_days: 1,
  includes_events: true,
  cutoff: "2026-11-14T00:00:00.123456Z",
  eligible: 2,
};
const receipt: PersonalReceipt = {
  id: approval.id,
  tenant_id: approval.tenant_id,
  owner_id: approval.owner_id,
  policy_version: approval.policy_version,
  retention_days: approval.retention_days,
  includes_events: approval.includes_events,
  cutoff_at: approval.cutoff,
  executed_at: "2026-11-15T00:00:00.123456Z",
  filters_removed: 2,
};

test("a personal retention read rejects a mismatched owner or policy revision", async () => {
  for (const changed of [{ owner_id: id }, { policy_version: 2 }]) {
    const api = harness(async (op) =>
      op.endsWith("_preview_get")
        ? {
            tenant_id: actor.tenant_id,
            owner_id: actor.id,
            policy_version: 1,
            cutoff_at: approval.cutoff,
            eligible_in_next_batch: 2,
            more_eligible: false,
            ...changed,
          }
        : {
            tenant_id: actor.tenant_id,
            owner_id: actor.id,
            version: 1,
            retention_days: 1,
            approved_at: "2026-11-14T12:00:00Z",
          },
    );
    await assert.rejects(
      readPersonalRetention(api.session, api.session.getSnapshot()),
      uncertain,
    );
    assert.equal(api.calls.length, 2);
  }
});

test("an approval captured before an authority change issues no mutation", async () => {
  const api = harness(async () => receipt);
  const captured = api.session.getSnapshot();
  api.role("viewer");
  await assert.rejects(
    sendPersonalApproval(api.session, captured, approval),
    (error: unknown) =>
      error instanceof ApiFailure && error.outcome === "not_sent",
  );
  assert.equal(api.calls.length, 0);
});

test("a cleanup receipt must match the approved owner, period, role and microsecond cutoff", async () => {
  for (const changed of [
    { owner_id: id },
    { policy_version: 2 },
    { retention_days: 2 },
    { includes_events: false },
    {
      cutoff_at: "2026-11-14T00:00:00.123455Z",
      executed_at: "2026-11-15T00:00:00.123455Z",
    },
  ]) {
    const api = harness(async () => ({ ...receipt, ...changed }));
    await assert.rejects(
      sendPersonalApproval(api.session, api.session.getSnapshot(), approval),
      uncertain,
    );
    assert.equal(api.calls.length, 1);
  }
  const valid = harness(async () => receipt);
  assert.deepEqual(
    await sendPersonalApproval(
      valid.session,
      valid.session.getSnapshot(),
      approval,
    ),
    receipt,
  );
});
