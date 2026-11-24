"use client";

import { useEffect, useRef, useState } from "react";
import { Archive01Icon, RefreshIcon } from "@hugeicons/core-free-icons";
import { ApiFailure } from "../lib/api/client.ts";
import {
  ConfigurationConsent,
  ConfigurationDialog,
  useConfigurationFlow,
  useConfigurationGate,
} from "./configuration-dialog";
import { Facts, Reference } from "./investigation-common";
import {
  candidateRead,
  checkedEligibility,
  checkedPage,
  checkedPolicy,
  checkedRun,
  MAX_RUN_VERSION,
  eligibilityRead,
  identityReviewRead,
  policyIntent,
  policyRead,
  runRead,
  runReference,
  sendRetentionIntent,
  type Candidate,
  type Eligibility,
  type Policy,
  type PolicyField,
  type RetentionIntent,
  type Run,
  type RunReference,
} from "./retention-intent";
import { useSession } from "./session-provider";
import { useRetentionRead } from "./retention-query";
import { PositiveEvidenceDependencies } from "./positive-expiry-settings";
import { IdentityRetentionReview } from "./identity-retention-review";
import { RetirementLookup } from "./investigation-retirement";
import { SignalEvidenceLookup } from "./signal-evidence-retention";
import { BatchRetentionSettings } from "./batch-retention-settings";
import { ErrorPanel, Icon, Loading, Pagination, Time } from "./ui";

type RunIntent = Exclude<RetentionIntent, { kind: "policy" }>;
type Dialog = PolicyField | RunIntent;
type Receipt = Awaited<ReturnType<typeof sendRetentionIntent>>;

const policyCopy = {
  completed_source_days: {
    edit: "Edit retention policy",
    enable: "Enable completed-source retention",
    review:
      "Disabling or lengthening retention leaves previously approved runs in effect. Each new cleanup requires separate approval.",
  },
  expired_session_days: {
    edit: "Edit browser-session policy",
    enable: "Enable expired browser-session retention",
    review:
      "The policy sets eligibility for expired browser sessions. Each batch requires separate approval.",
  },
  revoked_credential_days: {
    edit: "Edit sensor proof policy",
    enable: "Enable revoked sensor proof retention",
    review:
      "The policy sets eligibility by recorded revocation time. Each batch of proof erasure requires separate approval.",
  },
  heartbeat_diagnostics_days: {
    edit: "Edit heartbeat diagnostic policy",
    enable: "Enable historical heartbeat diagnostic retention",
    review:
      "The policy sets eligibility by server receipt time. Each batch of heartbeat diagnostic erasure requires separate approval.",
  },
  closed_investigation_days: {
    edit: "Edit investigation policy",
    enable: "Enable closed investigation retention",
    review:
      "This period determines when an administrator may retire a human-resolved case. Active holds protect the case. Each removal requires a separate approval.",
  },
  positive_evidence_days: {
    edit: "Edit positive evidence policy",
    enable: "Enable positive evidence retention period",
    review:
      "This approval records a period. Each scope requires a separate evidence review and expiry approval. Changing the period leaves recorded approvals in effect.",
  },
  configuration_revision_days: {
    edit: "Edit configuration retention policy",
    enable: "Enable configuration revision retention period",
    review:
      "This approval records the period for superseded revisions. Evidence and replay dependencies still apply. Removal requires separate approval.",
  },
  archived_device_days: {
    edit: "Edit archived device period",
    enable: "Enable archived device identity period",
    review:
      "The archive time starts this period. Retained evidence and configuration continue to protect the device identity.",
  },
  dns_observation_days: {
    edit: "Edit DNS observation period",
    enable: "Enable DNS observation retention period",
    review:
      "The period starts at server receipt. Observations that an alert references are never removed by this period; they leave only after a retired case is approved and authorized for expiry.",
  },
  passive_identity_days: {
    edit: "Edit passive identity period",
    enable: "Enable passive identity retention period",
    review:
      "The period starts at server receipt. Observations that an alert references are never removed by this period; they leave only after a retired case is approved and authorized for expiry.",
  },
  external_import_days: {
    edit: "Edit external import period",
    enable: "Enable external import retention period",
    review:
      "Local lab only; external gate open. The period is stored and audited at policy level. Expiry of imported attributes is not built; imported attributes keep their device identity pinned in the meantime.",
  },
  completed_source_identity_days: {
    edit: "Edit source identity period",
    enable: "Enable completed source identity period",
    review:
      "Verified source finalization starts this period. Completion evidence and replay protection still apply.",
  },
} satisfies Record<
  PolicyField,
  { edit: string; enable: string; review: string }
