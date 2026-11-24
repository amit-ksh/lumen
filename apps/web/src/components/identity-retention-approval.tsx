"use client";

import { skipToken, useQuery } from "@tanstack/react-query";
import { useEffect, useMemo, useRef, useState } from "react";
import { ApiFailure } from "../lib/api/client";
import {
  ConfigurationConsent,
  ConfigurationDialog,
  useConfigurationFlow,
  useConfigurationGate,
} from "./configuration-dialog";
import {
  checkedIdentityReceipt,
  identityApprovalRead,
  sendIdentityApproval,
  type IdentityIntent,
  type IdentityReceipt,
  type IdentityReview,
  type IdentityScope,
} from "./identity-retention-intent";
import type { ArchivedDeviceHeader } from "./device-erasure-intent";
import { IdentityErasurePreview } from "./identity-erasure-preview";
import { Facts, Reference } from "./investigation-common";
import { useRetentionRead } from "./retention-query";
import { useSession } from "./session-provider";
import { ErrorPanel, Loading, Time } from "./ui";

function ApprovalConsent({
  intent,
  send,
  reconcile,
}: {
  intent: IdentityIntent;
  send: (intent: IdentityIntent) => Promise<IdentityReceipt>;
  reconcile: () => void;
}) {
  const gate = useConfigurationGate();
  const flow = useConfigurationFlow(gate, send, reconcile, intent);
  const { review, operationId } = intent;
  const timing = review.timing;
  return (
    <form className="hold-approval" onSubmit={flow.publish}>
      <Facts
        values={[
          [
            "Identity reference",
            <Reference key="identity" value={review.identity_id} />,
          ],
          [
            "Review fingerprint",
            <Reference key="digest" value={review.binding.review_sha256} />,
          ],
          [
            "Approval operation ID",
            <Reference key="operation" value={operationId} />,
          ],
          ["Policy version", timing.policy_version],
          ["Retention period (days)", timing.retention_days],
          ["Clock began", <Time key="basis" value={timing.age_basis_at} />],
          ["Period ends", <Time key="end" value={timing.review_after} />],
        ]}
      />
      <ConfigurationConsent
        gate={gate}
        pending={flow.pending}
        error={flow.error}
        label="Record identity retention approval"
        approvalLabel="I approve the exact identity scope and timing."
      />
    </form>
  );
}

function ReceiptFacts({ value }: { value: IdentityReceipt }) {
  return (
    <>
      <p role="status">Identity retention approval recorded.</p>
      <Facts
        values={[
          [
            "Approval operation ID",
            <Reference key="operation" value={value.id} />,
          ],
          [
            "Review fingerprint",
            <Reference key="digest" value={value.review_sha256} />,
          ],
          ["Approved by", <Reference key="actor" value={value.approved_by} />],
          ["Approved at", <Time key="approved" value={value.approved_at} />],
          ["Approved policy version", value.policy_version],
          ["Approved period (days)", value.retention_days],
        ]}
      />
    </>
  );
}

