"use client";

import { skipToken, useQuery } from "@tanstack/react-query";
import { useEffect, useMemo, useRef, useState } from "react";
import { ApiFailure } from "../lib/api/client.ts";
import {
  checkedEpochAudit,
  checkedEpochReceipt,
  epochAuditDetail,
  epochAuditList,
  epochReceiptRead,
  epochSealAction,
  epochSealResource,
  reviewedEpochSeal,
  sendEpochSeal,
  type EpochPreview,
  type EpochSealAttempt,
  type EpochSealIntent,
  type EpochReceipt,
} from "./audit-epoch-seal-intent.ts";
import { checkedAuditPage } from "./audit-read.ts";
import {
  ConfigurationConsent,
  ConfigurationDialog,
  useConfigurationFlow,
  useConfigurationGate,
} from "./configuration-dialog";
import { Facts, Reference } from "./investigation-common";
import { useSession } from "./session-provider";
import { ActionError, Loading, Time } from "./ui";

const discoveryFilters = {
  action: epochSealAction,
  resource_type: epochSealResource,
  limit: 2,
} as const;

export function AuditEpochSealWorkflow({
  preview,
  clearPreview,
}: {
  preview?: EpochPreview;
  clearPreview: () => void;
}) {
  const { session, state } = useSession();
  const scope = useMemo(
    () => [state.epoch, state.user?.tenant_id, state.user?.id] as const,
    [state.epoch, state.user?.tenant_id, state.user?.id],
  );
  const attemptKey = useMemo(
    () => [...scope, "audit-epoch-seal-attempt"] as const,
    [scope],
  );
  const attempt = useQuery<EpochSealAttempt | null>({
    queryKey: attemptKey,
    queryFn: skipToken,
    gcTime: Infinity,
  }).data;
  const tenant = state.user?.tenant_id ?? "";
  const admin = state.status === "ready" && state.user?.role === "admin";
  const [dialog, setDialog] = useState<EpochSealIntent>();
  const [preparing, setPreparing] = useState(false);
  const [problem, setProblem] = useState<unknown>();
  const panel = useRef<HTMLElement>(null);
  const previewRef = useRef(preview);
  useEffect(() => {
    previewRef.current = preview;
  }, [preview]);
  const discovery = useQuery({
    queryKey: [...scope, "audit-epoch-seal-discovery"],
    enabled: admin && !attempt,
    queryFn: async ({ signal }) => {
      if (!admin || session.getSnapshot() !== state)
        throw new ApiFailure("session_changed", "not_sent");
      const result = checkedAuditPage(
        await session.request(
          epochAuditList,
          { query: discoveryFilters },
          signal,
        ),
        tenant,
        discoveryFilters,
      );
      const [event] = result.items;
      if (result.items.length > 1 || result.next_cursor !== null)
        throw new ApiFailure("invalid_response", "unknown");
      return event ?? null;
    },
  });
  const discovered = discovery.data;
  const intent = attempt?.intent;
  const operationId = intent?.operationId ?? discovered?.resource_id;
  const evidence = useQuery({
    queryKey: [
      ...scope,
      "audit-epoch-seal-evidence",
      operationId,
      intent?.preview.seal_plan_sha256,
    ],
    enabled: admin && !!operationId && attempt?.phase !== "sending",
    queryFn: async ({ signal }) => {
      if (!admin || !operationId || session.getSnapshot() !== state)
        throw new ApiFailure("session_changed", "not_sent");
      const receipt = await checkedEpochReceipt(
        await session.request(
          epochReceiptRead,
          { path: { operation_id: operationId } },
          signal,
        ),
        tenant,
        operationId,
        intent,
      );
      if (
        discovered &&
        !intent &&
        (receipt.audit_id !== discovered.id ||
          receipt.actor_id !== discovered.actor_id)
      )
        throw new ApiFailure("invalid_response", "unknown");
      const audit = await session
        .request(
          epochAuditDetail,
          { path: { event_id: receipt.audit_id } },
          signal,
        )
        .catch((error: unknown) => {
          if (error instanceof ApiFailure && error.code === "not_found")
            throw new ApiFailure("invalid_response", "unknown");
          throw error;
        });
      const verified = await checkedEpochAudit(audit, receipt);
      if (session.getSnapshot() !== state)
        throw new ApiFailure("session_changed", "not_sent");
      return verified;
    },
  });
  const missingReceipt =
    evidence.error instanceof ApiFailure && evidence.error.code === "not_found";
  const verified =
    evidence.isSuccess && !evidence.isFetching ? evidence.data : undefined;
  useEffect(() => {
    if (attempt?.phase === "verify" && (verified || evidence.isError))
      panel.current?.focus();
  }, [attempt?.phase, verified, evidence.isError]);

  function refreshAuditPage() {
    void session.queries.invalidateQueries({
      predicate: ({ queryKey }) =>
        queryKey[0] === scope[0] &&
        queryKey[1] === scope[1] &&
        queryKey[2] === scope[2] &&
        queryKey[3] === epochAuditList,
    });
  }

  function verifyOperation(intent: EpochSealIntent) {
    session.queries.setQueryData<EpochSealAttempt>(attemptKey, {
      intent,
      phase: "verify",
    });
    setDialog(undefined);
    refreshAuditPage();
  }

  async function review() {
    if (!preview || !admin || preparing || attempt || discovered) return;
    setPreparing(true);
    setProblem(undefined);
    try {
      const intent = await reviewedEpochSeal(
        state,
        preview,
        crypto.randomUUID(),
      );
      if (
        session.getSnapshot() === state &&
        previewRef.current === preview &&
        !session.queries.getQueryData(attemptKey)
      )
        setDialog(intent);
    } catch (error) {
      if (session.getSnapshot() === state) setProblem(error);
    } finally {
      setPreparing(false);
    }
  }

  async function send(intent: EpochSealIntent) {
    if (
      session.getSnapshot() !== state ||
      session.queries.getQueryData(attemptKey)
    )
      throw new ApiFailure("conflict", "not_sent");
    session.queries.setQueryData<EpochSealAttempt>(attemptKey, {
      intent,
      phase: "sending",
    });
    try {
      const result = await sendEpochSeal(session, intent, previewRef.current);
      if (session.getSnapshot() === state) verifyOperation(intent);
      return result;
    } catch (error) {
      if (session.getSnapshot() === state) {
        if (error instanceof ApiFailure && error.outcome !== "unknown") {
          session.queries.setQueryData(attemptKey, null);
          refreshAuditPage();
          void discovery.refetch();
          clearPreview();
        } else {
          verifyOperation(intent);
        }
      }
      throw error;
    }
  }

  async function reviewFresh() {
    const pinned = session.queries.getQueryData<EpochSealAttempt>(attemptKey);
    if (
      session.getSnapshot() !== state ||
      pinned?.phase !== "verify" ||
      !missingReceipt
    )
      return;
    const observed = await discovery.refetch();
    if (
      !observed.isSuccess ||
      session.getSnapshot() !== state ||
      session.queries.getQueryData(attemptKey) !== pinned
    )
      return;
    if (observed.data?.resource_id === pinned.intent.operationId) {
      await evidence.refetch();
      return;
    }
    session.queries.setQueryData(attemptKey, null);
    clearPreview();
    refreshAuditPage();
  }

  if (!admin) return null;
  return (
    <>
      {preview?.seal_execution_available &&
        !operationId &&
        discovery.isSuccess && (
          <div className="case-actions">
            <button
              className="button secondary"
              type="button"
              disabled={preparing}
              onClick={() => void review()}
            >
              Review audit epoch seal
            </button>
            {!!problem && <ActionError error={problem} />}
          </div>
        )}
      {!attempt && discovery.isError && (
        <button
          className="button secondary"
          type="button"
          onClick={() => void discovery.refetch()}
        >
          Check for a recorded audit seal
        </button>
      )}
      {operationId && (
        <section
          ref={panel}
          className="panel audit-check-result"
          tabIndex={-1}
          aria-label="Audit epoch seal receipt"
        >
          {verified ? (
            <SealReceipt value={verified} />
          ) : evidence.isError && !evidence.isFetching ? (
            <>
              <p role="alert">
                Audit epoch seal could not be verified.{" "}
                {evidence.error instanceof ApiFailure
                  ? evidence.error.message
                  : "The receipt evidence could not be checked."}
              </p>
              <Facts
                values={[
                  [
                    "Seal operation ID",
                    <Reference key="operation" value={operationId} />,
                  ],
                ]}
              />
              <div className="case-actions">
                <button
                  className="button secondary"
                  type="button"
                  onClick={() => void evidence.refetch()}
                >
                  Check seal receipt
                </button>
                {attempt?.phase === "verify" && missingReceipt && (
                  <button
                    className="button secondary"
                    type="button"
                    disabled={discovery.isFetching}
                    onClick={() => void reviewFresh()}
                  >
                    Review a fresh audit epoch plan
                  </button>
                )}
              </div>
            </>
          ) : (
            <Loading
              text={
                attempt?.phase === "sending"
                  ? "Recording the confirmed audit epoch…"
                  : "Checking the exact seal receipt and audit entry…"
              }
            />
          )}
        </section>
      )}
      {dialog && (
        <ConfigurationDialog
          title="Seal audit epoch"
          focusTitle
          eyebrow="Administrator audit confirmation"
          description="Record the reviewed audit prefix and its linked history in the synthetic test workspace. The seal preserves the current audit entries."
          close={() => setDialog(undefined)}
          reconcile={() => setDialog(undefined)}
        >
          <SealConsent
            intent={dialog}
            send={send}
            close={() => setDialog(undefined)}
          />
        </ConfigurationDialog>
      )}
    </>
  );
}

