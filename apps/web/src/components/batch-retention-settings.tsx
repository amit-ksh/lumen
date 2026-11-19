"use client";

import { useRef, useState } from "react";
import { skipToken, useQuery } from "@tanstack/react-query";
import {
  Clock01Icon,
  Key01Icon,
  Pulse01Icon,
  RefreshIcon,
} from "@hugeicons/core-free-icons";
import { ApiFailure } from "../lib/api/client";
import {
  ConfigurationConsent,
  ConfigurationDialog,
  useConfigurationFlow,
  useConfigurationGate,
} from "./configuration-dialog";
import { Facts, Reference } from "./investigation-common";
import {
  checkedBatchPreview,
  checkedBatchReceipt,
  checkedBatchRun,
  credentialPreviewRead,
  credentialRunRead,
  heartbeatPreviewRead,
  heartbeatRunRead,
  sendBatchCleanup,
  sessionPreviewRead,
  sessionRunRead,
  type Policy,
  type BatchCleanupIntent,
  type BatchKind,
  type BatchRun,
} from "./retention-intent";
import { useRetentionRead } from "./retention-query";
import { useSession } from "./session-provider";
import { ErrorPanel, Icon, Loading, Time } from "./ui";

const batchCopy = {
  session: {
    field: "expired_session_days",
    preview: sessionPreviewRead,
    run: sessionRunRead,
    icon: Clock01Icon,
    heading: "Browser session retention",
    edit: "Edit browser-session policy",
    description:
      "Cleanup preserves active browser sessions and login audit history.",
    checking: "Checking eligible browser sessions…",
    empty: "No expired sessions are eligible.",
    refresh: "Refresh session preview",
    review: "Review session cleanup",
    approve: "Approve session cleanup",
    reviewDescription:
      "Review one batch of expired browser sessions for this workspace.",
    effect:
      "The server checks eligibility again and permanently removes up to 100 expired browser sessions.",
    consent: "I approve permanent removal of this batch of expired sessions.",
    receipt: "Session cleanup receipt",
    lookup: "Find a cleanup receipt",
  },
  credential: {
    field: "revoked_credential_days",
    preview: credentialPreviewRead,
    run: credentialRunRead,
    icon: Key01Icon,
    heading: "Revoked sensor proof retention",
    edit: "Edit sensor proof policy",
    description:
      "Erasure preserves active sensor credentials, revocation history and evidence references.",
    checking: "Checking eligible revoked sensor proofs…",
    empty: "No revoked sensor proofs are eligible.",
    refresh: "Refresh sensor proof preview",
    review: "Review sensor proof erasure",
    approve: "Approve sensor proof erasure",
    reviewDescription:
      "Review one batch of revoked sensor credentials for this workspace.",
    effect:
      "The server checks eligibility again and permanently erases the stored token hashes and key fingerprints from up to 100 revoked credentials.",
    consent:
      "I approve permanent erasure of this batch of revoked credential proofs.",
    receipt: "Sensor proof erasure receipt",
    lookup: "Find a proof erasure receipt",
  },
  heartbeat: {
    field: "heartbeat_diagnostics_days",
    preview: heartbeatPreviewRead,
    run: heartbeatRunRead,
    icon: Pulse01Icon,
    heading: "Heartbeat diagnostic retention",
    edit: "Edit heartbeat diagnostic policy",
    description:
      "Erasure preserves the latest diagnostics, heartbeat receipts and visibility evidence.",
    checking: "Checking eligible heartbeat diagnostics…",
    empty: "No historical heartbeat diagnostics are eligible.",
    refresh: "Refresh heartbeat preview",
    review: "Review heartbeat diagnostic erasure",
    approve: "Approve heartbeat diagnostic erasure",
    reviewDescription:
      "Review one batch of historical heartbeat diagnostics for this workspace.",
    effect:
      "The server checks eligibility again and permanently clears diagnostics from up to 100 historical heartbeats.",
    consent:
      "I approve permanent erasure of diagnostics from this batch of historical heartbeats.",
    receipt: "Heartbeat diagnostic erasure receipt",
    lookup: "Find a heartbeat erasure receipt",
  },
} as const;