export function IdentityRetentionApproval({
  scope: { kind, identityId },
  review,
  refresh,
  deviceHeader,
}: {
  scope: IdentityScope;
  review: IdentityReview | undefined;
  refresh: () => void;
  deviceHeader?: ArchivedDeviceHeader;
}) {
  const { session, state } = useSession();
  const actor = state.user?.id ?? "";
  const tenant = state.user?.tenant_id;
  const key = useMemo(
    () => [
      state.epoch,
      tenant,
      actor,
      "identity-approval-attempt",
      kind,
      identityId,
    ],
    [state.epoch, tenant, actor, kind, identityId],
  );
  const attempt = useQuery<IdentityIntent | null>({
    queryKey: key,
    queryFn: skipToken,
    gcTime: Infinity,
  }).data;
  const [dialog, setDialog] = useState<IdentityIntent>();
  const result = useRef<HTMLElement>(null);
  const focusResult = useRef(false);
  const discovery = review?.approval;
  const reference =
    attempt?.operationId ??
    discovery?.matching_id ??
    discovery?.latest_id ??
    "";
  const exactReview =
    attempt?.review ??
    (discovery?.matching_id === reference ? review : undefined);
  const receipt = useRetentionRead(
    identityApprovalRead,
    { path: { operation_id: reference } },
    (value, tenant) =>
      checkedIdentityReceipt(
        value,
        tenant,
        { kind, identityId },
        reference,
        exactReview,
        attempt?.actor,
      ),
    !dialog && !!reference,
    JSON.stringify([
      "identity-approval-receipt",
      kind,
      identityId,
      attempt?.actor,
      exactReview?.binding.review_sha256,
    ]),
  );
  const receiptReady =
    !dialog && !!reference && !receipt.isPending && !receipt.isFetching;
  const discoveredAttempt =
    !!attempt &&
    (discovery?.matching_id === attempt.operationId ||
      discovery?.latest_id === attempt.operationId);
  useEffect(() => {
    if (receiptReady && focusResult.current) {
      result.current?.focus();
      focusResult.current = false;
    }
    if (receiptReady && !receipt.isError && discoveredAttempt) {
      session.queries.setQueryData(key, null);
    }
  }, [receiptReady, receipt.isError, discoveredAttempt, session, key]);

  async function send(intent: IdentityIntent) {
    if (session.getSnapshot() !== state || session.queries.getQueryData(key))
      throw new ApiFailure("conflict", "not_sent");
    session.queries.setQueryData(key, intent);
    try {
      return await sendIdentityApproval(session, intent, review);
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
    focusResult.current = !!session.queries.getQueryData(key);
    setDialog(undefined);
    refresh();
  }

  function reviewCurrent() {
    session.queries.setQueryData(key, null);
    refresh();
  }

  return (
    <>
      {!dialog && !attempt && review?.approval.status === "ready" && (
        <button
          className="button secondary"
          type="button"
          onClick={() =>
            setDialog({ review, actor, operationId: crypto.randomUUID() })
          }
        >
          Review identity retention approval
        </button>
      )}
      {review?.approval.status === "ineligible" &&
        review.timing.status === "age_reached" &&
        review.binding.status === "bound" && (
          <p className="small">
            This identity is protected by retained evidence or unfinished source
            cleanup.
          </p>
        )}
      {!!reference && !dialog && (
        <section
          ref={result}
          tabIndex={-1}
          role="group"
          aria-label="Identity retention approval receipt"
        >
          {!receiptReady ? (
            <Loading text="Checking the identity approval receipt…" />
          ) : receipt.isError ? (
            attempt &&
            !discoveredAttempt &&
            receipt.error.code === "not_found" ? (
              <>
                <p>
                  Receipt unavailable for operation{" "}
                  <Reference value={reference} />.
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
                    onClick={reviewCurrent}
                  >
                    Review current identity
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
            <>
              {!attempt && discovery?.matching_id !== reference && (
                <p className="small">Earlier review for this identity.</p>
              )}
              <ReceiptFacts value={receipt.data} />
              {discovery?.matching_id === receipt.data.id && (
                <IdentityErasurePreview
                  key={receipt.data.id}
                  receipt={receipt.data}
                  deviceHeader={deviceHeader}
                />
              )}
              {attempt && discovery && !discoveredAttempt && (
                <button
                  type="button"
                  className="button secondary"
                  onClick={reviewCurrent}
                >
                  Review current identity
                </button>
              )}
            </>
          )}
        </section>
      )}
      {dialog && (
        <ConfigurationDialog
          title="Approve identity retention"
          focusTitle
          description="Record approval for the identity, policy and retained references you reviewed. The identity and its retained records stay available."
          close={() => setDialog(undefined)}
          reconcile={reconcile}
        >
          <ApprovalConsent intent={dialog} send={send} reconcile={reconcile} />
        </ConfigurationDialog>
      )}
    </>
  );
}
