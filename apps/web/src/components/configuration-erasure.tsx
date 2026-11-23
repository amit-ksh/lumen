"use client";

import { useEffect, useRef, useState, type ReactNode } from "react";
import { skipToken, useQuery } from "@tanstack/react-query";
import { Archive01Icon } from "@hugeicons/core-free-icons";
import { ApiFailure } from "../lib/api/client";
import {
  ConfigurationConsent,
  ConfigurationDialog,
  useConfigurationFlow,
  useConfigurationGate,
} from "./configuration-dialog";
import {
  checkedErasurePlan,
  checkedErasureReceipt,
  configurationErasurePlanRead,
  configurationErasureReceiptRead,
  sendConfigurationErasure,
  type ConfigurationErasureIntent,
  type ConfigurationErasurePlan,
  type ConfigurationErasureReceipt,
  type RevisionIdentity,
} from "./configuration-erasure-intent";
import type {
  ConfigurationApproval,
  ConfigurationReview,
} from "./configuration-retention-intent";
import { Facts, Reference } from "./investigation-common";
import { useRetentionRead } from "./retention-query";
import { useSession } from "./session-provider";
import { ErrorPanel, Icon, Loading, Time } from "./ui";

function ReplayWindow({
  window,
}: {
  window: ConfigurationErasurePlan["selection_window"];
}) {
  if (!window) return <span>No historical selection window</span>;
  return (
    <span>
      <Time value={window.start} /> to before <Time value={window.until} />
    </span>
  );
}

function PlanFacts({ plan }: { plan: ConfigurationErasurePlan }) {
  return (
    <Facts
      values={[
        [
          "Approved revision",
          <Reference key="revision" value={plan.revision_id} />,
        ],
        [
          "Retention approval",
          <Reference key="approval" value={plan.approval_id} />,
        ],
        ["Policy version", plan.policy_version],
        ["Baseline peer records", plan.peer_rows],
        ["Baseline service records", plan.service_rows],
        [
          "Replay interval",
          <ReplayWindow key="window" window={plan.selection_window} />,
        ],
      ]}
    />
  );
}

function ErasureConfirmation({
  intent,
  send,
  saved,
}: {
  intent: ConfigurationErasureIntent;
  send: (
    value: ConfigurationErasureIntent,
  ) => Promise<ConfigurationErasureReceipt>;
  saved: (value: ConfigurationErasureReceipt) => void;
}) {
  const gate = useConfigurationGate();
  const flow = useConfigurationFlow(gate, send, saved, intent);
  return (
    <form className="hold-approval" onSubmit={flow.publish}>
      <PlanFacts plan={intent.plan} />
      <Facts
        values={[
          [
            "Operation reference",
            <Reference key="operation" value={intent.operationId} />,
          ],
        ]}
      />
      <ConfigurationConsent
        gate={gate}
        pending={flow.pending}
        error={flow.error}
        label="Remove configuration content"
        approvalLabel="I confirm removal of the content for this exact revision."
      />
    </form>
  );
}