function SealConsent({
  intent,
  send,
  close,
}: {
  intent: EpochSealIntent;
  send: (intent: EpochSealIntent) => Promise<EpochReceipt>;
  close: () => void;
}) {
  const gate = useConfigurationGate();
  const flow = useConfigurationFlow(gate, send, close, intent);
  const { prefix, verification } = intent.preview;
  return (
    <form className="hold-approval" onSubmit={flow.publish}>
      <Facts
        values={[
          [
            "Seal operation ID",
            <Reference key="operation" value={intent.operationId} />,
          ],
          ["Minimum entry age (days)", intent.preview.retention_days],
          ["Eligible through sequence", prefix.through_sequence],
          [
            "Eligible through hash",
            <Reference key="through" value={prefix.through_hash} />,
          ],
          ["Observed head sequence", verification.head_sequence],
          [
            "Observed head hash",
            <Reference key="head" value={verification.head_hash} />,
          ],
          [
            "Linked history fingerprint",
            <Reference key="dependency" value={prefix.dependency_sha256} />,
          ],
          [
            "Plan fingerprint",
            <Reference key="plan" value={intent.preview.seal_plan_sha256} />,
          ],
        ]}
      />
      <ConfigurationConsent
        gate={gate}
        pending={flow.pending}
        error={flow.error}
        label="Record audit epoch seal"
        approvalLabel="I confirm sealing this exact audit prefix."
      />
    </form>
  );
}

function SealReceipt({ value }: { value: EpochReceipt }) {
  return (
    <>
      <h2>Verified audit epoch seal</h2>
      <p role="status">Audit epoch seal recorded.</p>
      <Facts
        values={[
          ["Seal operation ID", <Reference key="operation" value={value.id} />],
          ["Audit entry ID", <Reference key="audit" value={value.audit_id} />],
          ["Recorded by", <Reference key="actor" value={value.actor_id} />],
          ["Seal check time", <Time key="checked" value={value.checked_at} />],
          ["Eligible through sequence", value.through_sequence],
          [
            "Eligible through hash",
            <Reference key="through" value={value.through_hash} />,
          ],
          ["Original head sequence", value.head_sequence],
          [
            "Original head hash",
            <Reference key="head" value={value.head_hash} />,
          ],
          [
            "Linked history fingerprint",
            <Reference key="dependency" value={value.dependency_sha256} />,
          ],
          [
            "Plan fingerprint",
            <Reference key="plan" value={value.plan_sha256} />,
          ],
        ]}
      />
    </>
  );
}
