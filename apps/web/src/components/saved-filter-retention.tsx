"use client";

import { useEffect, useId, useRef, useState, type ReactNode } from "react";
import { skipToken, useQuery } from "@tanstack/react-query";
import { Clock01Icon } from "@hugeicons/core-free-icons";
import { ApiFailure } from "../lib/api/client";
import {
  ConfigurationConsent,
  ConfigurationDialog,
  useConfigurationFlow,
  useConfigurationGate,
} from "./configuration-dialog";
import { ConfigurationValidation } from "./configuration-values";
import { Facts, Reference } from "./investigation-common";
import {
  readPersonalReceipt,
  readPersonalRetention,
  savePersonalPeriod,
  sendPersonalApproval,
  type PersonalApproval,
  type PersonalPolicy,
  type PersonalReceipt,
} from "./saved-filter-retention-intent";
import { useSession } from "./session-provider";
import { ErrorPanel, Icon, Loading, Time } from "./ui";

const consent =
  "I approve permanent removal of one batch of my eligible saved filters.";

type Review =
  | { kind: "policy"; policy: PersonalPolicy }
  | { kind: "cleanup"; approval: PersonalApproval };

export function SavedFilterRetention() {
  const [open, setOpen] = useState(false);
  const id = useId();
  return (
    <>
      <button
        type="button"
        className="button secondary"
        onClick={() => setOpen(!open)}
        aria-expanded={open}
        aria-controls={id}
      >
        <Icon icon={Clock01Icon} /> Saved filter retention
      </button>
      <div id={id} hidden={!open}>
        {open && <PersonalRetention />}
      </div>
    </>
  );
}

