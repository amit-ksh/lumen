"use client";

import { ConfigurationErasureControl } from "./configuration-erasure";
import type { ConfigurationErasureReceipt } from "./configuration-erasure-intent";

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
  checkedConfigurationApproval,
  configurationApprovalRead,
  configurationIsApprovable,
  sendConfigurationApproval,
  type ConfigurationApproval,
  type ConfigurationApprovalIntent,
  type ConfigurationReview,
  type ConfigurationRevisionScope,
} from "./configuration-retention-intent";
import { Facts, Reference } from "./investigation-common";
import { useRetentionRead } from "./retention-query";
import { useSession } from "./session-provider";
import { ErrorPanel, Loading, Time } from "./ui";

function ApprovalConsent({
  intent,
  send,
  saved,
}: {
  intent: ConfigurationApprovalIntent;
  send: (intent: ConfigurationApprovalIntent) => Promise<ConfigurationApproval>;
  saved: () => void;
}) {
  const gate = useConfigurationGate();
  const flow = useConfigurationFlow(gate, send, saved, intent);
  const { source, operationId } = intent;
  return (
    <form className="hold-approval" onSubmit={flow.publish}>
      <Facts
        values={[
          [
            "Configuration revision",
            <Reference key="revision" value={source.revision_id} />,
          ],
          [
            "Operation reference",
            <Reference key="operation" value={operationId} />,
          ],
          ["Publication head", source.published_version],
          ["Retention policy version", source.timing.policy_version],
          ["Retention period (days)", source.timing.retention_days],
          [
            "Period ends",
            <Time key="deadline" value={source.timing.review_after} />,
          ],
        ]}
      />
      <ConfigurationConsent
        gate={gate}
        error={flow.error}
        pending={flow.pending}
        label="Record configuration approval"
        approvalLabel="I approve retention for this exact revision."
      />
    </form>
  );
}

function ReceiptFacts({ value }: { value: ConfigurationApproval }) {
  return (
    <>
      <p role="status">Configuration retention approval recorded.</p>
      <Facts
        values={[
          [
            "Operation reference",
            <Reference key="operation" value={value.id} />,
          ],
          ["Approved by", <Reference key="actor" value={value.approved_by} />],
          ["Approved at", <Time key="approval" value={value.approved_at} />],
          ["Approved policy version", value.policy_version],
          ["Approved period (days)", value.retention_days],
        ]}
      />
    </>
  );
}

export function ConfigurationRetentionApproval({
  scope,
  review,
  refresh,
  onErased,
}: {
  scope: ConfigurationRevisionScope;
  review: ConfigurationReview | undefined;
  refresh: () => void;
  onErased: (value: ConfigurationErasureReceipt) => void;
}) {
  const { session, state } = useSession();
  const actor = state.user?.id ?? "";
  const { kind, revisionId, version } = scope;
  const tenant = state.user?.tenant_id;
  const key = useMemo(
    () => [
      state.epoch,
      tenant,
      actor,
      "configuration-approval-attempt",
      kind,
      revisionId,
    ],
    [state.epoch, tenant, actor, kind, revisionId],
  );
  const attempt = useQuery<ConfigurationApprovalIntent | null>({
    queryKey: key,
    queryFn: skipToken,
    gcTime: Infinity,
  }).data;
  const [dialog, setDialog] = useState<ConfigurationApprovalIntent>();
  const focusResult = useRef(false);
  const result = useRef<HTMLElement>(null);
  const discovered = review?.matching_approval_id ?? review?.latest_approval_id;
  const reference = attempt?.operationId ?? discovered ?? "";
  const receipt = useRetentionRead(
    configurationApprovalRead,
    { path: { operation_id: reference } },
    (value, tenant) =>
      checkedConfigurationApproval(
        value,
        tenant,
        scope,
        reference,
        attempt?.source ??
          (review?.matching_approval_id === reference ? review : undefined),
        attempt?.actor,
      ),
    !dialog && !!reference,
    JSON.stringify([
      "configuration-approval-receipt",
      scope.kind,
      scope.parentId,
      scope.revisionId,
      attempt?.actor,
      attempt?.source.timing.review_sha256 ??
        (review?.matching_approval_id === reference
          ? review?.timing.review_sha256
          : undefined),
    ]),
  );
  const receiptReady =
    !dialog && !!reference && !receipt.isPending && !receipt.isFetching;
  const discoveryMatchesAttempt =
    !!attempt &&
    (review?.matching_approval_id === attempt.operationId ||
      review?.latest_approval_id === attempt.operationId);

  useEffect(() => {
    if (receiptReady && focusResult.current) {
      result.current?.focus();
      focusResult.current = false;
    }
    if (receiptReady && !receipt.isError && discoveryMatchesAttempt) {
      session.queries.setQueryData(key, null);
    }
  }, [receiptReady, receipt.isError, discoveryMatchesAttempt, session, key]);

  function moveToCurrentReview() {
    session.queries.setQueryData(key, null);
    refresh();
  }

  async function send(intent: ConfigurationApprovalIntent) {
    if (
      session.getSnapshot() !== state ||
      session.queries.getQueryData<ConfigurationApprovalIntent | null>(key)
    )
      throw new ApiFailure("conflict", "not_sent");
    session.queries.setQueryData(key, intent);
    try {
      return await sendConfigurationApproval(session, intent, review);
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
    focusResult.current =
      !!session.queries.getQueryData<ConfigurationApprovalIntent | null>(key);
    setDialog(undefined);
    refresh();
  }

  return (
    <>
      {!attempt && configurationIsApprovable(review) && (
        <button
          type="button"
          className="button secondary"
          onClick={() =>
            setDialog({
              source: review,
              operationId: crypto.randomUUID(),
              actor,
            })
          }
        >
          Review retention approval
        </button>
      )}
      {!!reference && !dialog && (
        <section
          ref={result}
          tabIndex={-1}
          role="group"
          aria-label={`${kind} revision v${version} approval receipt`}
        >
          {!receiptReady ? (
            <Loading text="Checking the configuration approval receipt…" />
          ) : receipt.isError ? (
            attempt &&
            !discoveryMatchesAttempt &&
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
                    onClick={moveToCurrentReview}
                  >
                    Review current revision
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
              <ReceiptFacts value={receipt.data} />
              {review?.matching_approval_id === receipt.data.id && (
                <ConfigurationErasureControl
                  approval={receipt.data}
                  review={review}
                  scope={scope}
                  onErased={onErased}
                />
              )}
              {attempt &&
                !discoveryMatchesAttempt &&
                configurationIsApprovable(review) && (
                  <button
                    type="button"
                    className="button secondary"
                    onClick={moveToCurrentReview}
                  >
                    Review current revision
                  </button>
                )}
            </>
          )}
        </section>
      )}
      {dialog && (
        <ConfigurationDialog
          title={`Approve retention for ${kind} revision v${version}`}
          focusTitle
          description="Record this retention decision for the reviewed revision. Its historical configuration remains available."
          close={() => setDialog(undefined)}
          reconcile={reconcile}
        >
          <ApprovalConsent intent={dialog} send={send} saved={reconcile} />
        </ConfigurationDialog>
      )}
    </>
  );
}
