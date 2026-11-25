import assert from "node:assert/strict";
import test from "node:test";
import { ApiFailure } from "../../apps/web/src/lib/api/client.ts";
import type { SessionController } from "../../apps/web/src/lib/session.ts";
import {
  checkedEligibility,
  checkedPage,
  checkedRun,
  checkedPolicy,
  checkedPositiveEvidence,
  checkedPositiveExpiryReceipt,
  sendPositiveExpiry,
  type PositiveExpiryIntent,
  type PositiveExpiryReceipt,
  checkedBatchPreview,
  checkedBatchRun,
  sendBatchCleanup,
  type BatchCleanupIntent,
  type BatchPreview,
  type BatchRun,
  policyIntent,
  sendRetentionIntent,
  type Eligibility,
  type PositiveEvidence,
  type Policy,
  type Run,
} from "../../apps/web/src/components/retention-intent.ts";
import {
  checkedReview,
  checkedReceipt,
  matchesApproval,
  type Review,
  type Approval,
  type Receipt,
} from "../../apps/web/src/components/investigation-retirement-intent.ts";
import {
  checkedConfigurationApproval,
  checkedConfigurationReview,
  sendConfigurationApproval,
  type ConfigurationApproval,
  type ConfigurationReview,
} from "../../apps/web/src/components/configuration-retention-intent.ts";
import {
  checkedIdentityReview,
  checkedIdentityReceipt,
  sendIdentityApproval,
  type IdentityReview,
  type IdentityReceipt,
} from "../../apps/web/src/components/identity-retention-intent.ts";
import {
  checkedIdentityErasurePlan,
  type IdentityErasurePlan,
} from "../../apps/web/src/components/identity-erasure-intent.ts";
import {
  sendDeviceErasure,
  checkedDeviceErasureReceipt,
  checkedRetainedDevice,
  type ArchivedDeviceHeader,
  type DeviceErasureIntent,
  type DeviceErasureReceipt,
} from "../../apps/web/src/components/device-erasure-intent.ts";
import { id } from "./fixtures.mts";
import {
  type ConfigurationErasurePlan,
  type ConfigurationErasureReceipt,
  checkedErasurePlan,
  checkedErasureReceipt,
  sendConfigurationErasure,
} from "../../apps/web/src/components/configuration-erasure-intent.ts";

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
  positive_evidence_days: null,
  configuration_revision_days: null,
  archived_device_days: null,
  completed_source_identity_days: null,
  dns_observation_days: null,
  passive_identity_days: null,
  external_import_days: null,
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
  positive_expiry_id: null,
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