>;

const PAGE_SIZE = 25;
const reasons: Record<Eligibility["reason"], string> = {
  eligible: "Eligible for administrator review",
  disabled: "Source retention is disabled",
  source_incomplete: "Source completion is missing",
  work_incomplete: "Required detection work is incomplete",
  evidence_pinned: "Retained evidence protects this source",
  already_expired: "Source expiry has already been recorded",
  too_recent: "Retention period has not elapsed",
};
const runStates: Record<Run["state"], string> = {
  pending: "Awaiting worker",
  leased: "Processing",
  failed: "Needs review",
  done: "Completed",
};
const countLabels: Record<keyof Run["counts"], string> = {
  anchors_removed: "Failure window anchors",
  evaluations_removed: "Rule evaluations",
  tasks_removed: "Rule tasks",
  results_removed: "Ingestion results",
  admissions_removed: "Window admissions",
  candidates_removed: "Identity candidates",
  jobs_removed: "Evaluation jobs",
  batches_removed: "Ingestion batches",
  events_removed: "Network events",
};

function period(days: number | null) {
  return days === null ? "Disabled" : days + (days === 1 ? " day" : " days");
}

export function RetentionSettings({
  refreshBoundary,
}: {
  refreshBoundary: () => void;
}) {
  const { session, state } = useSession();
  const [cursors, setCursors] = useState<string[]>([""]);
  const [selected, setSelected] = useState<Candidate>();
  const [focus, setFocus] = useState<{
    reference: RunReference;
    uncertain: boolean;
  }>();
  const [dialog, setDialog] = useState<Dialog>();
  const [notice, setNotice] = useState("");
  const attempted = useRef<RunReference | undefined>(undefined);
  const sourcesHeading = useRef<HTMLHeadingElement>(null);
  const detailHeading = useRef<HTMLHeadingElement>(null);
  const reviewSource = selected?.source_session_id ?? "";
  const after = cursors.at(-1) ?? "";

  const policy = useRetentionRead(policyRead, {}, checkedPolicy);
  const list = useRetentionRead(
    candidateRead,
    { query: { limit: PAGE_SIZE, ...(after ? { after } : {}) } },
    (page, tenant) => checkedPage(page, tenant, after, PAGE_SIZE),
  );
  const eligibility = useRetentionRead(
    eligibilityRead,
    { path: { source_id: reviewSource } },
    (view, tenant) => checkedEligibility(view, tenant, reviewSource),
    !!reviewSource && !focus,
  );
  const run = useRetentionRead(
    runRead,
    { path: { run_id: focus?.reference.id ?? "" } },
    (view, tenant) => {
      if (!focus) throw new ApiFailure("invalid_response", "unknown");
      return checkedRun(view, tenant, focus.reference);
    },
    !!focus,
    focus ? JSON.stringify(focus.reference) : "retention-run",
  );

  useEffect(() => {
    if (reviewSource || focus) detailHeading.current?.focus();
  }, [reviewSource, focus]);

  function refreshIdentityReview() {
    void session.queries.invalidateQueries({
      predicate: ({ queryKey }) => queryKey.includes(identityReviewRead),
    });
  }
  function refresher() {
    void policy.refetch();
    void list.refetch();
    refreshIdentityReview();
    refreshBoundary();
  }
  function dismiss() {
    setDialog(undefined);
    attempted.current = undefined;
  }
  function reconcile() {
    if (attempted.current) {
      if (focus?.reference.id === attempted.current.id) void run.refetch();
      setFocus({ reference: attempted.current, uncertain: true });
    } else if (focus) void run.refetch();
    else if (reviewSource) void eligibility.refetch();
    dismiss();
    refresher();
  }
  async function send(intent: RetentionIntent) {
    const actor = session.getSnapshot().user;
    try {
      return await sendRetentionIntent(session, intent);
    } catch (error) {
      if (
        intent.kind !== "policy" &&
        actor &&
        error instanceof ApiFailure &&
        error.outcome === "unknown"
      )
        attempted.current = runReference(intent, actor.id);
      throw error;
    }
  }
  function confirm(result: Receipt) {
    setNotice(
      result.kind === "policy"
        ? "Retention policy confirmed at version " + result.policy.version + "."
        : result.kind === "retry"
          ? "Retry confirmed. Cleanup will resume from its recorded phase."
          : "Retention approval recorded.",
    );
    if (result.kind !== "policy") {
      const {
        id,
        source_session_id,
        completion_id,
        policy_version,
        retention_days,
        approved_by,
      } = result.run;
      if (focus?.reference.id === id) void run.refetch();
      setFocus({
        reference: {
          id,
          source_session_id,
          completion_id,
          policy_version,
          retention_days,
          approved_by,
        },
        uncertain: false,
      });
    } else if (reviewSource && !focus) void eligibility.refetch();
    dismiss();
    refresher();
  }
  function select(source: Candidate) {
    setNotice("");
    setSelected(source);
    if (source.run_id)
      setFocus({
        reference: {
          id: source.run_id,
          source_session_id: source.source_session_id,
        },
        uncertain: false,
      });
  }
  function closeRun() {
    sourcesHeading.current?.focus();
    setFocus(undefined);
    setSelected(undefined);
    setNotice("");
    void list.refetch();
  }
  const currentPolicy =
    !policy.isFetching && !policy.isError ? policy.data : undefined;
  const preview =
    !eligibility.isFetching && !eligibility.isError
      ? eligibility.data
      : undefined;
  const periodDays = currentPolicy?.completed_source_days;
  const canStart =
    preview?.reason === "eligible" &&
    periodDays != null &&
    preview.policy_version === currentPolicy?.version;
  const activeRun = !run.isFetching && !run.isError ? run.data : undefined;
  if (state.status !== "ready" || state.user?.role !== "admin") return null;

  return (
    <>
      <section className="panel" aria-label="Source retention">
        <div className="panel-heading">
          <div className="retention-heading">
            <Icon icon={Archive01Icon} size={40} />
            <h2>Source retention</h2>
          </div>
          <button
            className="button"
            disabled={!currentPolicy}
            onClick={() => {
              setNotice("");
              setDialog("completed_source_days");
            }}
          >
            Edit retention policy
          </button>
        </div>
        <p>
          Set a review period for completed synthetic sources. Each cleanup
          requires a separate approval.
        </p>
        {policy.isPending || policy.isFetching ? (
          <Loading text="Loading source retention policy…" />
        ) : policy.isError ? (
          <ErrorPanel
            error={policy.error}
            retry={() => void policy.refetch()}
          />
        ) : (
          <Facts
            values={[
              ["Period", period(policy.data.completed_source_days)],
              ["Policy version", policy.data.version],
              [
                "Revision approved by",
                <Reference key="actor" value={policy.data.approved_by} />,
              ],
              [
                "Revision approved at",
                <Time key="approved" value={policy.data.approved_at} />,
              ],
              [
                "Revision rationale",
                policy.data.rationale && <bdi>{policy.data.rationale}</bdi>,
              ],
            ]}
          />
        )}
        {!!notice && (
          <p className="form-notice" role="status">
            {notice}
          </p>
        )}
        <details>
          <summary>Data covered by this workflow</summary>
          <p>
            Approved cleanup removes eligible source metadata and derived work.
            Source and completion references remain for replay protection.
            Evidence used in investigations protects its source.
          </p>
          <p>
            Other retention schedules for original evidence, configuration,
            audit records, backups, exports, and SIEM copies remain pending.
          </p>
        </details>
      </section>

      <BatchRetentionSettings
        kind="session"
        policy={currentPolicy}
        refreshPolicy={() => void policy.refetch()}
        editPolicy={() => {
          setNotice("");
          setDialog("expired_session_days");
        }}
      />
      <BatchRetentionSettings
        kind="credential"
        policy={currentPolicy}
        refreshPolicy={() => void policy.refetch()}
        editPolicy={() => {
          setNotice("");
          setDialog("revoked_credential_days");
        }}
      />

      <BatchRetentionSettings
        kind="heartbeat"
        policy={currentPolicy}
        refreshPolicy={() => void policy.refetch()}
        editPolicy={() => {
          setNotice("");
          setDialog("heartbeat_diagnostics_days");
        }}
      />

      <section className="panel" aria-label="Closed investigation retention">
        <div className="panel-heading">
          <div className="retention-heading">
            <Icon icon={Archive01Icon} size={40} />
            <h2>Closed investigation retention</h2>
          </div>
          <button
            className="button"
            disabled={!currentPolicy}
            onClick={() => {
              setNotice("");
              setDialog("closed_investigation_days");
            }}
          >
            Edit investigation policy
          </button>
        </div>
        <p>
          Review individual cases in Incidents. The period begins after human
          resolution and advances with a later case update or hold release.
        </p>
        {policy.isFetching || policy.isPending ? (
          <Loading text="Checking the investigation policy…" />
        ) : policy.isError ? (
          <ErrorPanel
            error={policy.error}
            retry={() => void policy.refetch()}
          />
        ) : (
          <Facts
            values={[
              ["Period", period(policy.data.closed_investigation_days)],
              ["Policy version", policy.data.version],
            ]}
          />
        )}
        <RetirementLookup />
      </section>

      <section className="panel" aria-label="Positive evidence retention">
        <div className="panel-heading">
          <div className="retention-heading">
            <Icon icon={Archive01Icon} size={40} />
            <h2>Positive evidence retention</h2>
          </div>
          <button
            className="button"
            disabled={!currentPolicy}
            onClick={() => {
              setNotice("");
              setDialog("positive_evidence_days");
            }}
          >
            Edit positive evidence policy
          </button>
        </div>
        <p>
          Review protected sources below. This setting records the period for a
          future cleanup review. Evidence stays protected.
        </p>
        {policy.isFetching || policy.isPending ? (
          <Loading text="Checking the positive evidence policy…" />
        ) : policy.isError ? (
          <ErrorPanel
            error={policy.error}
            retry={() => void policy.refetch()}
          />
        ) : (
          <Facts
            values={[
              ["Period", period(policy.data.positive_evidence_days)],
              ["Policy version", policy.data.version],
            ]}
          />
        )}
      </section>

      <section className="panel" aria-label="Configuration revision retention">
        <div className="panel-heading">
          <div className="retention-heading">
            <Icon icon={Archive01Icon} size={40} />
            <h2>Configuration revision retention</h2>
          </div>
          <button
            className="button"
            disabled={!currentPolicy}
            onClick={() => {
              setNotice("");
              setDialog("configuration_revision_days");
            }}
          >
            Edit configuration retention policy
          </button>
        </div>
        <p>
          Review the period and evidence dependencies in baseline and mapping
          history.
        </p>
        {policy.isFetching || policy.isPending ? (
          <Loading text="Checking the configuration retention policy…" />
        ) : policy.isError ? (
          <ErrorPanel
            error={policy.error}
            retry={() => void policy.refetch()}
          />
        ) : (
          <Facts
            values={[
              ["Period", period(policy.data.configuration_revision_days)],
              ["Policy version", policy.data.version],
            ]}
          />
        )}
      </section>

      <section className="panel" aria-label="Identity retention periods">
        <div className="panel-heading">
          <div className="retention-heading">
            <Icon icon={Archive01Icon} size={40} />
            <h2>Identity retention periods</h2>
          </div>
        </div>
        {policy.isFetching || policy.isPending ? (
          <Loading text="Checking the identity retention periods…" />
        ) : policy.isError ? (
          <ErrorPanel
            error={policy.error}
            retry={() => void policy.refetch()}
          />
        ) : (
          <Facts
            values={[
              [
                "Archived device identity",
                period(policy.data.archived_device_days),
              ],
              [
                "Completed source identity",
                period(policy.data.completed_source_identity_days),
              ],
              ["DNS observations", period(policy.data.dns_observation_days)],
              [
                "Passive identity observations",
                period(policy.data.passive_identity_days),
              ],
              [
                "External imports (lab)",
                period(policy.data.external_import_days),
              ],
              ["Policy version", policy.data.version],
            ]}
          />
        )}
        <div className="record-actions">
          {(
            [
              "archived_device_days",
              "completed_source_identity_days",
              "dns_observation_days",
              "passive_identity_days",
              "external_import_days",
            ] as const
          ).map((field) => (
            <button
              key={field}
              className="button secondary"
              disabled={!currentPolicy}
              onClick={() => {
                setNotice("");
                setDialog(field);
              }}
            >
              {policyCopy[field].edit}
            </button>
          ))}
        </div>
      </section>

      <section className="panel" aria-label="Signal evidence retention">
        <div className="panel-heading">
          <div className="retention-heading">
            <Icon icon={Archive01Icon} size={40} />
            <h2>Signal evidence retention</h2>
          </div>
        </div>
        <p>
          DNS and passive identity observations that no alert references are
          eligible once their period passes. Evidence behind an alert stays
          protected until the case is reviewed here.
        </p>
        <SignalEvidenceLookup />
      </section>

      <section className="panel" aria-label="Synthetic source review">
        <div className="panel-heading">
          <h2 ref={sourcesHeading} tabIndex={-1}>
            Synthetic sources
          </h2>
          <button
            className="button secondary"
            disabled={list.isFetching || !!focus}
            onClick={() => {
              void list.refetch();
              if (reviewSource) void eligibility.refetch();
              void policy.refetch();
              refreshIdentityReview();
            }}
          >
            <Icon icon={RefreshIcon} size={18} /> Refresh sources
          </button>
        </div>
        {focus ? (
          <>
            <h3 ref={detailHeading} tabIndex={-1}>
              Retention run
            </h3>
            <p>
              Run reference <Reference value={focus.reference.id} />
            </p>
            {focus.uncertain && (
              <p className="form-notice" role="status">
                The previous response was unconfirmed. This read checks the
                recorded run.
              </p>
            )}
            {run.isPending || run.isFetching ? (
              <Loading text="Checking the recorded run…" />
            ) : run.isError ? (
              <ErrorPanel error={run.error} retry={() => void run.refetch()} />
            ) : (
              <>
                <RunStatus value={run.data} />
                <IdentityRetentionReview
                  key={run.data.source_session_id}
                  kind="source"
                  identityId={run.data.source_session_id}
                />
              </>
            )}
            <div className="dialog-actions">
              {(activeRun || run.error?.code === "not_found") && (
                <button className="button secondary" onClick={closeRun}>
                  Return to sources
                </button>
              )}
              {activeRun && (
                <button
                  className="button secondary"
                  onClick={() => {
                    void run.refetch();
                    refreshIdentityReview();
                  }}
                >
                  Refresh run status
                </button>
              )}
              {activeRun?.state === "failed" &&
                BigInt(activeRun.version) < MAX_RUN_VERSION && (
                  <button
                    className="button"
                    onClick={() => {
                      setNotice("");
                      setDialog({ kind: "retry", source: activeRun });
                    }}
                  >
                    Review retry
                  </button>
                )}
            </div>
          </>
        ) : (
          <>
            {list.isPending || list.isFetching ? (
              <Loading text="Loading reviewed sources…" />
            ) : list.isError ? (
              <ErrorPanel
                error={list.error}
                retry={() => void list.refetch()}
              />
            ) : list.data.items.length === 0 ? (
              <p>No sources on this page.</p>
            ) : (
              <ul className="retention-sources">
                {list.data.items.map((source) => (
                  <li key={source.source_session_id}>
                    <div>
                      <strong>
                        <bdi>{source.fixture_id}</bdi>
                      </strong>
                      <Reference value={source.source_session_id} />
                      <span>
                        {source.completed_at ? (
                          <>
                            Completed <Time value={source.completed_at} />
                          </>
                        ) : (
                          "Completion pending"
                        )}
                      </span>
                    </div>
                    <button
                      className="button secondary"
                      onClick={() => select(source)}
                      aria-label={
                        (source.run_id
                          ? "View retention run for "
                          : "Review source ") +
                        source.fixture_id +
                        " " +
                        source.source_session_id
                      }
                    >
                      {source.run_id ? "View retention run" : "Review source"}
                    </button>
                  </li>
                ))}
              </ul>
            )}
            <Pagination
              label="Synthetic source pages"
              hasPrevious={cursors.length > 1 && !list.isFetching}
              hasNext={
                !list.isFetching && !list.isError && !!list.data?.next_after
              }
              next={() => {
                const cursor = list.data?.next_after;
                if (cursor) {
                  setSelected(undefined);
                  setCursors([...cursors, cursor]);
                }
              }}
              previous={() => {
                setSelected(undefined);
                setCursors(cursors.slice(0, -1));
              }}
            />
            {selected && (
              <>
                <h3 ref={detailHeading} tabIndex={-1}>
                  Source eligibility
                </h3>
                <p>
                  <bdi>{selected.fixture_id}</bdi>{" "}
                  <Reference value={reviewSource} />
                </p>
                <IdentityRetentionReview
                  key={"identity-review:" + reviewSource}
                  kind="source"
                  identityId={reviewSource}
                />
                {eligibility.isPending || eligibility.isFetching ? (
                  <Loading text="Checking source eligibility…" />
                ) : eligibility.isError ? (
                  <ErrorPanel
                    error={eligibility.error}
                    retry={() => void eligibility.refetch()}
                  />
                ) : (
                  <Facts
                    values={[
                      ["Decision", reasons[eligibility.data.reason]],
                      ["Policy version", eligibility.data.policy_version],
                      [
                        "Completion reference",
                        <Reference
                          key="completion"
                          value={eligibility.data.completion_id}
                        />,
                      ],
                      [
                        "Source ready at",
                        <Time
                          key="ready"
                          value={eligibility.data.source_ready_at}
                        />,
                      ],
                      [
                        "Eligible at",
                        <Time
                          key="eligible"
                          value={eligibility.data.eligible_after}
                        />,
                      ],
                    ]}
                  />
                )}
                <PositiveEvidenceDependencies
                  key={reviewSource}
                  sourceId={reviewSource}
                  policyVersion={
                    policy.isError || policy.isFetching
                      ? undefined
                      : policy.data?.version
                  }
                  approvalId={eligibility.data?.positive_expiry_id}
                  refreshSource={() => {
                    void eligibility.refetch();
                    refreshIdentityReview();
                    refreshBoundary();
                  }}
                />
                {preview?.reason === "eligible" && !canStart && (
                  <p className="form-notice">
                    Refresh the policy and source together before approval.
                  </p>
                )}
                {preview?.reason === "already_expired" &&
                  !preview.positive_expiry_id && (
                    <p>Refresh sources to find the recorded run.</p>
                  )}
                {canStart && (
                  <button
                    className="button"
                    onClick={() => {
                      setDialog({
                        kind: "start",
                        source: preview,
                        days: periodDays,
                        id: crypto.randomUUID(),
                      });
                    }}
                  >
                    Review source cleanup
                  </button>
                )}
              </>
            )}
          </>
        )}
      </section>

      {dialog && (
        <ConfigurationDialog
          title={
            typeof dialog === "string"
              ? policyCopy[dialog].edit
              : dialog.kind === "start"
                ? "Approve source cleanup"
                : "Retry source cleanup"
          }
          description="Review the scope and current version for this tenant."
          close={dismiss}
          reconcile={reconcile}
        >
          {typeof dialog === "string" ? (
            <PolicyLoader field={dialog} send={send} saved={confirm} />
          ) : (
            <RetentionReview initial={dialog} send={send} saved={confirm} />
          )}
        </ConfigurationDialog>
      )}
    </>
  );
}

