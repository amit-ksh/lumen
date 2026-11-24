"use client";

import { useEffect, useRef, useState, type FormEvent } from "react";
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
  BackButton,
  Facts,
  kindLabels,
  Reference,
} from "./investigation-common";
import {
  checkedReceipt,
  checkedReview,
  expiryRead,
  matchesApproval,
  retiredRead,
  retireWrite,
  type Approval,
  type Receipt,
  type Review,
  type Target,
} from "./investigation-retirement-intent";
import { useRetentionRead } from "./retention-query";
import { useSession } from "./session-provider";
import { ErrorPanel, Icon, Loading, Time } from "./ui";

const states: Record<Review["timing"], string> = {
  age_reached: "Eligible for retirement",
  age_not_reached: "Retention period has not elapsed",
  held: "Protected by an active hold",
  not_resolved: "Human resolution required",
  closure_unverified: "Human closure could not be verified",
  policy_disabled: "Investigation retention is disabled",
};
const uuid =
  "[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}";
type Submission = { target: Target; approval: Approval };
type Lookup = Target & { operation: string };

function ReceiptFacts({
  value,
  heading: Heading = "h3",
}: {
  value: Receipt;
  heading?: "h2" | "h3";
}) {
  return (
    <div>
      <Heading>Retirement receipt</Heading>
      <Facts
        values={[
          ["Investigation type", kindLabels[value.kind]],
          [
            "Investigation reference",
            <Reference key="id" value={value.incident_id} />,
          ],
          [
            "Operation reference",
            <Reference key="op" value={value.operation_id} />,
          ],
          ["Approved by", <Reference key="actor" value={value.approved_by} />],
          ["Retired at", <Time key="time" value={value.retired_at} />],
          [
            "Reviewed age basis",
            <Time key="basis" value={value.age_basis_at} />,
          ],
          [
            "Retention period",
            value.retention_days +
              (value.retention_days === 1 ? " day" : " days"),
          ],
          ["Policy version", value.policy_version],
          ["Investigation version", value.investigation_version],
          ["Hold revision", value.hold_version],
        ]}
      />
    </div>
  );
}

function useReceipt(
  target: Target,
  operation: string,
  expected?: Approval,
  enabled = true,
) {
  return useRetentionRead(
    retiredRead,
    {
      path: { incident_id: target.id, operation_id: operation },
      query: { kind: target.kind },
    },
    (v, t) => checkedReceipt(v, t, target, operation, expected),
    !!operation && enabled,
    expected ? "reviewed-retirement-receipt" : "retirement-receipt",
  );
}

export function RetirementLookup() {
  const { session, state } = useSession();
  const [selected, setSelected] = useState<Lookup>();
  const attempts = session.queries
    .getQueriesData<Submission | null>({
      queryKey: [
        state.epoch,
        state.user?.tenant_id,
        state.user?.id,
        "retirement-attempt",
      ],
    })
    .flatMap(([, v]) => (v ? [v] : []));
  const known = attempts.find(
    ({ target, approval }) =>
      selected?.id === target.id &&
      selected.kind === target.kind &&
      selected.operation === approval.body.operation_id,
  );
  const result = useReceipt(
    selected ?? { kind: "manual", id: "" },
    selected?.operation ?? "",
    known?.approval,
  );
  const recent = attempts.slice(-5).reverse();
  function lookup(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const fields = new FormData(event.currentTarget);
    const kind = fields.get("kind");
    if (
      kind !== "manual" &&
      kind !== "sensor" &&
      kind !== "network" &&
      kind !== "signal"
    )
      return;
    const next = {
      kind,
      id: String(fields.get("case")).toLowerCase(),
      operation: String(fields.get("operation")).toLowerCase(),
    } as Lookup;
    if (
      selected?.id === next.id &&
      selected.kind === next.kind &&
      selected.operation === next.operation
    )
      void result.refetch();
    else setSelected(next);
  }
  return (
    <details>
      <summary>Find a retirement receipt</summary>
      <p>
        Use the references from the approval even after the investigation leaves
        the active list.
      </p>
      <form onSubmit={lookup} onChange={() => setSelected(undefined)}>
        <div className="filter-grid">
          <label>
            Investigation type
            <select name="kind" defaultValue="manual">
              {(["manual", "network", "sensor", "signal"] as const).map((k) => (
                <option key={k} value={k}>
                  {kindLabels[k]}
                </option>
              ))}
            </select>
          </label>
          <label>
            Investigation reference
            <input required name="case" pattern={uuid} maxLength={36} />
          </label>
          <label>
            Retirement operation reference
            <input required name="operation" pattern={uuid} maxLength={36} />
          </label>
        </div>
        <button className="button secondary">Look up retirement receipt</button>
      </form>
      {recent.length > 0 && (
        <div>
          <h3>Recent approval references</h3>
          {recent.map(({ target, approval }) => (
            <button
              key={approval.body.operation_id}
              className="button secondary"
              onClick={() =>
                setSelected({
                  ...target,
                  operation: approval.body.operation_id,
                })
              }
            >
              {kindLabels[target.kind]} ·{" "}
              <Reference value={approval.body.operation_id} />
            </button>
          ))}
        </div>
      )}
      {selected &&
        (result.isFetching || result.isPending ? (
          <Loading text="Checking retirement receipt…" />
        ) : result.isError ? (
          <ErrorPanel
            error={result.error}
            retry={() => void result.refetch()}
          />
        ) : (
          <ReceiptFacts value={result.data} />
        ))}
    </details>
  );
}

