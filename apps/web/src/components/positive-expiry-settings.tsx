"use client";

import { skipToken, useQuery } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import { ApiFailure } from "../lib/api/client.ts";
import {
  ConfigurationConsent,
  ConfigurationDialog,
  useConfigurationFlow,
  useConfigurationGate,
} from "./configuration-dialog";
import { Facts, Reference } from "./investigation-common";
import {
  checkedPositiveEvidence,
  checkedPositiveExpiryReceipt,
  positiveEvidenceRead,
  positiveExpiryRead,
  sendPositiveExpiry,
  type PositiveEvidence,
  type PositiveExpiryIntent,
  type PositiveExpiryReceipt,
} from "./retention-intent";
import { PositiveErasureSettings } from "./positive-erasure-settings";
import { useRetentionRead } from "./retention-query";
import { useSession } from "./session-provider";
import { ErrorPanel, Loading, Time } from "./ui";

const positiveTiming: Record<PositiveEvidence["timing"]["status"], string> = {
  no_positive_evidence: "No linked positive alerts",
  policy_disabled: "Positive evidence retention is disabled",
  held: "An active hold protects evidence",
  investigation_pending: "An investigation still depends on evidence",
  source_work_incomplete: "Required source work is incomplete",
  age_not_reached: "Retention period has not elapsed",
  age_reached: "Retention period elapsed",
};

function ApprovalConsent({
  intent,
  send,
  saved,
}: {
  intent: PositiveExpiryIntent;
  send: (intent: PositiveExpiryIntent) => Promise<PositiveExpiryReceipt>;
  saved: () => void;
}) {
  const gate = useConfigurationGate();
  const flow = useConfigurationFlow(gate, send, saved, intent);
  const { source, operationId } = intent;
  const { timing } = source;
  return (
    <form className="hold-approval" onSubmit={flow.publish}>
      <Facts
        values={[
          [
            "Reviewed source",
            <Reference key="source" value={source.source_session_id} />,
          ],
          [
            "Operation reference",
            <Reference key="operation" value={operationId} />,
          ],
          ["Policy version", timing.policy_version],
          ["Retention period (days)", timing.retention_days],
          ["Eligible at", <Time key="eligible" value={timing.eligible_at} />],
          ["Connected sources", source.source_count],
          ["Linked alerts", source.alert_count],
          ["Automatic investigations", source.network_investigation_count],
        ]}
      />
      <ConfigurationConsent
        gate={gate}
        error={flow.error}
        pending={flow.pending}
        label="Approve evidence expiry"
        approvalLabel="I approve expiry for these reviewed sources, alerts and investigations."
      />
    </form>
  );
}

function ReceiptFacts({ value }: { value: PositiveExpiryReceipt }) {
  return (
    <>
      <p role="status">Positive evidence expiry recorded.</p>
      <Facts
        values={[
          [
            "Operation reference",
            <Reference key="operation" value={value.id} />,
          ],
          [
            "Reviewed source",
            <Reference key="source" value={value.review_source_id} />,
          ],
          ["Approved by", <Reference key="actor" value={value.approved_by} />],
          ["Approved at", <Time key="approval" value={value.approved_at} />],
          ["Policy version", value.policy_version],
          ["Retention period (days)", value.retention_days],
          ["Connected sources", value.source_count],
          ["Closed alert groups", value.alert_count],
          ["Retired investigations", value.case_count],
        ]}
      />
      <p>Replay is closed for the recorded sources.</p>
      <PositiveErasureSettings key={value.id} expiry={value} />
    </>
  );
}

