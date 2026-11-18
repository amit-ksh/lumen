"use client";

import { useRef, useState } from "react";
import { skipToken, useQuery } from "@tanstack/react-query";
import { Clock01Icon, RefreshIcon } from "@hugeicons/core-free-icons";
import { ApiFailure } from "../lib/api/client";
import {
  ConfigurationConsent,
  ConfigurationDialog,
  useConfigurationFlow,
  useConfigurationGate,
} from "./configuration-dialog";
import { Facts, Reference } from "./investigation-common";
import {
  checkedSessionPreview,
  checkedSessionReceipt,
  checkedSessionRun,
  sendSessionCleanup,
  sessionPreviewRead,
  sessionRunRead,
  type Policy,
  type SessionCleanupIntent,
  type SessionRun,
} from "./retention-intent";
import { useRetentionRead } from "./retention-query";
import { useSession } from "./session-provider";
import { ErrorPanel, Icon, Loading, Time } from "./ui";

export function SessionRetentionSettings({
  policy,
  refreshPolicy,
  editPolicy,
}: {
  policy: Policy | undefined;
  refreshPolicy: () => void;
  editPolicy: () => void;
}) {
  const { session, state } = useSession();
  const [dialog, setDialog] = useState<SessionCleanupIntent>();
  const resultHeading = useRef<HTMLHeadingElement>(null);
  const approvalKey = [
    state.epoch,
    state.user?.tenant_id,
    state.user?.id,
    "browser-session-cleanup-approval",
  ];
  // Keep only the current reference in memory across Settings navigation.
  // The session controller clears this cache when authority changes.
  const approval = useQuery<SessionCleanupIntent | null>({
    queryKey: approvalKey,
    queryFn: skipToken,
    gcTime: Infinity,
  }).data;
  const previewQuery = useRetentionRead(
    sessionPreviewRead,
    {},
    checkedSessionPreview,
    !!policy,
    "session-preview:" + (policy?.version ?? "loading"),
  );
  const receipt = useRetentionRead(
    sessionRunRead,
    { path: { run_id: approval?.reference.id ?? "" } },
    (value, tenant) => {
      if (!approval) throw new ApiFailure("invalid_response", "unknown");
      return checkedSessionRun(value, tenant, approval.reference);
    },
    !!approval && !dialog,
  );
  const preview =
    !previewQuery.isFetching && !previewQuery.isError
      ? previewQuery.data
      : undefined;
  const recorded =
    !receipt.isFetching && !receipt.isError ? receipt.data : undefined;
  const missing = !receipt.isFetching && receipt.error?.code === "not_found";
  const days = policy?.expired_session_days;
  const current =
    policy &&
    preview?.policy_version === policy.version &&
    (days == null) === (preview.cutoff_at == null);
  const actorId = state.user?.id;
  const cutoff = preview?.cutoff_at;
  const samePolicy =
    !!approval && policy?.version === approval.reference.policy_version;
  const outdated =
    !!approval &&
    !!policy &&
    policy.version > approval.reference.policy_version;
  const reference = approval?.reference.id;

  function refresh() {
    refreshPolicy();
    void previewQuery.refetch();
  }

  async function send(intent: SessionCleanupIntent) {
    const prior = approval;
    session.queries.setQueryData(approvalKey, intent);
    try {
      return await sendSessionCleanup(session, intent);
    } catch (error) {
      if (
        error instanceof ApiFailure &&
        error.outcome !== "unknown" &&
        prior?.reference.id !== intent.reference.id &&
        session.getSnapshot().epoch === state.epoch
      ) {
        session.queries.setQueryData(approvalKey, prior ?? null);
      }
      throw error;
    }
  }

  function reviewReceipt() {
    setDialog(undefined);
    refresh();
    requestAnimationFrame(() => resultHeading.current?.focus());
  }

  async function clearOutdated() {
    const result = await receipt.refetch();
    if (
      outdated &&
      result.error?.code === "not_found" &&
      session.getSnapshot().epoch === state.epoch &&
      session.queries.getQueryData<SessionCleanupIntent>(approvalKey)?.reference
        .id === reference
    ) {
      session.queries.setQueryData(approvalKey, null);
    }
  }

  return (
    <section className="panel" aria-label="Browser session retention">
      <div className="panel-heading">
        <div className="retention-heading">
          <Icon icon={Clock01Icon} size={40} />
          <h2>Browser session retention</h2>
        </div>
        <button className="button" disabled={!policy} onClick={editPolicy}>
          Edit browser-session policy
        </button>
      </div>
      <p>
        Cleanup preserves active browser sessions and login audit history. Each
        batch requires a separate approval.
      </p>
      {policy && (
        <Facts
          values={[
            [
              "Period",
              days == null
                ? "Disabled"
                : days + (days === 1 ? " day" : " days"),
            ],
            ["Policy version", policy.version],
          ]}
        />
      )}
      {previewQuery.isPending || previewQuery.isFetching ? (
        <Loading text="Checking eligible browser sessions…" />
      ) : previewQuery.isError ? (
        <ErrorPanel error={previewQuery.error} retry={refresh} />
      ) : current && preview?.cutoff_at ? (
        <>
          <Facts
            values={[
              [
                "Eligibility cutoff",
                <Time key="cutoff" value={preview.cutoff_at} />,
              ],
              ["Eligible in next batch", preview.eligible_in_next_batch],
            ]}
          />
          {preview.more_eligible && (
            <p>More eligible sessions remain after this batch.</p>
          )}
          {preview.eligible_in_next_batch === 0 && (
            <p>No expired sessions are eligible.</p>
          )}
        </>
      ) : policy && !current ? (
        <p className="form-notice">
          Refresh the policy and preview together before approval.
        </p>
      ) : null}
      <div className="dialog-actions">
        <button
          className="button secondary"
          onClick={refresh}
          disabled={previewQuery.isFetching}
        >
          <Icon icon={RefreshIcon} size={18} /> Refresh session preview
        </button>
        {(!approval || recorded) &&
          current &&
          days != null &&
          !!preview?.eligible_in_next_batch &&
          cutoff &&
          actorId && (
            <button
              className="button"
              onClick={() =>
                setDialog({
                  kind: "session-cleanup",
                  source: preview,
                  reference: {
                    id: crypto.randomUUID(),
                    approved_by: actorId,
                    policy_version: policy.version,
                    retention_days: days,
                    preview_cutoff_at: cutoff,
                  },
                })
              }
            >
              Review session cleanup
            </button>
          )}
      </div>

      {approval && (
        <div>
          <h3 ref={resultHeading} tabIndex={-1}>
            Session cleanup receipt
          </h3>
          <p>
            Approval reference <Reference value={approval.reference.id} />
          </p>
          {receipt.isPending || receipt.isFetching ? (
            <Loading text="Checking the cleanup receipt…" />
          ) : recorded ? (
            <ReceiptFacts value={recorded} />
          ) : missing ? (
            <p className="form-notice" role="status">
              This approval has no recorded receipt yet.
              {samePolicy && " You can review the same reference again."}
            </p>
          ) : receipt.isError ? (
            <ErrorPanel
              error={receipt.error}
              retry={() => void receipt.refetch()}
            />
          ) : null}
          {missing && (
            <div className="dialog-actions">
              <button
                className="button secondary"
                onClick={() => void receipt.refetch()}
              >
                Check receipt
              </button>
              {current && samePolicy && (
                <button className="button" onClick={() => setDialog(approval)}>
                  Review same approval
                </button>
              )}
              {outdated && (
                <button className="button" onClick={() => void clearOutdated()}>
                  Check and clear outdated review
                </button>
              )}
            </div>
          )}
        </div>
      )}

      <SessionReceiptLookup />

      {dialog && (
        <ConfigurationDialog
          title="Approve session cleanup"
          description="Review one batch of expired browser sessions for this workspace."
          close={() => setDialog(undefined)}
          reconcile={reviewReceipt}
        >
          <SessionCleanupReview
            intent={dialog}
            send={send}
            saved={reviewReceipt}
          />
        </ConfigurationDialog>
      )}
    </section>
  );
}