function PersonalRetention() {
  const { session, state } = useSession();
  const actor = state.user;
  const [review, setReview] = useState<Review>();
  const [lookup, setLookup] = useState("");
  const [check, setCheck] = useState(0);
  const heading = useId();
  const resultHeading = useRef<HTMLHeadingElement>(null);
  const focusReceipt = useRef(false);
  const key = [
    state.epoch,
    actor?.tenant_id,
    actor?.id,
    "personal-filter-retention",
  ];
  const approvalKey = [...key, "approval"];
  const approval = useQuery<PersonalApproval | null>({
    queryKey: approvalKey,
    queryFn: skipToken,
    gcTime: Infinity,
  }).data;
  const data = useQuery({
    queryKey: [...key, "setup"],
    queryFn: ({ signal }) => readPersonalRetention(session, state, signal),
  });
  const reference = lookup || approval?.id;
  const receipt = useQuery({
    queryKey: [...key, "receipt", reference, check],
    queryFn:
      reference && !review
        ? ({ signal }) =>
            readPersonalReceipt(
              session,
              state,
              reference,
              approval?.id === reference ? approval : undefined,
              signal,
            )
        : skipToken,
  });
  const { policy, preview } =
    !data.isFetching && !data.isError ? (data.data ?? {}) : {};
  const recorded =
    !receipt.isFetching && !receipt.isError ? receipt.data : undefined;
  const missing =
    approval?.id === reference &&
    !receipt.isFetching &&
    receipt.error instanceof ApiFailure &&
    receipt.error.code === "not_found";
  const staleApproval =
    !!approval && !!policy && policy.version > approval.policy_version;
  const nextBatch =
    actor &&
    policy &&
    policy.retention_days !== null &&
    preview?.cutoff_at &&
    preview.eligible_in_next_batch > 0 &&
    (!approval || recorded?.id === approval.id)
      ? {
          owner_id: actor.id,
          tenant_id: actor.tenant_id,
          policy_version: policy.version,
          retention_days: policy.retention_days,
          includes_events: actor.role !== "viewer",
          cutoff: preview.cutoff_at,
          eligible: preview.eligible_in_next_batch,
        }
      : undefined;
  const recordedApproval = !!recorded && recorded.id === approval?.id;

  useEffect(() => {
    if (recordedApproval && session.getSnapshot() === state)
      void session.queries.invalidateQueries({
        queryKey: [
          state.epoch,
          actor?.tenant_id,
          actor?.id,
          "private-saved-filters",
        ],
      });
  }, [recordedApproval, session, state, actor?.tenant_id, actor?.id]);

  useEffect(() => {
    if (!review && focusReceipt.current && (recorded || receipt.isError)) {
      resultHeading.current?.focus();
      focusReceipt.current = false;
    }
  }, [review, recorded, receipt.isError]);

  function refresh() {
    void data.refetch();
  }

  function closeAndRefresh() {
    if (review?.kind === "cleanup") {
      focusReceipt.current = true;
      setLookup("");
      setCheck((value) => value + 1);
    }
    setReview(undefined);
    refresh();
  }

  async function send(intent: PersonalApproval) {
    if (session.getSnapshot() !== state)
      throw new ApiFailure("session_changed", "not_sent");
    const prior = session.queries.getQueryData<PersonalApproval | null>(
      approvalKey,
    );
    session.queries.setQueryData(approvalKey, intent);
    try {
      await sendPersonalApproval(session, state, intent);
    } catch (error) {
      if (
        session.getSnapshot() === state &&
        error instanceof ApiFailure &&
        error.outcome !== "unknown" &&
        prior?.id !== intent.id
      )
        session.queries.setQueryData(approvalKey, prior ?? null);
      throw error;
    }
  }

  async function clearOutdated() {
    const result = await receipt.refetch();
    if (
      staleApproval &&
      result.error instanceof ApiFailure &&
      result.error.code === "not_found" &&
      session.getSnapshot() === state &&
      session.queries.getQueryData<PersonalApproval>(approvalKey)?.id ===
        reference
    ) {
      session.queries.setQueryData(approvalKey, null);
      setLookup("");
      refresh();
    }
  }

  return (
    <section aria-labelledby={heading} className="personal-filter-retention">
      <div className="saved-filter-heading">
        <Icon icon={Clock01Icon} size={36} />
        <div>
          <h3 id={heading}>Personal retention</h3>
          <p className="small muted">
            Applies across your accessible saved filters. Age starts at the last
            saved change. Each removal batch requires your approval.
          </p>
        </div>
      </div>
      {data.isFetching || data.isPending ? (
        <Loading text="Checking saved filter retention…" />
      ) : data.isError ? (
        <ErrorPanel error={data.error} retry={refresh} />
      ) : (
        policy &&
        preview && (
          <>
            <Facts
              values={[
                [
                  "Retention period",
                  policy.retention_days === null
                    ? "Disabled"
                    : dayLabel(policy.retention_days),
                ],
                ["Policy version", policy.version],
                ...(preview.cutoff_at
                  ? ([
                      [
                        "Preview cutoff",
                        <Time key="cutoff" value={preview.cutoff_at} />,
                      ],
                      [
                        "Eligible in next batch",
                        preview.eligible_in_next_batch,
                      ],
                    ] as [string, ReactNode][])
                  : []),
              ]}
            />
            {preview.cutoff_at && preview.eligible_in_next_batch === 0 && (
              <p>No saved filters are eligible.</p>
            )}
            {preview.more_eligible && (
              <p>More filters may qualify for a separate batch.</p>
            )}
            <div className="dialog-actions">
              <button
                type="button"
                className="button secondary"
                onClick={() => setReview({ kind: "policy", policy })}
              >
                Edit saved filter period
              </button>
              <button
                type="button"
                className="button secondary"
                onClick={refresh}
              >
                Refresh retention preview
              </button>
              {nextBatch && (
                <button
                  type="button"
                  className="button"
                  onClick={() =>
                    setReview({
                      kind: "cleanup",
                      approval: { ...nextBatch, id: crypto.randomUUID() },
                    })
                  }
                >
                  Review filter cleanup
                </button>
              )}
            </div>
          </>
        )
      )}

      {reference && (
        <div>
          <h4 ref={resultHeading} tabIndex={-1}>
            Saved filter cleanup receipt
          </h4>
          <p>
            Approval reference <Reference value={reference} />
          </p>
          {receipt.isFetching ? (
            <Loading text="Checking the saved filter cleanup receipt…" />
          ) : recorded ? (
            <ReceiptFacts receipt={recorded} />
          ) : missing ? (
            <>
              <p role="status">
                This approval has no recorded receipt yet. Check this reference
                before preparing a new batch.
              </p>
              <div className="dialog-actions">
                <button
                  type="button"
                  className="button secondary"
                  onClick={() => void receipt.refetch()}
                >
                  Check filter cleanup receipt
                </button>
                {approval && policy?.version === approval.policy_version && (
                  <button
                    type="button"
                    className="button"
                    onClick={() => setReview({ kind: "cleanup", approval })}
                  >
                    Review same filter approval
                  </button>
                )}
                {staleApproval && (
                  <button
                    type="button"
                    className="button secondary"
                    onClick={() => void clearOutdated()}
                  >
                    Check and clear outdated filter approval
                  </button>
                )}
              </div>
            </>
          ) : receipt.isError ? (
            <ErrorPanel
              error={receipt.error}
              retry={() => void receipt.refetch()}
            />
          ) : null}
        </div>
      )}

      <form
        className="saved-filter-choice"
        onSubmit={(event) => {
          event.preventDefault();
          const value = String(
            new FormData(event.currentTarget).get("reference"),
          ).toLowerCase();
          focusReceipt.current = true;
          setLookup(value);
          setCheck((revision) => revision + 1);
        }}
      >
        <label>
          Filter cleanup approval reference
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
          type="submit"
          className="button secondary"
          disabled={receipt.isFetching}
        >
          Look up filter receipt
        </button>
        {lookup && (
          <button
            type="button"
            className="button secondary"
            onClick={() => setLookup("")}
          >
            Clear receipt lookup
          </button>
        )}
      </form>

      {review?.kind === "policy" && (
        <ConfigurationDialog
          eyebrow="Personal retention"
          title="Edit saved filter period"
          description="A saved period sets eligibility for your private filters. Cleanup has its own approval."
          close={() => setReview(undefined)}
          reconcile={closeAndRefresh}
        >
          <PeriodForm
            policy={review.policy}
            send={(days) =>
              savePersonalPeriod(session, state, review.policy, days)
            }
            saved={closeAndRefresh}
          />
        </ConfigurationDialog>
      )}
      {review?.kind === "cleanup" && (
        <ConfigurationDialog
          eyebrow="Personal retention"
          title="Approve saved filter cleanup"
          description="The server checks your current access and eligibility again, then permanently removes up to 100 eligible saved filters."
          close={() => setReview(undefined)}
          reconcile={closeAndRefresh}
        >
          <CleanupForm
            approval={review.approval}
            send={send}
            saved={closeAndRefresh}
          />
        </ConfigurationDialog>
      )}
    </section>
  );
}