function RunStatus({ value }: { value: Run }) {
  return (
    <>
      <Facts
        values={[
          ["Status", runStates[value.state]],
          ["Completed phases", value.phase + " of 9"],
          [
            "Source reference",
            <Reference key="source" value={value.source_session_id} />,
          ],
          [
            "Completion reference",
            <Reference key="completion" value={value.completion_id} />,
          ],
          ["Run version", value.version],
          [
            "Approved policy",
            period(value.retention_days) + " · version " + value.policy_version,
          ],
          ["Approved by", <Reference key="actor" value={value.approved_by} />],
          ["Source expired at", <Time key="expiry" value={value.fenced_at} />],
          ["Finished at", <Time key="finished" value={value.finished_at} />],
          ["Attempts for current phase", value.attempts],
          ...(value.state === "pending"
            ? ([
                [
                  "Available to worker at",
                  <Time key="available" value={value.available_at} />,
                ],
              ] as const)
            : []),
        ]}
      />
      {value.state === "failed" && (
        <p className="form-notice" role="alert">
          {value.error_code === "lease_attempts_exhausted"
            ? "The worker reached its attempt limit."
            : "The worker could not finish the current phase."}{" "}
          Completed phases and source expiry remain recorded.
        </p>
      )}
      <h4>Rows removed</h4>
      <Facts
        values={Object.entries(countLabels).map(([key, label]) => [
          label,
          value.counts[key as keyof Run["counts"]],
        ])}
      />
    </>
  );
}

