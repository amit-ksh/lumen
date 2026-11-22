"use client";

import { Archive01Icon } from "@hugeicons/core-free-icons";
import { useEffect, useRef, useState } from "react";
import { ApiFailure, type Outputs } from "../lib/api/client";
import {
  ConfigurationConsent,
  ConfigurationDialog,
  useConfigurationFlow,
  useConfigurationGate,
} from "./configuration-dialog";
import { Facts, Reference } from "./investigation-common";
import {
  positiveErasureRead,
  type PositiveExpiryReceipt,
} from "./retention-intent";
import { useRetentionRead } from "./retention-query";
import { useSession } from "./session-provider";
import { ErrorPanel, Icon, Loading, Time } from "./ui";

const write =
  "authorize_positive_evidence_erasure_api_v1_retention_positive_expiries__expiry_id__erasure_post";
const phaseLabels: Readonly<Record<string, string>> = {
  alert_matches: "Alert matches",
  failure_window_witnesses: "Window witnesses",
  failure_window_snapshots: "Window snapshots",
  failure_window_anchors: "Window anchors",
  rule_evaluations: "Rule evaluations",
  rule_tasks: "Rule tasks",
  ingest_results: "Ingestion results",
  window_admissions: "Window admissions",
  event_identity_candidates: "Identity candidates",
  evaluation_jobs: "Evaluation jobs",
  ingest_batches: "Ingestion receipts",
  network_events: "Network events",
};
const progressText = {
  authorized: "Removal authorized",
  deleting: "Removal in progress",
  completed: "Evidence removal complete",
} as const;

type Review = Extract<
  Outputs[typeof positiveErasureRead],
  { status: "review_ready" }
>;
type Consent = { review: Review; operationId: string };
type Receipt = Outputs[typeof write];

function ErasureConsent({
  intent,
  send,
  saved,
}: {
  intent: Consent;
  send: (intent: Consent) => Promise<Receipt>;
  saved: () => void;
}) {
  const gate = useConfigurationGate();
  const flow = useConfigurationFlow(gate, send, saved, intent);
  return (
    <form className="hold-approval" onSubmit={flow.publish}>
      <Facts
        values={[
          [
            "Operation reference",
            <Reference key="operation" value={intent.operationId} />,
          ],
        ]}
      />
      <Facts
        values={intent.review.phases.map(
          ({ table, rows }) =>
            [phaseLabels[table], BigInt(rows).toLocaleString()] as const,
        )}
      />
      <ConfigurationConsent
        gate={gate}
        error={flow.error}
        pending={flow.pending}
        label="Authorize evidence removal"
        approvalLabel="I authorize permanent removal of the exact evidence rows listed."
      />
    </form>
  );
}

export function PositiveErasureSettings({
  expiry,
}: {
  expiry: PositiveExpiryReceipt;
}) {
  const { session, state } = useSession();
  const [expanded, setExpanded] = useState(false);
  const [dialog, setDialog] = useState<Consent>();
  const [reconcileId, setReconcileId] = useState<string>();
  const outcome = useRef<HTMLDivElement>(null);
  const focusOutcome = useRef(false);
  const read = useRetentionRead(
    positiveErasureRead,
    { path: { expiry_id: expiry.id } },
    (value, tenant) => {
      if (
        value.tenant_id !== tenant ||
        value.expiry_id !== expiry.id ||
        value.phases.some(
          (phase, index) => phase.table !== Object.keys(phaseLabels)[index],
        )
      )
        throw new ApiFailure("invalid_response", "unknown");
      return value;
    },
    expanded,
    "positive-erasure",
  );
  const observed = !read.isFetching && !read.isError ? read.data : undefined;
  useEffect(() => {
    if (!read.isFetching && focusOutcome.current) {
      outcome.current?.focus();
      focusOutcome.current = false;
    }
  }, [read.isFetching]);

  async function send(intent: Consent) {
    if (
      session.getSnapshot() !== state ||
      state.user?.role !== "admin" ||
      observed?.status !== "review_ready" ||
      observed.plan_sha256 !== intent.review.plan_sha256
    )
      throw new ApiFailure("conflict", "not_sent");
    setReconcileId(intent.operationId);
    const receipt = await session.request(write, {
      path: { expiry_id: expiry.id },
      body: {
        confirm_erasure: true,
        operation_id: intent.operationId,
        plan_sha256: intent.review.plan_sha256,
      },
    });
    if (
      receipt.id !== intent.operationId ||
      receipt.tenant_id !== state.user.tenant_id ||
      receipt.expiry_id !== expiry.id ||
      receipt.plan_sha256 !== intent.review.plan_sha256
    )
      throw new ApiFailure("invalid_response", "unknown");
    return receipt;
  }

  function reconcile() {
    focusOutcome.current = true;
    setDialog(undefined);
    void read.refetch();
  }

  return (
    <details onToggle={(event) => setExpanded(event.currentTarget.open)}>
      <summary>Evidence removal</summary>
      {expanded && (
        <div ref={outcome} tabIndex={-1}>
          <div className="retention-heading">
            <Icon icon={Archive01Icon} size={36} />
            <h4>Positive evidence removal</h4>
          </div>
          {read.isError ? (
            <ErrorPanel error={read.error} retry={() => void read.refetch()} />
          ) : !observed ? (
            <Loading text="Checking the evidence removal record…" />
          ) : observed.status === "review_ready" ? (
            <>
              <p>
                Evidence remains retained until an administrator authorizes its
                removal.
              </p>
              {reconcileId && (
                <p role="status">
                  No authorization recorded for{" "}
                  <Reference value={reconcileId} />.
                </p>
              )}
              <button
                type="button"
                className="button secondary"
                onClick={() =>
                  setDialog({
                    review: observed,
                    operationId: crypto.randomUUID(),
                  })
                }
              >
                Review evidence removal
              </button>
            </>
          ) : (
            <>
              <p role="status">{progressText[observed.status]}.</p>
              <Facts
                values={[
                  [
                    "Operation reference",
                    <Reference key="operation" value={observed.operation_id} />,
                  ],
                  [
                    "Authorized at",
                    <Time key="approved" value={observed.authorized_at} />,
                  ],
                  [
                    "Phases completed",
                    `${observed.completed_phases} of ${observed.phases.length}`,
                  ],
                  [
                    "Rows removed",
                    BigInt(observed.removed_rows).toLocaleString(),
                  ],
                ]}
              />
              {reconcileId && reconcileId !== observed.operation_id && (
                <p>
                  Another administrator operation is recorded for this expiry.
                </p>
              )}
              {observed.status !== "completed" && (
                <button
                  type="button"
                  className="button secondary"
                  onClick={() => void read.refetch()}
                >
                  Refresh removal progress
                </button>
              )}
            </>
          )}
        </div>
      )}
      {dialog && (
        <ConfigurationDialog
          title="Authorize positive evidence removal"
          description="This approval queues permanent removal of the listed evidence rows. The source replay fence and audit history remain."
          close={() => setDialog(undefined)}
          reconcile={reconcile}
          focusTitle
        >
          <ErasureConsent intent={dialog} send={send} saved={reconcile} />
        </ConfigurationDialog>
      )}
    </details>
  );
}