export function ConfigurationErasureControl({
  approval,
  review,
  scope,
  onErased,
}: {
  approval: ConfigurationApproval;
  review: ConfigurationReview;
  scope: RevisionIdentity;
  onErased: (value: ConfigurationErasureReceipt) => void;
}) {
  const { session, state } = useSession();
  const actor = state.user?.id ?? "";
  const key = [
    state.epoch,
    state.user?.tenant_id,
    actor,
    "configuration-erasure-attempt",
    scope.kind,
    scope.revisionId,
  ];
  const attempt = useQuery<ConfigurationErasureIntent | null>({
    queryKey: key,
    queryFn: skipToken,
    gcTime: Infinity,
  }).data;
  const [expanded, setExpanded] = useState(!!attempt);
  const [dialog, setDialog] = useState<ConfigurationErasureIntent>();
  const [lookup, setLookup] = useState<
    { pending: true } | { error: unknown }
  >();
  const result = useRef<HTMLDivElement>(null);
  const mounted = useRef(false);
  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
    };
  }, []);
  const plan = useRetentionRead(
    configurationErasurePlanRead,
    { path: { operation_id: approval.id } },
    (value, tenant) =>
      checkedErasurePlan(value, tenant, scope, approval, review),
    expanded && !attempt,
    [
      "configuration-erasure-plan",
      scope.kind,
      scope.parentId,
      scope.revisionId,
    ].join(":"),
  );
  const current = plan.isFetching || plan.isError ? undefined : plan.data;

  function saved(value: ConfigurationErasureReceipt) {
    session.queries.setQueryData(key, null);
    setDialog(undefined);
    onErased(value);
  }

  async function send(value: ConfigurationErasureIntent) {
    if (session.getSnapshot() !== state || session.queries.getQueryData(key))
      throw new ApiFailure("conflict", "not_sent");
    session.queries.setQueryData(key, value);
    try {
      return await sendConfigurationErasure(session, scope, value, current);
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

  async function checkReceipt() {
    const requested =
      session.queries.getQueryData<ConfigurationErasureIntent>(key);
    if (
      !requested ||
      state.user?.role !== "admin" ||
      session.getSnapshot() !== state
    )
      return;
    setLookup({ pending: true });
    try {
      const receipt = await session.request(configurationErasureReceiptRead, {
        path: { operation_id: requested.operationId },
      });
      const value = checkedErasureReceipt(
        receipt,
        state.user.tenant_id,
        scope,
        requested.operationId,
        requested,
      );
      if (mounted.current && session.getSnapshot() === state) saved(value);
    } catch (error) {
      if (mounted.current && session.getSnapshot() === state)
        setLookup({ error });
    }
  }

  function reconcile() {
    setDialog(undefined);
    if (session.queries.getQueryData(key)) void checkReceipt();
    else void plan.refetch();
  }

  useEffect(() => {
    if (lookup && "error" in lookup) result.current?.focus();
  }, [lookup]);

  return (
    <>
      <button
        type="button"
        className="button secondary"
        aria-expanded={expanded}
        onClick={() => setExpanded(!expanded)}
      >
        Review configuration removal
      </button>
      {expanded &&
        (attempt ? (
          <div ref={result} tabIndex={-1}>
            <p role="status">
              {lookup && "pending" in lookup
                ? "Checking operation "
                : "Removal operation "}
              <Reference value={attempt.operationId} />
            </p>
            {lookup && "error" in lookup && (
              <ErrorPanel
                error={lookup.error}
                retry={() => void checkReceipt()}
              />
            )}
            {!lookup && !dialog && (
              <button
                type="button"
                className="button secondary"
                onClick={() => void checkReceipt()}
              >
                Check removal receipt
              </button>
            )}
            {lookup &&
              "error" in lookup &&
              lookup.error instanceof ApiFailure &&
              lookup.error.code === "not_found" && (
                <button
                  type="button"
                  className="button secondary"
                  onClick={() => {
                    session.queries.setQueryData(key, null);
                    setLookup(undefined);
                    void plan.refetch();
                  }}
                >
                  Review current removal plan
                </button>
              )}
          </div>
        ) : plan.isPending || plan.isFetching ? (
          <Loading text="Checking the configuration removal plan…" />
        ) : plan.isError ? (
          <ErrorPanel error={plan.error} retry={() => void plan.refetch()} />
        ) : (
          <div>
            <PlanFacts plan={plan.data} />
            {plan.data.execution_available ? (
              <button
                type="button"
                className="button"
                onClick={() =>
                  setDialog({
                    actor,
                    plan: plan.data,
                    operationId: crypto.randomUUID(),
                    approvedAt: approval.approved_at,
                  })
                }
              >
                Confirm removal
              </button>
            ) : (
              <p className="muted">
                Removal is available in the isolated test workspace.
              </p>
            )}
          </div>
        ))}
      {dialog && (
        <ConfigurationDialog
          title={
            "Remove " + scope.kind + " revision v" + scope.version + " content"
          }
          focusTitle
          close={() => setDialog(undefined)}
          reconcile={reconcile}
          description="This permanently removes the reviewed configuration content. The revision history, receipt and replay protection are retained."
        >
          <ErasureConfirmation intent={dialog} send={send} saved={saved} />
        </ConfigurationDialog>
      )}
    </>
  );
}

export function ErasedConfiguration({
  scope,
  operationId,
  autoOpen = false,
  children,
}: {
  scope: RevisionIdentity;
  operationId: string | null;
  autoOpen?: boolean;
  children?: ReactNode;
}) {
  const [open, setOpen] = useState(autoOpen);
  const { state } = useSession();
  const result = useRef<HTMLDivElement>(null);
  const reference = operationId ?? "";
  const receipt = useRetentionRead(
    configurationErasureReceiptRead,
    { path: { operation_id: reference } },
    (value, tenant) => checkedErasureReceipt(value, tenant, scope, reference),
    !!reference && open,
    [
      "configuration-erasure-receipt",
      scope.kind,
      scope.parentId,
      scope.revisionId,
    ].join(":"),
  );
  useEffect(() => {
    if (autoOpen && receipt.isSuccess && !receipt.isFetching)
      result.current?.focus();
  }, [autoOpen, receipt.isSuccess, receipt.isFetching]);

  return (
    <div className="historical-policy">
      <div className="retention-heading">
        <Icon icon={Archive01Icon} size={36} />
        <strong>Configuration content removed</strong>
      </div>
      {children}
      {operationId && state.user?.role === "admin" && (
        <details
          open={open}
          onToggle={(event) => setOpen(event.currentTarget.open)}
        >
          <summary>Review removal receipt</summary>
          {open &&
            (receipt.isFetching || receipt.isPending ? (
              <Loading text="Checking the configuration removal receipt…" />
            ) : receipt.isError ? (
              <ErrorPanel
                error={receipt.error}
                retry={() => void receipt.refetch()}
              />
            ) : (
              <div
                ref={result}
                tabIndex={-1}
                role="group"
                aria-label={
                  scope.kind +
                  " revision v" +
                  scope.version +
                  " removal receipt"
                }
              >
                <p role="status">Configuration removal verified.</p>
                <Facts
                  values={[
                    [
                      "Operation reference",
                      <Reference key="operation" value={receipt.data.id} />,
                    ],
                    [
                      "Removed at",
                      <Time key="time" value={receipt.data.erased_at} />,
                    ],
                    [
                      "Baseline peer records removed",
                      receipt.data.removed_peer_rows,
                    ],
                    [
                      "Baseline service records removed",
                      receipt.data.removed_service_rows,
                    ],
                    [
                      "Protected replay interval",
                      <ReplayWindow
                        key="window"
                        window={receipt.data.selection_window}
                      />,
                    ],
                  ]}
                />
              </div>
            ))}
        </details>
      )}
    </div>
  );
}