function SessionCleanupReview({
  intent,
  send,
  saved,
}: {
  intent: SessionCleanupIntent;
  send: (intent: SessionCleanupIntent) => Promise<SessionRun>;
  saved: () => void;
}) {
  const gate = useConfigurationGate();
  const flow = useConfigurationFlow(gate, send, saved, intent);
  const { reference, source } = intent;
  return (
    <form onSubmit={(event) => void flow.publish(event)}>
      <Facts
        values={[
          [
            "Approval reference",
            <Reference key="reference" value={reference.id} />,
          ],
          ["Policy version", reference.policy_version],
          [
            "Retention period",
            reference.retention_days +
              (reference.retention_days === 1 ? " day" : " days"),
          ],
          ["Preview cutoff", <Time key="cutoff" value={source.cutoff_at} />],
          ["Eligible at preview", source.eligible_in_next_batch],
        ]}
      />
      <p>
        The server checks eligibility again and permanently removes up to 100
        expired browser sessions. The receipt records the cutoff and count used.
      </p>
      <ConfigurationConsent
        approvalLabel="I approve permanent removal of this batch of expired sessions."
        label="Approve session cleanup"
        pending={flow.pending}
        error={flow.error}
        gate={gate}
      />
    </form>
  );
}

function ReceiptFacts({ value }: { value: SessionRun }) {
  return (
    <Facts
      values={[
        ["Sessions removed", value.sessions_removed],
        ["Policy version", value.policy_version],
        ["Approved by", <Reference key="actor" value={value.approved_by} />],
        ["Cutoff used", <Time key="cutoff" value={value.cutoff_at} />],
        ["Recorded at", <Time key="executed" value={value.executed_at} />],
      ]}
    />
  );
}