function Consent({
  approval,
  target,
  title,
  send,
  saved,
}: {
  approval: Approval;
  target: Target;
  title?: string;
  send: (a: Approval) => Promise<Receipt>;
  saved: (r: Receipt) => void;
}) {
  const gate = useConfigurationGate();
  const flow = useConfigurationFlow(gate, send, saved, approval);
  return (
    <form className="hold-approval" onSubmit={flow.publish}>
      <Facts
        values={[
          ["Investigation", title ?? kindLabels[target.kind]],
          ["Investigation type", kindLabels[target.kind]],
          [
            "Investigation reference",
            <Reference key="case" value={target.id} />,
          ],
          [
            "Operation reference",
            <Reference key="op" value={approval.body.operation_id} />,
          ],
          [
            "Retention period",
            approval.days + (approval.days === 1 ? " day" : " days"),
          ],
          [
            "Age basis",
            <Time key="basis" value={approval.body.age_basis_at} />,
          ],
          ["Investigation version", approval.body.investigation_version],
          ["Policy version", approval.body.policy_version],
          ["Hold revision", approval.body.hold_version],
        ]}
      />
      <p>
        Approval permanently removes notes, manual alert links and
        human-authored case text, and hides this case from active
        investigations. Original detection evidence, hold decisions and the
        audit receipt remain. Backups and exported copies have separate
        retention policies.
      </p>
      <ConfigurationConsent
        gate={gate}
        error={flow.error}
        pending={flow.pending}
        label="Retire content"
        approvalLabel="I approve permanent removal of this investigation’s human-authored content."
      />
    </form>
  );
}