export function BatchRetentionSettings({
  kind,
  policy,
  refreshPolicy,
  editPolicy,
}: {
  kind: BatchKind;
  policy: Policy | undefined;
  refreshPolicy: () => void;
  editPolicy: () => void;
}) {
  const { session, state } = useSession();
  const copy = batchCopy[kind];
  const [dialog, setDialog] = useState<BatchCleanupIntent>();
  const resultHeading = useRef<HTMLHeadingElement>(null);
  const approvalKey = [
    state.epoch,
    state.user?.tenant_id,
    state.user?.id,
    kind + "-retention-approval",
  ];
  // Keep only the current reference in memory across Settings navigation.
  // The session controller clears this cache when authority changes.
  const approval = useQuery<BatchCleanupIntent | null>({
    queryKey: approvalKey,
    queryFn: skipToken,
    gcTime: Infinity,
  }).data;
  const previewQuery = useRetentionRead(
    copy.preview,
    {},
    checkedBatchPreview,
    !!policy,
    kind + "-preview:" + (policy?.version ?? "loading"),
  );
  const receipt = useRetentionRead(
    copy.run,
    { path: { run_id: approval?.reference.id ?? "" } },
    (value, tenant) => {
      if (!approval) throw new ApiFailure("invalid_response", "unknown");
      return checkedBatchRun(value, tenant, kind, approval.reference);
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
  const days = policy?.[copy.field];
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

  async function send(intent: BatchCleanupIntent) {
    const prior = approval;
    session.queries.setQueryData(approvalKey, intent);
    try {
      return await sendBatchCleanup(session, intent);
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
      session.queries.getQueryData<BatchCleanupIntent>(approvalKey)?.reference
        .id === reference
    ) {
      session.queries.setQueryData(approvalKey, null);
    }
  }

  return (
    <section className="panel" aria-label={copy.heading}>
      <div className="panel-heading">
        <div className="retention-heading">
          <Icon icon={copy.icon} size={40} />
          <h2>{copy.heading}</h2>
        </div>
        <button className="button" disabled={!policy} onClick={editPolicy}>
          {copy.edit}
        </button>
      </div>
      <p>{copy.description} Each batch requires a separate approval.</p>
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
        <Loading text={copy.checking} />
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
            <p>More eligible records remain after this batch.</p>
          )}
          {preview.eligible_in_next_batch === 0 && <p>{copy.empty}</p>}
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
          <Icon icon={RefreshIcon} size={18} /> {copy.refresh}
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
                  kind,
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
              {copy.review}
            </button>
          )}
      </div>

      {approval && (
        <div>
          <h3 ref={resultHeading} tabIndex={-1}>
            {copy.receipt}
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

      <ReceiptLookup kind={kind} />

      {dialog && (
        <ConfigurationDialog
          title={copy.approve}
          description={copy.reviewDescription}
          close={() => setDialog(undefined)}
          reconcile={reviewReceipt}
        >
          <BatchCleanupReview
            intent={dialog}
            send={send}
            saved={reviewReceipt}
          />
        </ConfigurationDialog>
      )}
    </section>
  );
}

function BatchCleanupReview({
  intent,
  send,
  saved,
}: {
  intent: BatchCleanupIntent;
  send: (intent: BatchCleanupIntent) => Promise<BatchRun>;
  saved: () => void;
}) {
  const gate = useConfigurationGate();
  const flow = useConfigurationFlow(gate, send, saved, intent);
  const { reference, source } = intent;
  const copy = batchCopy[intent.kind];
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
      <p>{copy.effect} The receipt records the cutoff and count used.</p>
      <ConfigurationConsent
        approvalLabel={copy.consent}
        label={copy.approve}
        pending={flow.pending}
        error={flow.error}
        gate={gate}
      />
    </form>
  );
}

function ReceiptFacts({ value }: { value: BatchRun }) {
  return (
    <Facts
      values={[
        "diagnostics_erased" in value
          ? ["Heartbeats with diagnostics erased", value.diagnostics_erased]
          : "proofs_erased" in value
            ? ["Credential proofs erased", value.proofs_erased]
            : ["Sessions removed", value.sessions_removed],
        ["Policy version", value.policy_version],
        ["Approved by", <Reference key="actor" value={value.approved_by} />],
        ["Cutoff used", <Time key="cutoff" value={value.cutoff_at} />],
        ["Recorded at", <Time key="executed" value={value.executed_at} />],
      ]}
    />
  );
}

function ReceiptLookup({ kind }: { kind: BatchKind }) {
  const copy = batchCopy[kind];
  const [reference, setReference] = useState("");
  const lookup = useRetentionRead(
    copy.run,
    { path: { run_id: reference } },
    (value, tenant) => checkedBatchReceipt(value, tenant, kind, reference),
    !!reference,
    "batch-receipt-lookup",
  );
  return (
    <details>
      <summary>{copy.lookup}</summary>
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
