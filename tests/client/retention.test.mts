import assert from "node:assert/strict";
import test from "node:test";
import { ApiFailure } from "../../apps/web/src/lib/api/client.ts";
import type { SessionController } from "../../apps/web/src/lib/session.ts";
import {
  checkedEligibility,
  checkedPage,
  checkedRun,
  checkedPolicy,
  checkedBatchPreview,
  checkedBatchRun,
  sendBatchCleanup,
  type BatchCleanupIntent,
  type BatchPreview,
  type BatchRun,
  policyIntent,
  sendRetentionIntent,
  type Eligibility,
  type Policy,
  type Run,
} from "../../apps/web/src/components/retention-intent.ts";
import { id } from "./fixtures.mts";

const actor = "385ee757-3205-499e-aac3-01ddaf4d5f0b";
const source = "385ee757-3205-499e-aac3-01ddaf4d5f0c";
const completion = "385ee757-3205-499e-aac3-01ddaf4d5f0d";
const identifier = "385ee757-3205-499e-aac3-01ddaf4d5f0e";
const ready = "2026-11-10T00:00:00.123456Z";
const deadline = "2026-11-11T00:00:00.123456Z";
const policy: Policy = {
  tenant_id: id,
  version: 0,
  completed_source_days: null,
  expired_session_days: null,
  revoked_credential_days: null,
  heartbeat_diagnostics_days: null,
  closed_investigation_days: null,
  approved_at: null,
  approved_by: null,
  rationale: null,
};
const eligibility: Eligibility = {
  tenant_id: id,
  source_session_id: source,
  completion_id: completion,
  policy_version: 1,
  reason: "eligible",
  source_ready_at: ready,
  eligible_after: deadline,
};
const approved: Run = {
  tenant_id: id,
  id: identifier,
  version: "1",
  source_session_id: source,
  completion_id: completion,
  policy_version: 1,
  retention_days: 1,
  approved_by: actor,
  fenced_at: deadline,
  source_ready_at: ready,
  eligible_after: deadline,
  finished_at: null,
  available_at: deadline,
  phase: 0,
  state: "pending",
  attempts: 0,
  error_code: null,
  counts: {
    anchors_removed: "0",
    evaluations_removed: "0",
    tasks_removed: "0",
    results_removed: "0",
    admissions_removed: "0",
    candidates_removed: "0",
    jobs_removed: "0",
    batches_removed: "0",
    events_removed: "0",
  },
};
const unconfirmed = (error: unknown) =>
  error instanceof ApiFailure && error.outcome === "unknown";

function harness(result: Policy | Run | BatchRun, role = "admin") {
  const calls: unknown[] = [];
  const session = {
    getSnapshot: () => ({
      status: "ready",
      epoch: 5,
      user: { id: actor, tenant_id: id, role },
    }),
    request: async (_operation: string, args: unknown) => {
      calls.push(args);
      return result;
    },
  } as unknown as SessionController;
  return { session, calls };
}

test("policy review rejects nondecimal periods and no-op or unreadable changes", () => {
  for (const days of ["0", "3651", "1e2", "2.5", "1 0", ""]) {
    assert.throws(() =>
      policyIntent(policy, true, days, "Fictional reviewed policy"),
    );
  }
  assert.throws(() =>
    policyIntent(policy, false, "", "Fictional reviewed policy"),
  );
  assert.throws(() =>
    policyIntent(policy, true, "1", "Fictional\u0085reviewed"),
  );
  const draft = policyIntent(
    policy,
    true,
    " 1 ",
    " Fictional reviewed policy ",
  );
  assert.equal(draft.kind, "policy");
  assert.equal(draft.days, 1);
  assert.equal(draft.rationale, "Fictional reviewed policy");
});