function harness(
  result:
    | Policy
    | Run
    | BatchRun
    | PositiveExpiryReceipt
    | ConfigurationApproval
    | IdentityReceipt
    | DeviceErasureReceipt
    | ConfigurationErasureReceipt,
  role = "admin",
) {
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

test("investigation policy edits preserve each independently approved period", async () => {
  const base = {
    ...policy,
    version: 1,
    completed_source_days: 21,
    expired_session_days: 7,
    heartbeat_diagnostics_days: 9,
    revoked_credential_days: 4,
    approved_at: ready,
    approved_by: actor,
    rationale: "Fictional prior policy",
  };
  const rationale = "Review synthetic investigation retention";
  const intent = policyIntent(
    base,
    true,
    "2",
    rationale,
    "closed_investigation_days",
  );
  const updated = {
    ...base,
    closed_investigation_days: 2,
    version: 2,
    approved_at: deadline,
    rationale,
  };
  const good = harness(updated);
  assert.deepEqual(await sendRetentionIntent(good.session, intent), {
    kind: "policy",
    policy: updated,
  });
  assert.deepEqual(good.calls, [
    { body: { version: 1, closed_investigation_days: 2, rationale } },
  ]);
  await assert.rejects(
    sendRetentionIntent(
      harness({ ...updated, expired_session_days: 8 }).session,
      intent,
    ),
    unconfirmed,
  );
});

const target = { kind: "manual", id: source } as const;
const review: Review = {
  tenant_id: id,
  kind: target.kind,
  incident_id: target.id,
  policy_version: 1,
  investigation_version: 4,
  hold_version: 2,
  retention_days: 1,
  closed_at: ready,
  retention_age_basis_at: ready,
  cutoff_at: ready,
  timing: "age_reached",
};
const approval: Approval = {
  days: 1,
  actor,
  body: {
    operation_id: identifier,
    confirm_content_retirement: true,
    investigation_version: 4,
    hold_version: 2,
    policy_version: 1,
    age_basis_at: ready,
  },
};
const retirement: Receipt = {
  tenant_id: id,
  kind: target.kind,
  incident_id: target.id,
  operation_id: identifier,
  policy_version: 1,
  investigation_version: 4,
  hold_version: 2,
  retention_days: 1,
  approved_by: actor,
  age_basis_at: ready,
  retired_at: deadline,
};

test("investigation eligibility binds the typed tenant target, hold and exact source clock", () => {
  for (const change of [
    {},
    { timing: "held", hold_version: 3, retention_age_basis_at: null },
    { timing: "policy_disabled", retention_days: null, cutoff_at: null },
    { timing: "closure_unverified", retention_age_basis_at: null },
    { timing: "not_resolved", retention_age_basis_at: null, closed_at: null },
    { timing: "age_not_reached", cutoff_at: "2026-11-10T00:00:00.123455Z" },
  ] satisfies Partial<Review>[]) {
    const value = { ...review, ...change };
    assert.equal(checkedReview(value, id, target), value);
  }
  for (const change of [
    { tenant_id: actor },
    { kind: "sensor" },
    { incident_id: completion },
    { policy_version: 0 },
    { hold_version: 1 },
    { timing: "age_not_reached" },
    { retention_days: null },
    { retention_age_basis_at: "2026-11-10T00:00:00.123455Z" },
    { cutoff_at: "2026-11-10T00:00:00.123455Z" },
  ] satisfies Partial<Review>[]) {
    assert.throws(
      () => checkedReview({ ...review, ...change }, id, target),
      unconfirmed,
    );
  }
  assert.equal(
    matchesApproval(
      { ...review, retention_age_basis_at: "2026-11-10T01:00:00.123456+01:00" },
      approval,
    ),
    true,
  );
  for (const change of [
    { timing: "held" },
    { retention_days: 2 },
    { hold_version: 4 },
    { policy_version: 2 },
    { investigation_version: 5 },
    { retention_age_basis_at: "2026-11-10T00:00:00.123457Z" },
  ] satisfies Partial<Review>[]) {
    assert.equal(matchesApproval({ ...review, ...change }, approval), false);
  }
});

test("a retirement receipt must match the approval and a fully elapsed retention period", () => {
  assert.equal(
    checkedReceipt(retirement, id, target, identifier, approval),
    retirement,
  );
  for (const change of [
    { tenant_id: actor },
    { kind: "network" },
    { incident_id: completion },
    { approved_by: completion },
    { operation_id: completion },
    { policy_version: 2 },
    { investigation_version: 5 },
    { hold_version: 4 },
    { retention_days: 2 },
    { age_basis_at: "2026-11-10T00:00:00.123455Z" },
  ] satisfies Partial<Receipt>[]) {
    assert.throws(
      () =>
        checkedReceipt(
          { ...retirement, ...change },
          id,
          target,
          identifier,
          approval,
        ),
      unconfirmed,
    );
  }
  for (const change of [
    { hold_version: 1 },
    { retired_at: "2026-11-11T00:00:00.123455Z" },
  ]) {
    assert.throws(
      () =>
        checkedReceipt({ ...retirement, ...change }, id, target, identifier),
      unconfirmed,
    );
  }
});

test("positive evidence review is bound to the selected source and its tenant", () => {
  const view: PositiveEvidence = {
    tenant_id: id,
    source_session_id: source,
    source_count: 2,
    alert_count: 2,
    network_investigation_count: 1,
    unretired_network_count: 1,
    attached_manual_count: 1,
    held_network_count: 0,
    held_manual_count: 1,
    unfinalized_source_count: 1,
    timing: {
      status: "held",
      policy_version: 1,
      retention_days: 1,
      age_basis_at: null,
      eligible_at: null,
      component_sha256: null,
    },
  };
  assert.strictEqual(checkedPositiveEvidence(view, id, source), view);
  const elapsed: PositiveEvidence = {
    ...view,
    unretired_network_count: 0,
    attached_manual_count: 0,
    held_manual_count: 0,
    unfinalized_source_count: 0,
    timing: {
      ...view.timing,
      status: "age_reached",
      age_basis_at: ready,
      eligible_at: deadline,
      component_sha256: "a".repeat(64),
    },
  };
  assert.strictEqual(checkedPositiveEvidence(elapsed, id, source), elapsed);
  const mismatch: PositiveEvidence[] = [
    { ...elapsed, timing: { ...elapsed.timing, component_sha256: null } },
    { ...view, timing: { ...view.timing, component_sha256: "b".repeat(64) } },
    {
      ...view,
      timing: {
        ...view.timing,
        status: "age_reached",
        age_basis_at: ready,
        eligible_at: deadline,
      },
    },
    { ...view, timing: { ...view.timing, age_basis_at: ready } },
    { ...view, tenant_id: identifier },
    { ...view, source_session_id: identifier },
    { ...view, unfinalized_source_count: 3 },
    { ...view, held_manual_count: 2 },
    { ...view, alert_count: 0 },
  ];
  for (const data of mismatch)
    assert.throws(
      () => checkedPositiveEvidence(data, id, source),
      (error: unknown) =>
        error instanceof ApiFailure && error.code === "invalid_response",
    );
});

test("positive expiry binds consent and receipt to the original review and actor", async () => {
  const digest = "a".repeat(64);
  const review: PositiveEvidence = {
    tenant_id: id,
    source_session_id: source,
    source_count: 2,
    alert_count: 2,
    network_investigation_count: 1,
    unretired_network_count: 0,
    attached_manual_count: 0,
    held_network_count: 0,
    held_manual_count: 0,
    unfinalized_source_count: 0,
    timing: {
      status: "age_reached",
      policy_version: 2,
      retention_days: 1,
      age_basis_at: ready,
      eligible_at: deadline,
      component_sha256: digest,
    },
  };
  const attempt: PositiveExpiryIntent = {
    source: review,
    operationId: identifier,
    actor,
  };
  const receipt: PositiveExpiryReceipt = {
    tenant_id: id,
    id: identifier,
    review_source_id: source,
    policy_version: 2,
    retention_days: 1,
    approved_by: actor,
    component_sha256: digest,
    age_basis_at: ready,
    eligible_at: deadline,
    approved_at: deadline,
    source_count: 2,
    case_count: 1,
    alert_count: 2,
  };
  const { session, calls } = harness(receipt);
  for (const stale of [
    {
      ...review,
      timing: { ...review.timing, component_sha256: "b".repeat(64) },
    },
    { ...review, source_session_id: identifier },
    { ...review, alert_count: 3 },
    undefined,
  ]) {
    await assert.rejects(
      sendPositiveExpiry(session, attempt, stale),
      (error: unknown) =>
        error instanceof ApiFailure &&
        error.code === "conflict" &&
        error.outcome === "not_sent",
    );
  }
  const viewer = harness(receipt, "viewer");
  await assert.rejects(
    sendPositiveExpiry(viewer.session, attempt, review),
    (error: unknown) =>
      error instanceof ApiFailure && error.code === "forbidden",
  );
  assert.deepEqual(viewer.calls, []);
  assert.deepEqual(calls, []);
  assert.strictEqual(
    await sendPositiveExpiry(session, attempt, review),
    receipt,
  );
  assert.deepEqual(calls, [
    {
      path: { source_id: source },
      body: {
        confirm_expiry: true,
        operation_id: identifier,
        policy_version: 2,
        component_sha256: digest,
      },
    },
  ]);

  for (const changed of [
    { ...receipt, id: completion },
    { ...receipt, tenant_id: completion },
    { ...receipt, review_source_id: completion },
    { ...receipt, approved_by: completion },
    { ...receipt, source_count: 3 },
    { ...receipt, case_count: 2 },
    { ...receipt, component_sha256: "b".repeat(64) },
    { ...receipt, eligible_at: "2026-11-11T00:00:00.123455Z" },
    { ...receipt, approved_at: "2026-11-11T00:00:00.123455Z" },
  ]) {
    assert.throws(
      () => checkedPositiveExpiryReceipt(changed, id, identifier, attempt),
      unconfirmed,
    );
  }
  assert.strictEqual(
    checkedPositiveExpiryReceipt(receipt, id, identifier),
    receipt,
  );
  assert.throws(
    () =>
      checkedEligibility(
        { ...eligibility, positive_expiry_id: identifier },
        id,
        source,
      ),
    unconfirmed,
  );
  const expired: Eligibility = {
    ...eligibility,
    reason: "already_expired",
    positive_expiry_id: identifier,
  };
  assert.strictEqual(checkedEligibility(expired, id, source), expired);
});

test("positive evidence policy requires its own approved value and exact readback", async () => {
  const rationale = "Reviewed synthetic evidence policy";
  const current: Policy = {
    ...policy,
    version: 1,
    completed_source_days: 30,
    approved_at: ready,
    approved_by: actor,
    rationale,
  };
  const intent = policyIntent(
    current,
    true,
    "10",
    rationale,
    "positive_evidence_days",
  );
  const reply = { ...current, version: 2, positive_evidence_days: 10 };
  const accepted = harness(reply);
  await sendRetentionIntent(accepted.session, intent);
  assert.deepEqual(accepted.calls, [
    { body: { version: 1, positive_evidence_days: 10, rationale } },
  ]);
  for (const changed of [
    { ...reply, positive_evidence_days: null },
    { ...reply, completed_source_days: 10 },
    { ...reply, configuration_revision_days: 10 },
  ]) {
    await assert.rejects(
      sendRetentionIntent(harness(changed).session, intent),
      unconfirmed,
    );
  }
  assert.throws(
    () => checkedPolicy({ ...policy, positive_evidence_days: 10 }, id),
    unconfirmed,
  );
  assert.throws(
    () => checkedPolicy({ ...policy, configuration_revision_days: 10 }, id),
    unconfirmed,
  );
});

const configScope = {
  kind: "mapping",
  revisionId: source,
  parentId: completion,
  deviceId: identifier,
  segmentId: id,
  version: 1,
} as const;
const configReview: ConfigurationReview = {
  tenant_id: id,
  kind: configScope.kind,
  revision_id: configScope.revisionId,
  parent_id: configScope.parentId,
  device_id: configScope.deviceId,
  capture_segment_id: configScope.segmentId,
  version: configScope.version,
  published_version: 2,
  state: "active",
  recorded_at: ready,
  selection_window: null,
  selected_now: false,
  has_retained_events: false,
  has_identity_candidates: false,
  has_truncated_candidate_evidence: false,
  has_overlapping_source: false,
  overlapping_reviewed_fixtures: 0,
  timing: {
    status: "age_reached",
    policy_version: 2,
    retention_days: 1,
    age_basis_at: ready,
    review_after: deadline,
    review_sha256: "f".repeat(64),
  },
  matching_approval_id: null,
  latest_approval_id: null,
};
const configReceipt: ConfigurationApproval = {
  tenant_id: id,
  id: identifier,
  kind: configScope.kind,
  revision_id: configScope.revisionId,
  parent_id: configScope.parentId,
  approved_by: actor,
  published_version: 2,
  policy_version: 2,
  retention_days: 1,
  age_basis_at: ready,
  review_after: deadline,
  review_sha256: "f".repeat(64),
  approved_at: deadline,
};

test("configuration approval checks the exact prepared review and submits closed consent", async () => {
  const intent = {
    source: checkedConfigurationReview(configReview, id, configScope),
    actor,
    operationId: identifier,
  };
  const setup = harness(configReceipt);
  assert.equal(
    await sendConfigurationApproval(setup.session, intent, configReview),
    configReceipt,
  );
  assert.deepEqual(setup.calls, [
    {
      path: { kind: "mapping", revision_id: source },
      body: {
        confirm_approval: true,
        operation_id: identifier,
        policy_version: 2,
        review_sha256: "f".repeat(64),
      },
    },
  ]);
  const denied = (error: unknown) =>
    error instanceof ApiFailure && error.outcome === "not_sent";
  for (const current of [
    undefined,
    { ...configReview, capture_segment_id: source },
    { ...configReview, has_identity_candidates: true },
    { ...configReview, matching_approval_id: identifier },
    { ...configReview, timing: { ...configReview.timing, policy_version: 3 } },
  ]) {
    const stale = harness(configReceipt);
    await assert.rejects(
      sendConfigurationApproval(stale.session, intent, current),
      denied,
    );
    assert.equal(stale.calls.length, 0);
  }
  const viewer = harness(configReceipt, "viewer");
  await assert.rejects(
    sendConfigurationApproval(viewer.session, intent, configReview),
    denied,
  );
  assert.equal(viewer.calls.length, 0);
});

test("configuration approval readback rejects other scope, approver, review or timing", () => {
  assert.equal(
    checkedConfigurationApproval(
      configReceipt,
      id,
      configScope,
      identifier,
      configReview,
      actor,
    ),
    configReceipt,
  );
  for (const invalid of [
    { ...configReceipt, tenant_id: source },
    { ...configReceipt, parent_id: source },
    { ...configReceipt, revision_id: completion },
    { ...configReceipt, approved_by: completion },
    { ...configReceipt, review_sha256: "a".repeat(64) },
    { ...configReceipt, approved_at: "2026-11-11T00:00:00.123455Z" },
  ])
    assert.throws(
      () =>
        checkedConfigurationApproval(
          invalid,
          id,
          configScope,
          identifier,
          configReview,
          actor,
        ),
      unconfirmed,
    );
  assert.throws(
    () =>
      checkedConfigurationReview(
        { ...configReview, matching_approval_id: identifier },
        id,
        configScope,
      ),
    unconfirmed,
  );
});

const reviewedRemoval = {
  ...configReview,
  matching_approval_id: configReceipt.id,
  latest_approval_id: configReceipt.id,
};
const erasurePlan: ConfigurationErasurePlan = {
  approval_id: configReceipt.id,
  tenant_id: id,
  kind: "mapping",
  parent_id: completion,
  revision_id: source,
  revision_version: 1,
  policy_version: 2,
  selection_window: null,
  peer_rows: 0,
  service_rows: 0,
  plan_sha256: "d".repeat(64),
  execution_available: true,
};
const erasureOperation = "385ee757-3205-499e-aac3-01ddaf4d5f12";
const erasureReceipt: ConfigurationErasureReceipt = {
  id: erasureOperation,
  approval_id: configReceipt.id,
  tenant_id: id,
  kind: "mapping",
  parent_id: completion,
  revision_id: source,
  revision_version: 1,
  actor_id: actor,
  erased_at: deadline,
  plan_sha256: erasurePlan.plan_sha256,
  selection_window: null,
  removed_peer_rows: 0,
  removed_service_rows: 0,
};
const erasureIntent = {
  actor,
  operationId: erasureOperation,
  plan: erasurePlan,
  approvedAt: configReceipt.approved_at,
};

test("configuration erasure sends exact closed consent only for the available current plan", async () => {
  assert.equal(
    checkedErasurePlan(
      erasurePlan,
      id,
      configScope,
      configReceipt,
      reviewedRemoval,
    ),
    erasurePlan,
  );
  const committed = harness(erasureReceipt);
  assert.equal(
    await sendConfigurationErasure(
      committed.session,
      configScope,
      erasureIntent,
      erasurePlan,
    ),
    erasureReceipt,
  );
  assert.deepEqual(committed.calls, [
    {
      path: { operation_id: configReceipt.id },
      body: {
        operation_id: erasureOperation,
        confirm_erasure: true,
        plan_sha256: erasurePlan.plan_sha256,
      },
    },
  ]);
  for (const changed of [
    undefined,
    { ...erasurePlan, execution_available: false },
    { ...erasurePlan, parent_id: identifier },
    { ...erasurePlan, plan_sha256: "e".repeat(64) },
  ]) {
    const unavailable = harness(erasureReceipt);
    await assert.rejects(
      sendConfigurationErasure(
        unavailable.session,
        configScope,
        erasureIntent,
        changed,
      ),
      (error) => error instanceof ApiFailure && error.outcome === "not_sent",
    );
    assert.equal(unavailable.calls.length, 0);
  }
});

test("erasure plan and receipt refuse unrelated scope, operation and selection window", () => {
  assert.throws(
    () =>
      checkedErasurePlan(
        { ...erasurePlan, selection_window: { start: ready, until: deadline } },
        id,
        configScope,
        configReceipt,
        reviewedRemoval,
      ),
    unconfirmed,
  );
  assert.equal(
    checkedErasureReceipt(
      erasureReceipt,
      id,
      configScope,
      erasureOperation,
      erasureIntent,
    ),
    erasureReceipt,
  );
  for (const changed of [
    { ...erasureReceipt, tenant_id: source },
    { ...erasureReceipt, id: identifier },
    { ...erasureReceipt, removed_peer_rows: 1 },
    { ...erasureReceipt, actor_id: identifier },
    { ...erasureReceipt, erased_at: "2026-11-11T00:00:00.123455Z" },
  ]) {
    assert.throws(
      () =>
        checkedErasureReceipt(
          changed,
          id,
          configScope,
          erasureOperation,
          erasureIntent,
        ),
      unconfirmed,
    );
  }
});

const identityReview: IdentityReview = {
  tenant_id: id,
  identity_id: source,
  kind: "device",
  state: "archived",
  retained_dependencies: ["audit_history"],
  timing: {
    status: "age_reached",
    policy_version: 2,
    retention_days: 1,
    age_basis_at: ready,
    review_after: deadline,
  },
  binding: { status: "bound", review_sha256: "e".repeat(64) },
  approval: { status: "ready", latest_id: null, matching_id: null },
};
const identityScope = { kind: "device", identityId: source } as const;
const identityReceipt: IdentityReceipt = {
  tenant_id: id,
  identity_id: source,
  kind: "device",
  id: identifier,
  policy_version: 2,
  retention_days: 1,
  approved_at: deadline,
  approved_by: actor,
  age_basis_at: ready,
  review_after: deadline,
  review_sha256: "e".repeat(64),
};

test("identity discovery requires coherent timing, scope and receipt references", () => {
  assert.equal(
    checkedIdentityReview(identityReview, id, identityScope),
    identityReview,
  );
  for (const corrupt of [
    { ...identityReview, tenant_id: actor },
    { ...identityReview, identity_id: actor },
    { ...identityReview, state: "active" as const },
    {
      ...identityReview,
      binding: { status: "scope_too_large", review_sha256: null },
    } as const,
    {
      ...identityReview,
      approval: {
        status: "ready",
        latest_id: identifier,
        matching_id: identifier,
      },
    } as const,
    {
      ...identityReview,
      approval: {
        status: "approved",
        latest_id: null,
        matching_id: identifier,
      },
    } as const,
  ])
    assert.throws(
      () => checkedIdentityReview(corrupt, id, identityScope),
      ApiFailure,
    );
  for (const corrupt of [
    { ...identityReceipt, approved_by: id },
    { ...identityReceipt, id: actor },
    { ...identityReceipt, identity_id: actor },
    { ...identityReceipt, review_sha256: "1".repeat(64) },
    { ...identityReceipt, approved_at: ready },
    { ...identityReceipt, age_basis_at: "2026-11-10T00:00:00.123457Z" },
  ])
    assert.throws(
      () =>
        checkedIdentityReceipt(
          corrupt,
          id,
          identityScope,
          identifier,
          identityReview,
          actor,
        ),
      ApiFailure,
    );
});

test("identity approval posts once only for the current confirmed administrator review", async () => {
  const intent = { review: identityReview, actor, operationId: identifier };
  const good = harness(identityReceipt);
  assert.equal(
    await sendIdentityApproval(good.session, intent, identityReview),
    identityReceipt,
  );
  assert.deepEqual(good.calls, [
    {
      path: { kind: "device", identity_id: source },
      body: {
        confirm_approval: true,
        operation_id: identifier,
        policy_version: 2,
        review_sha256: "e".repeat(64),
      },
    },
  ]);
  const viewer = harness(identityReceipt, "viewer");
  const notSent = (error: unknown) =>
    error instanceof ApiFailure && error.outcome === "not_sent";
  await assert.rejects(
    sendIdentityApproval(viewer.session, intent, identityReview),
    notSent,
  );
  assert.deepEqual(viewer.calls, []);
  const stale = harness(identityReceipt);
  await assert.rejects(
    sendIdentityApproval(stale.session, intent, {
      ...identityReview,
      binding: { status: "bound", review_sha256: "1".repeat(64) },
    }),
    notSent,
  );
  assert.deepEqual(stale.calls, []);
});

test("identity erasure preview binds the verified receipt and exact preservation fields", () => {
  const plan: IdentityErasurePlan = {
    approval_id: identityReceipt.id,
    tenant_id: identityReceipt.tenant_id,
    kind: identityReceipt.kind,
    identity_id: identityReceipt.identity_id,
    policy_version: identityReceipt.policy_version,
    review_sha256: identityReceipt.review_sha256,
    plan_sha256: "a".repeat(64),
    clear_fields: [
      "asset_tag",
      "name",
      "profile",
      "description",
      "archive_reason",
    ],
    preserved_fields: [
      "id",
      "tenant_id",
      "version",
      "created_at",
      "updated_at",
      "archived_at",
    ],
    execution_available: false,
  };
  assert.equal(checkedIdentityErasurePlan(plan, id, identityReceipt), plan);
  const executable = { ...plan, execution_available: true };
  assert.equal(
    checkedIdentityErasurePlan(executable, id, identityReceipt),
    executable,
  );
  assert.throws(
    () =>
      checkedIdentityErasurePlan(
        { ...executable, kind: "source", clear_fields: [] },
        id,
        { ...identityReceipt, kind: "source" },
      ),
    ApiFailure,
  );
  const mismatches: IdentityErasurePlan[] = [
    { ...plan, tenant_id: actor },
    { ...plan, approval_id: actor },
    { ...plan, identity_id: actor },
    { ...plan, policy_version: plan.policy_version + 1 },
    { ...plan, review_sha256: "b".repeat(64) },
    { ...plan, clear_fields: [] },
    { ...plan, preserved_fields: [...plan.preserved_fields, "id"] },
  ];
  for (const mismatch of mismatches) {
    assert.throws(
      () => checkedIdentityErasurePlan(mismatch, id, identityReceipt),
      ApiFailure,
    );
  }
});

test("erased device identity retains historical approval without offering another review", () => {
  const erased: IdentityReview = {
    ...identityReview,
    state: "erased",
    binding: { status: "erased", review_sha256: null },
    approval: {
      status: "ineligible",
      latest_id: identifier,
      matching_id: null,
    },
  };
  assert.equal(checkedIdentityReview(erased, id, identityScope), erased);
  assert.throws(
    () =>
      checkedIdentityReview(
        { ...erased, binding: identityReview.binding },
        id,
        identityScope,
      ),
    ApiFailure,
  );
  assert.throws(
    () =>
      checkedIdentityReview(
        { ...erased, approval: identityReview.approval },
        id,
        identityScope,
      ),
    ApiFailure,
  );
});

const removalHeader: ArchivedDeviceHeader = {
  id: identityReceipt.identity_id,
  tenant_id: id,
  version: 2,
  created_at: ready,
  updated_at: ready,
  archived_at: ready,
};
const deviceRemovalPlan: IdentityErasurePlan = {
  approval_id: identityReceipt.id,
  tenant_id: id,
  kind: "device",
  identity_id: removalHeader.id,
  policy_version: identityReceipt.policy_version,
  review_sha256: identityReceipt.review_sha256,
  plan_sha256: "a".repeat(64),
  clear_fields: [
    "asset_tag",
    "name",
    "profile",
    "description",
    "archive_reason",
  ],
  preserved_fields: [
    "id",
    "tenant_id",
    "version",
    "created_at",
    "updated_at",
    "archived_at",
  ],
  execution_available: true,
};
const removalIntent: DeviceErasureIntent = {
  operationId: completion,
  actor,
  approvedAt: deadline,
  plan: deviceRemovalPlan,
  header: removalHeader,
};
const deviceRemovalReceipt: DeviceErasureReceipt = {
  id: removalIntent.operationId,
  tenant_id: id,
  approval_id: deviceRemovalPlan.approval_id,
  device_id: removalHeader.id,
  device_version: removalHeader.version,
  archived_at: removalHeader.archived_at,
  actor_id: actor,
  erased_at: deadline,
  plan_sha256: deviceRemovalPlan.plan_sha256,
};

test("device removal is sent once for the exact current enabled plan and administrator", async () => {
  const good = harness(deviceRemovalReceipt);
  assert.equal(
    await sendDeviceErasure(good.session, removalIntent, deviceRemovalPlan),
    deviceRemovalReceipt,
  );
  assert.deepEqual(good.calls, [
    {
      path: { operation_id: deviceRemovalPlan.approval_id },
      body: {
        operation_id: removalIntent.operationId,
        plan_sha256: deviceRemovalPlan.plan_sha256,
        confirm_erasure: true,
      },
    },
  ]);
  const notSent = (error: unknown) =>
    error instanceof ApiFailure && error.outcome === "not_sent";
  const viewer = harness(deviceRemovalReceipt, "viewer");
  await assert.rejects(
    sendDeviceErasure(viewer.session, removalIntent, deviceRemovalPlan),
    notSent,
  );
  assert.deepEqual(viewer.calls, []);
  for (const current of [
    undefined,
    { ...deviceRemovalPlan, execution_available: false },
    { ...deviceRemovalPlan, identity_id: actor },
    { ...deviceRemovalPlan, review_sha256: "c".repeat(64) },
    { ...deviceRemovalPlan, plan_sha256: "b".repeat(64) },
  ]) {
    const rejected = harness(deviceRemovalReceipt);
    await assert.rejects(
      sendDeviceErasure(rejected.session, removalIntent, current),
      notSent,
    );
    assert.deepEqual(rejected.calls, []);
  }
});

test("device removal reconciliation requires the exact receipt and retained clocks", () => {
  const check = (value: DeviceErasureReceipt) =>
    checkedDeviceErasureReceipt(
      value,
      id,
      removalHeader.id,
      removalIntent.operationId,
      removalIntent,
    );
  assert.equal(check(deviceRemovalReceipt), deviceRemovalReceipt);
  for (const mismatch of [
    { ...deviceRemovalReceipt, id: actor },
    { ...deviceRemovalReceipt, device_id: actor },
    { ...deviceRemovalReceipt, actor_id: id },
    { ...deviceRemovalReceipt, approval_id: actor },
    { ...deviceRemovalReceipt, device_version: 3 },
    { ...deviceRemovalReceipt, erased_at: ready },
  ])
    assert.throws(() => check(mismatch), ApiFailure);
  const retained = {
    ...removalHeader,
    state: "erased",
    erasure_id: removalIntent.operationId,
  } as const;
  assert.equal(
    checkedRetainedDevice(retained, deviceRemovalReceipt, removalHeader),
    retained,
  );
  for (const mismatch of [
    { ...retained, erasure_id: null },
    { ...retained, tenant_id: actor },
    { ...retained, id: actor },
    { ...retained, updated_at: "2026-11-10T00:00:00.123457Z" },
    { ...retained, archived_at: deadline },
  ])
    assert.throws(
      () =>
        checkedRetainedDevice(mismatch, deviceRemovalReceipt, removalHeader),
      ApiFailure,
    );
});