type ReviewProps = {
  send: (intent: RetentionIntent) => Promise<Receipt>;
  saved: (result: Receipt) => void;
};

function PolicyLoader(props: ReviewProps & { field: PolicyField }) {
  const current = useRetentionRead(
    policyRead,
    {},
    checkedPolicy,
    true,
    "retention-policy-review",
  );
  const gate = useConfigurationGate();
  if (current.isPending || current.isFetching)
    return <Loading text="Checking the current retention policy…" />;
  if (current.isError)
    return (
      <>
        <ErrorPanel
          error={current.error}
          retry={() => void current.refetch()}
        />
        <button className="button secondary" onClick={gate.leave}>
          Cancel
        </button>
      </>
    );
  return <RetentionReview {...props} policy={current.data} />;
}

function RetentionReview({
  send,
  saved,
  initial,
  policy,
  field = "completed_source_days",
}: ReviewProps & {
  initial?: RunIntent;
  policy?: Policy;
  field?: PolicyField;
}) {
  const gate = useConfigurationGate();
  const flow = useConfigurationFlow<RetentionIntent, Receipt>(
    gate,
    send,
    saved,
    initial,
  );
  const [enabled, setEnabled] = useState(policy?.[field] != null);
  const [days, setDays] = useState(policy?.[field]?.toString() ?? "");
  const [rationale, setRationale] = useState("");
  const heading = useRef<HTMLHeadingElement>(null);
  useEffect(() => {
    if (flow.intent) heading.current?.focus();
  }, [flow.intent]);

  const intent = flow.intent;
  if (intent)
    return (
      <form onSubmit={(event) => void flow.publish(event)}>
        <h3 ref={heading} tabIndex={-1}>
          Review{" "}
          {intent.kind === "policy"
            ? "policy change"
            : intent.kind === "start"
              ? "source cleanup"
              : "failed run retry"}
        </h3>
        {intent.kind === "policy" ? (
          <>
            <Facts
              values={[
                ["Policy version", intent.source.version],
                ["Current period", period(intent.source[intent.field])],
                ["Requested period", period(intent.days)],
                [
                  "Proposed rationale",
                  <bdi key="reason">{intent.rationale}</bdi>,
                ],
              ]}
            />
            <p>{policyCopy[field].review}</p>
          </>
        ) : (
          <>
            <Facts
              values={[
                [
                  "Source reference",
                  <Reference
                    key="source"
                    value={intent.source.source_session_id}
                  />,
                ],
                [
                  "Completion reference",
                  <Reference
                    key="completion"
                    value={intent.source.completion_id}
                  />,
                ],
                ["Policy version", intent.source.policy_version],
                [
                  "Run reference",
                  <Reference
                    key="run"
                    value={
                      intent.kind === "start" ? intent.id : intent.source.id
                    }
                  />,
                ],
                [
                  "Period",
                  period(
                    intent.kind === "start"
                      ? intent.days
                      : intent.source.retention_days,
                  ),
                ],
                [
                  "Eligible at",
                  <Time key="eligible" value={intent.source.eligible_after} />,
                ],
                ...(intent.kind === "retry"
                  ? ([
                      ["Run version", intent.source.version],
                      ["Completed phases", intent.source.phase + " of 9"],
                    ] as const)
                  : []),
              ]}
            />
            <p>
              {intent.kind === "start"
                ? "Approval immediately and permanently expires this source for reads and replay. The worker then removes eligible metadata in bounded phases."
                : "Retry resumes the approved cleanup from its recorded phase. The source remains expired."}
            </p>
          </>
        )}
        <ConfigurationConsent
          approvalLabel={
            intent.kind === "policy"
              ? "I approve this retention policy."
              : intent.kind === "start"
                ? "I approve permanent expiry and cleanup for this source."
                : "I approve retrying this failed run."
          }
          label={
            intent.kind === "policy"
              ? "Approve retention policy"
              : intent.kind === "start"
                ? "Approve cleanup"
                : "Retry cleanup"
          }
          pending={flow.pending}
          error={flow.error}
          edit={intent.kind === "policy" ? flow.edit : undefined}
          gate={gate}
        />
      </form>
    );

  if (!policy) return null;
  return (
    <form
      onSubmit={(event) =>
        flow.prepare(event, () =>
          policyIntent(policy, enabled, days, rationale, field),
        )
      }
    >
      <label className="radio-choice">
        <input
          type="checkbox"
          checked={enabled}
          onChange={(event) => setEnabled(event.target.checked)}
        />
        {policyCopy[field].enable}
      </label>
      {enabled && (
        <label>
          Retention period in days
          <input
            inputMode="numeric"
            required
            maxLength={4}
            value={days}
            onChange={(event) => setDays(event.target.value)}
          />
        </label>
      )}
      <label>
        Approval rationale
        <textarea
          required
          maxLength={1000}
          value={rationale}
          onChange={(event) => setRationale(event.target.value)}
        />
      </label>
      <p className="small">
        Use 10 to 500 readable characters. The period uses elapsed 24-hour days.
      </p>
      {flow.validation && (
        <p className="form-notice" role="alert">
          {flow.validation}
        </p>
      )}
      <div className="dialog-actions">
        <button type="button" className="button secondary" onClick={gate.leave}>
          Cancel
        </button>
        <button className="button">Review policy change</button>
      </div>
    </form>
  );
}