test("policy writes bind exact approval and deny missing administrator authority", async () => {
  const intent = policyIntent(policy, true, "1", "Fictional reviewed policy");
  const outcome = {
    ...policy,
    version: 1,
    completed_source_days: 1,
    approved_at: deadline,
    approved_by: actor,
    rationale: "Fictional reviewed policy",
  };
  const accepted = harness(outcome);
  assert.deepEqual(await sendRetentionIntent(accepted.session, intent), {
    kind: "policy",
    policy: outcome,
  });
  assert.deepEqual(accepted.calls, [
    {
      body: {
        version: 0,
        completed_source_days: 1,
        rationale: outcome.rationale,
      },
    },
  ]);
  const viewer = harness(outcome, "viewer");
  await assert.rejects(sendRetentionIntent(viewer.session, intent), {
    code: "forbidden",
  });
  assert.equal(viewer.calls.length, 0);
  const unexpected = harness({ ...outcome, approved_by: identifier });
  await assert.rejects(
    sendRetentionIntent(unexpected.session, intent),
    unconfirmed,
  );
  assert.equal(unexpected.calls.length, 1);
});

test("foreign candidate pages, wrong cursors, and a different selected source fail closed", () => {
  const item = {
    source_session_id: source,
    fixture_id: "metadata-v1-normal",
    completed_at: ready,
    run_id: null,
  };
  assert.throws(
    () =>
      checkedPage(
        { tenant_id: actor, items: [item], next_after: null },
        id,
        "",
        1,
      ),
    unconfirmed,
  );
  assert.throws(
    () =>
      checkedPage(
        { tenant_id: id, items: [item], next_after: source },
        id,
        source,
        1,
      ),
    unconfirmed,
  );
  assert.throws(
    () =>
      checkedPage(
        { tenant_id: id, items: [item], next_after: completion },
        id,
        "",
        1,
      ),
    unconfirmed,
  );
  assert.throws(
    () => checkedEligibility(eligibility, id, identifier),
    unconfirmed,
  );
  assert.throws(
    () =>
      checkedEligibility({ ...eligibility, completion_id: null }, id, source),
    unconfirmed,
  );
});

test("source approval never accepts a different or pre-progressed run", async () => {
  const intent = {
    kind: "start" as const,
    source: eligibility,
    days: 1,
    id: identifier,
  };
  const valid = harness(approved);
  await sendRetentionIntent(valid.session, intent);
  assert.deepEqual(valid.calls, [
    {
      body: {
        operation_id: identifier,
        policy_version: 1,
        source_session_id: source,
      },
    },
  ]);
  for (const response of [
    { ...approved, id: source },
    { ...approved, tenant_id: completion },
    { ...approved, version: "3", phase: 1 },
    { ...approved, eligible_after: ready },
  ]) {
    const h = harness(response);
    await assert.rejects(sendRetentionIntent(h.session, intent), unconfirmed);
    assert.equal(h.calls.length, 1);
  }
});

test("retry preserves integer precision, phase, fence and observed counts", async () => {
  const previous: Run = {
    ...approved,
    version: "9007199254740995",
    state: "failed",
    phase: 8,
    attempts: 10,
    error_code: "evaluation_failed",
    counts: { ...approved.counts, tasks_removed: "9007199254740996" },
  };
  const result: Run = {
    ...previous,
    version: "9007199254740996",
    state: "pending",
    attempts: 0,
    error_code: null,
  };
  const h = harness(result);
  await sendRetentionIntent(h.session, { kind: "retry", source: previous });
  assert.deepEqual(h.calls, [
    {
      path: { run_id: identifier },
      body: { expected_version: previous.version },
    },
  ]);
  const wrong = harness({
    ...result,
    counts: { ...result.counts, tasks_removed: "0" },
  });
  await assert.rejects(
    sendRetentionIntent(wrong.session, { kind: "retry", source: previous }),
    unconfirmed,
  );
  assert.throws(
    () =>
      checkedRun({ ...result, version: "9223372036854775808" }, id, {
        id: identifier,
        source_session_id: source,
      }),
    unconfirmed,
  );
});