function SessionReceiptLookup() {
  const [reference, setReference] = useState("");
  const lookup = useRetentionRead(
    sessionRunRead,
    { path: { run_id: reference } },
    (value, tenant) => checkedSessionReceipt(value, tenant, reference),
    !!reference,
    "session-receipt-lookup",
  );
  return (
    <details>
      <summary>Find a cleanup receipt</summary>
      <p>
        Check an unconfirmed approval reference before approving another batch.
      </p>
      <form
        onSubmit={(event) => {
          event.preventDefault();
          const value = String(
            new FormData(event.currentTarget).get("reference"),
          ).toLowerCase();
          if (value === reference) void lookup.refetch();
          else setReference(value);
        }}
      >
        <label>
          Cleanup approval reference
          <input
            name="reference"
            autoComplete="off"
            spellCheck={false}
            required
            minLength={36}
            maxLength={36}
            pattern="[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}"
          />
        </label>
        <button
          className="button secondary"
          disabled={!!reference && lookup.isFetching}
        >
          Look up receipt
        </button>
      </form>
      {reference &&
        (lookup.isPending || lookup.isFetching ? (
          <Loading text="Looking up the cleanup receipt…" />
        ) : lookup.isError ? (
          <>
            {lookup.error.code === "not_found" && (
              <p role="status">
                An unconfirmed request may still finish. Check this reference
                again before approving another batch.
              </p>
            )}
            <ErrorPanel
              error={lookup.error}
              retry={() => void lookup.refetch()}
            />
          </>
        ) : (
          <div aria-live="polite">
            <p>
              Recorded receipt <Reference value={lookup.data.id} />
            </p>
            <ReceiptFacts value={lookup.data} />
          </div>
        ))}
    </details>
  );
}