export function InvestigationRetirement({
  dispatched,
  target,
  title,
  back,
}: {
  target: Target;
  title?: string;
  back: () => void;
  dispatched: () => void;
}) {
  const { session, state } = useSession();
  const actor = state.user?.id ?? "";
  const tenant = state.user?.tenant_id ?? "";
  const key = [
    state.epoch,
    tenant,
    actor,
    "retirement-attempt",
    target.kind,
    target.id,
  ];
  const prior = useQuery<Submission | null>({
    queryKey: key,
    queryFn: skipToken,
    gcTime: Infinity,
  }).data?.approval;
  const [dialog, setDialog] = useState<Approval>();
  const heading = useRef<HTMLHeadingElement>(null);
  const outcome = useRef<HTMLDivElement>(null);
  const focusResult = useRef(false);
  useEffect(() => {
    heading.current?.focus();
  }, []);
  const receipt = useReceipt(
    target,
    prior?.body.operation_id ?? "",
    prior,
    !dialog,
  );
  const missing =
    !!prior &&
    !receipt.isFetching &&
    receipt.isError &&
    receipt.error.code === "not_found";
  const current = useRetentionRead(
    expiryRead,
    { path: { incident_id: target.id }, query: { kind: target.kind } },
    (v, t) => checkedReview(v, t, target),
    !prior || missing || !!dialog,
    "investigation-retirement-review",
  );
  const view =
    !current.isFetching && !current.isError ? current.data : undefined;
  const ready =
    view?.timing === "age_reached" &&
    view.retention_age_basis_at !== null &&
    view.retention_days !== null;
  const receiptVisible =
    !!prior && !dialog && !receipt.isFetching && !receipt.isPending;
  useEffect(() => {
    if (focusResult.current && receiptVisible) {
      outcome.current?.focus();
      focusResult.current = false;
    }
  }, [receiptVisible]);
  function prepare() {
    if (
      !view ||
      !ready ||
      !view.retention_age_basis_at ||
      view.retention_days === null
    )
      return;
    if (prior && (!missing || !matchesApproval(view, prior))) return;
    setDialog(
      prior ?? {
        actor,
        days: view.retention_days,
        body: {
          confirm_content_retirement: true,
          operation_id: crypto.randomUUID(),
          policy_version: view.policy_version,
          investigation_version: view.investigation_version,
          hold_version: view.hold_version,
          age_basis_at: view.retention_age_basis_at,
        },
      },
    );
  }
  async function send(approval: Approval) {
    if (
      session.getSnapshot() !== state ||
      state.user?.role !== "admin" ||
      approval.actor !== actor
    )
      throw new ApiFailure("session_changed", "not_sent");
    const existing = session.queries.getQueryData<Submission | null>(key);
    if (
      !view ||
      !matchesApproval(view, approval) ||
      (existing &&
        existing.approval.body.operation_id !== approval.body.operation_id)
    )
      throw new ApiFailure("conflict", "not_sent");
    session.queries.setQueryData<Submission>(key, { target, approval });
    dispatched();
    try {
      const result = await session.request(retireWrite, {
        path: { incident_id: target.id },
        query: { kind: target.kind },
        body: approval.body,
      });
      return checkedReceipt(
        result,
        tenant,
        target,
        approval.body.operation_id,
        approval,
      );
    } catch (error) {
      if (
        !existing &&
        session.getSnapshot() === state &&
        error instanceof ApiFailure &&
        error.outcome !== "unknown"
      )
        session.queries.setQueryData(key, null);
      throw error;
    }
  }
  function reconcile() {
    setDialog(undefined);
    focusResult.current = true;
    void session.queries.invalidateQueries({ refetchType: "none" });
    if (prior) void receipt.refetch();
    else void current.refetch();
  }
  return (
    <>
      <BackButton label="Back to investigations" back={back} />
      <section
        className="panel investigation-hold"
        aria-labelledby="retirement-title"
      >
        <div className="panel-heading">
          <div>
            <h1
              className="retention-heading"
              ref={heading}
              tabIndex={-1}
              id="retirement-title"
            >
              <Icon icon={Archive01Icon} size={40} /> Investigation retirement
            </h1>
            <p>
              {kindLabels[target.kind]} investigation ·{" "}
              <Reference value={target.id} />
            </p>
          </div>
        </div>
        {prior && !dialog && (
          <div tabIndex={-1} ref={outcome}>
            {receipt.isPending || receipt.isFetching ? (
              <Loading text="Checking the original retirement receipt…" />
            ) : receipt.isError ? (
              <>
                <p>
                  Original operation{" "}
                  <Reference value={prior.body.operation_id} />
                </p>
                {missing ? (
                  <p role="status">
                    No receipt was found for this reference. Check the current
                    review before retrying.
                  </p>
                ) : (
                  <ErrorPanel
                    error={receipt.error}
                    retry={() => void receipt.refetch()}
                  />
                )}
              </>
            ) : (
              <ReceiptFacts value={receipt.data} heading="h2" />
            )}
          </div>
        )}
        {(!prior || missing) &&
          (current.isPending || current.isFetching ? (
            <Loading text="Checking retirement eligibility…" />
          ) : current.isError ? (
            <ErrorPanel
              error={current.error}
              retry={() => void current.refetch()}
            />
          ) : (
            view && (
              <>
                <h2>{states[view.timing]}</h2>
                <Facts
                  values={[
                    ["Investigation", title],
                    [
                      "Period",
                      view.retention_days === null
                        ? "Disabled"
                        : view.retention_days +
                          (view.retention_days === 1 ? " day" : " days"),
                    ],
                    [
                      "Resolved at",
                      <Time key="closed" value={view.closed_at} />,
                    ],
                    [
                      "Retention age basis",
                      <Time key="basis" value={view.retention_age_basis_at} />,
                    ],
                    ["Policy version", view.policy_version],
                    ["Investigation version", view.investigation_version],
                    ["Hold revision", view.hold_version],
                  ]}
                />
                <div className="case-actions">
                  <button
                    className="button secondary"
                    onClick={() => {
                      void current.refetch();
                      if (prior) void receipt.refetch();
                    }}
                  >
                    Refresh eligibility
                  </button>
                  {ready && (!prior || matchesApproval(view, prior)) && (
                    <button className="button" onClick={prepare}>
                      {prior ? "Review exact retry" : "Review content removal"}
                    </button>
                  )}
                  {missing && prior && !matchesApproval(view, prior) && (
                    <button
                      className="button secondary"
                      onClick={() => {
                        session.queries.setQueryData(key, null);
                        void current.refetch();
                      }}
                    >
                      Clear obsolete approval
                    </button>
                  )}
                </div>
              </>
            )
          ))}
        {dialog && (
          <ConfigurationDialog
            focusTitle
            title="Retire investigation content"
            description="Review this case and keep its operation reference for receipt lookup."
            close={() => setDialog(undefined)}
            reconcile={reconcile}
          >
            <Consent
              approval={dialog}
              target={target}
              title={title}
              send={send}
              saved={reconcile}
            />
          </ConfigurationDialog>
        )}
      </section>
    </>
  );
}