test("session policy updates preserve the other duration and bind acknowledgement", async () => {
  const current = {
    ...policy,
    version: 3,
    completed_source_days: 30,
    closed_investigation_days: 60,
    approved_at: ready,
    approved_by: actor,
    rationale: "Fictional existing policy",
  };
  const intent = policyIntent(
    current,
    true,
    "7",
    "Fictional browser session policy",
    "expired_session_days",
  );
  const reply: Policy = {
    ...current,
    version: 4,
    expired_session_days: 7,
    rationale: "Fictional browser session policy",
  };
  const accepted = harness(reply);
  await sendRetentionIntent(accepted.session, intent);
  assert.deepEqual(accepted.calls, [
    {
      body: { version: 3, expired_session_days: 7, rationale: reply.rationale },
    },
  ]);
  await assert.rejects(
    sendRetentionIntent(
      harness({ ...reply, completed_source_days: null }).session,
      intent,
    ),
    unconfirmed,
  );
  await assert.rejects(
    sendRetentionIntent(
      harness({ ...reply, revoked_credential_days: 10 }).session,
      intent,
    ),
    unconfirmed,
  );
  await assert.rejects(
    sendRetentionIntent(
      harness({ ...reply, closed_investigation_days: null }).session,
      intent,
    ),
    unconfirmed,
  );
  assert.throws(
    () => checkedPolicy({ ...policy, closed_investigation_days: 60 }, id),
    unconfirmed,
  );
  assert.throws(
    () => checkedPolicy({ ...policy, expired_session_days: 1 }, id),
    unconfirmed,
  );
});

test("session cleanup uses one reference and rejects inconsistent receipts and previews", async () => {
  const preview: BatchPreview = {
    tenant_id: id,
    policy_version: 2,
    cutoff_at: ready,
    eligible_in_next_batch: 100,
    more_eligible: true,
  };
  const intent: BatchCleanupIntent = {
    kind: "session",
    source: checkedBatchPreview(preview, id),
    reference: {
      id: identifier,
      approved_by: actor,
      policy_version: 2,
      retention_days: 1,
      preview_cutoff_at: ready,
    },
  };
  const reply: BatchRun = {
    tenant_id: id,
    id: identifier,
    approved_by: actor,
    policy_version: 2,
    retention_days: 1,
    cutoff_at: ready,
    executed_at: deadline,
    sessions_removed: 100,
  };
  const { sessions_removed, ...facts } = reply;
  const credentialReply = { ...facts, proofs_erased: sessions_removed };
  const credentialIntent = { ...intent, kind: "credential" } as const;
  assert.deepEqual(
    await sendBatchCleanup(harness(credentialReply).session, credentialIntent),
    credentialReply,
  );
  await assert.rejects(
    sendBatchCleanup(harness(reply).session, credentialIntent),
    unconfirmed,
  );
  const heartbeatReply = { ...facts, diagnostics_erased: sessions_removed };
  const heartbeatIntent = { ...intent, kind: "heartbeat" } as const;
  assert.deepEqual(
    await sendBatchCleanup(harness(heartbeatReply).session, heartbeatIntent),
    heartbeatReply,
  );
  await assert.rejects(
    sendBatchCleanup(harness(credentialReply).session, heartbeatIntent),
    unconfirmed,
  );
  await assert.rejects(
    sendBatchCleanup(harness(heartbeatReply).session, intent),
    unconfirmed,
  );
  const accepted = harness(reply);
  assert.deepEqual(await sendBatchCleanup(accepted.session, intent), reply);
  assert.deepEqual(accepted.calls, [
    { body: { operation_id: identifier, policy_version: 2 } },
  ]);
  for (const change of [
    { tenant_id: actor },
    { id: actor },
    { approved_by: identifier },
    { policy_version: 3 },
    { retention_days: 2 },
    { executed_at: ready },
    { executed_at: "2026-11-11T00:00:00.123455Z" },
    {
      cutoff_at: "2026-11-10T00:00:00.123455Z",
      executed_at: "2026-11-11T00:00:00.123455Z",
    },
    { cutoff_at: "2026-11-09T00:00:00Z", executed_at: ready },
  ]) {
    assert.throws(
      () =>
        checkedBatchRun(
          { ...reply, ...change },
          id,
          intent.kind,
          intent.reference,
        ),
      unconfirmed,
    );
  }
  assert.throws(
    () => checkedBatchPreview({ ...preview, cutoff_at: null }, id),
    unconfirmed,
  );
  assert.throws(
    () => checkedBatchPreview({ ...preview, eligible_in_next_batch: 99 }, id),
    unconfirmed,
  );
  await assert.rejects(
    sendBatchCleanup(harness(reply, "viewer").session, intent),
    {
      code: "forbidden",
    },
  );
});