function dayLabel(days: number) {
  return days + (days === 1 ? " day" : " days");
}

function PeriodForm({
  policy,
  send,
  saved,
}: {
  policy: PersonalPolicy;
  send: (days: number | null) => Promise<void>;
  saved: () => void;
}) {
  const gate = useConfigurationGate();
  const [enabled, setEnabled] = useState(policy.retention_days !== null);
  const flow = useConfigurationFlow(gate, send, saved);
  if (flow.intent !== undefined)
    return (
      <form onSubmit={(event) => void flow.publish(event)}>
        <p>
          {flow.intent === null
            ? "Disable the personal period for saved filters."
            : "Keep saved filters for " +
              dayLabel(flow.intent) +
              " before they qualify for cleanup."}
        </p>
        <ConfigurationConsent
          pending={flow.pending}
          error={flow.error}
          gate={gate}
          label="Save filter period"
          edit={flow.edit}
          approvalLabel="I approve this saved filter retention period."
        />
      </form>
    );
  return (
    <form
      onSubmit={(event) => {
        const data = new FormData(event.currentTarget);
        flow.prepare(event, () => {
          const days = enabled ? Number(data.get("days")) : null;
          if (
            days !== null &&
            (!Number.isInteger(days) || days < 1 || days > 3650)
          )
            throw new ConfigurationValidation(
              "Enter a whole number from 1 to 3650.",
            );
          if (days === policy.retention_days)
            throw new ConfigurationValidation("Choose a different period.");
          return days;
        });
      }}
    >
      <label className="radio-choice">
        <input
          type="checkbox"
          checked={enabled}
          onChange={(event) => setEnabled(event.target.checked)}
        />
        Enable saved filter retention
      </label>
      {enabled && (
        <label>
          Saved filter retention days
          <input
            type="number"
            name="days"
            min={1}
            max={3650}
            step={1}
            required
            defaultValue={policy.retention_days ?? ""}
          />
        </label>
      )}
      {flow.validation && (
        <p className="form-notice" role="alert">
          {flow.validation}
        </p>
      )}
      <div className="dialog-actions">
        <button type="button" className="button secondary" onClick={gate.leave}>
          Cancel
        </button>
        <button className="button">Review filter period</button>
      </div>
    </form>
  );
}

function CleanupForm({
  approval,
  send,
  saved,
}: {
  approval: PersonalApproval;
  send: (approval: PersonalApproval) => Promise<void>;
  saved: () => void;
}) {
  const gate = useConfigurationGate();
  const flow = useConfigurationFlow(gate, send, saved, approval);
  return (
    <form
      className="saved-filter-approval"
      onSubmit={(event) => void flow.publish(event)}
    >
      <Facts
        values={[
          [
            "Approval reference",
            <Reference key="reference" value={approval.id} />,
          ],
          ["Policy version", approval.policy_version],
          ["Retention period", dayLabel(approval.retention_days)],
          ["Preview cutoff", <Time key="cutoff" value={approval.cutoff} />],
          ["Eligible at preview", approval.eligible],
          [
            "Filters in scope",
            approval.includes_events
              ? "Alerts, incidents and network events"
              : "Alerts and incidents",
          ],
        ]}
      />
      <p className="small">
        Keep the approval reference to check the receipt after reloading.
      </p>
      <ConfigurationConsent
        pending={flow.pending}
        error={flow.error}
        gate={gate}
        label="Approve filter cleanup"
        approvalLabel={consent}
      />
    </form>
  );
}

function ReceiptFacts({ receipt }: { receipt: PersonalReceipt }) {
  return (
    <Facts
      values={[
        ["Filters removed", receipt.filters_removed],
        ["Policy version", receipt.policy_version],
        ["Cutoff used", <Time key="cutoff" value={receipt.cutoff_at} />],
        ["Recorded at", <Time key="recorded" value={receipt.executed_at} />],
      ]}
    />
  );
}