export function PositiveEvidenceDependencies({
  sourceId,
  policyVersion,
  approvalId,
  refreshSource,
}: {
  sourceId: string;
  policyVersion: number | undefined;
  approvalId: string | null | undefined;
  refreshSource: () => void;
}) {
  const { state, session } = useSession();
  const actor = state.user?.id ?? "";
  const key = [
    state.epoch,
    state.user?.tenant_id,
    actor,
    "positive-expiry-attempt",
    sourceId,
  ];
  const attempted = useQuery<PositiveExpiryIntent | null>({
    queryKey: key,
    queryFn: skipToken,
    gcTime: Infinity,
  }).data;
  const [expanded, setExpanded] = useState(false);
  const [dialog, setDialog] = useState<PositiveExpiryIntent>();
  const outcome = useRef<HTMLDivElement>(null);
  const focusOutcome = useRef(false);
  const lookup = approvalId ?? attempted?.operationId ?? "";
  const receipt = useRetentionRead(
    positiveExpiryRead,
    { path: { operation_id: lookup } },
    (value, tenant) =>
      checkedPositiveExpiryReceipt(
        value,
        tenant,
        lookup,
        attempted?.operationId === lookup ? attempted : undefined,
      ),
    expanded && !dialog && !!lookup,
    "positive-expiry-receipt",
  );
  const result = useRetentionRead(
    positiveEvidenceRead,
    { path: { source_id: sourceId } },
    (view, tenant) => checkedPositiveEvidence(view, tenant, sourceId),
    expanded && (!lookup || !!dialog),
    JSON.stringify(["positive evidence", policyVersion]),
  );
  const review =
    !result.isError && !result.isFetching ? result.data : undefined;
  const ready =
    review?.timing.status === "age_reached" &&
    review.timing.policy_version === policyVersion;
  const receiptReady =
    expanded &&
    !dialog &&
    !!lookup &&
    !receipt.isFetching &&
    !receipt.isPending;
  useEffect(() => {
    if (receiptReady && focusOutcome.current) {
      outcome.current?.focus();
      focusOutcome.current = false;
    }
  }, [receiptReady]);

  async function send(intent: PositiveExpiryIntent) {
    if (
      session.getSnapshot() !== state ||
      state.user?.role !== "admin" ||
      session.queries.getQueryData<PositiveExpiryIntent | null>(key)
    )
      throw new ApiFailure("conflict", "not_sent");
    session.queries.setQueryData(key, intent);
    try {
      return await sendPositiveExpiry(
        session,
        intent,
        ready ? review : undefined,
      );
    } catch (error) {
      if (
        session.getSnapshot() === state &&
        error instanceof ApiFailure &&
        error.outcome !== "unknown"
      )
        session.queries.setQueryData(key, null);
      throw error;
    }
  }

  function reconcile() {
    const attempt = session.queries.getQueryData<PositiveExpiryIntent | null>(
      key,
    );
    focusOutcome.current = !!(approvalId || attempt);
    setDialog(undefined);
    refreshSource();
    if (!focusOutcome.current) void result.refetch();
  }

  return (
    <details onToggle={(event) => setExpanded(event.currentTarget.open)}>
      <summary>Positive evidence dependencies</summary>
      {expanded && !dialog && lookup && (
        <div ref={outcome} tabIndex={-1}>
          {receipt.isPending || receipt.isFetching ? (
            <Loading text="Checking the evidence expiry receipt…" />
          ) : receipt.isError ? (
            !approvalId && receipt.error.code === "not_found" ? (
              <>
                <p>
                  Receipt unavailable for operation <Reference value={lookup} />
                  .
                </p>
                <div className="dialog-actions">
                  <button
                    type="button"
                    className="button secondary"
                    onClick={() => void receipt.refetch()}
                  >
                    Check approval receipt
                  </button>
                  <button
                    type="button"
                    className="button secondary"
                    onClick={() => {
                      session.queries.setQueryData(key, null);
                      refreshSource();
                      void result.refetch();
                    }}
                  >
                    Review current evidence
                  </button>
                </div>
              </>
            ) : (
              <ErrorPanel
                error={receipt.error}
                retry={() => void receipt.refetch()}
              />
            )
          ) : (
            <ReceiptFacts value={receipt.data} />
          )}
        </div>
      )}
      {expanded &&
        (!lookup || !!dialog) &&
        (result.isError ? (
          <ErrorPanel
            error={result.error}
            retry={() => void result.refetch()}
          />
        ) : !review ? (
          <Loading text="Checking retained evidence…" />
        ) : review.alert_count === 0 ? (
          <p>This source has no linked positive alerts.</p>
        ) : (
          <>
            <p>Positive evidence remains protected by source retention.</p>
            <Facts
              values={[
                ["Timing", positiveTiming[review.timing.status]],
                ...(review.timing.age_basis_at && review.timing.eligible_at
                  ? ([
                      [
                        "Latest retained activity",
                        <Time key="basis" value={review.timing.age_basis_at} />,
                      ],
                      [
                        "Retention period ends",
                        <Time
                          key="eligible"
                          value={review.timing.eligible_at}
                        />,
                      ],
                    ] as const)
                  : []),
              ]}
            />
            <Facts
              values={[
                ["Connected sources", review.source_count],
                [
                  "Sources awaiting completed work",
                  review.unfinalized_source_count,
                ],
                ["Linked alerts", review.alert_count],
                [
                  "Automatic investigations",
                  review.network_investigation_count,
                ],
                [
                  "Automatic investigations awaiting retirement",
                  review.unretired_network_count,
                ],
                ["Linked manual investigations", review.attached_manual_count],
                ["Held automatic investigations", review.held_network_count],
                ["Held manual investigations", review.held_manual_count],
              ]}
            />
            {ready && (
              <button
                type="button"
                className="button secondary"
                onClick={() => {
                  setDialog({
                    source: review,
                    operationId: crypto.randomUUID(),
                    actor,
                  });
                }}
              >
                Review evidence expiry
              </button>
            )}
          </>
        ))}
      {dialog && (
        <ConfigurationDialog
          title="Approve positive evidence expiry"
          focusTitle
          description="Approval closes the reviewed alert groups and blocks replay of the original sources. Evidence rows remain available for recovery."
          close={() => setDialog(undefined)}
          reconcile={reconcile}
        >
          <ApprovalConsent intent={dialog} send={send} saved={reconcile} />
        </ConfigurationDialog>
      )}
    </details>
  );
}
