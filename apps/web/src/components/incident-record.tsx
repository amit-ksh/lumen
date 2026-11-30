"use client";

import { useCallback, useEffect, useState } from "react";
import {
  Archive01Icon,
  File01Icon,
  Layers01Icon,
  PlusSignIcon,
} from "@hugeicons/core-free-icons";
import { useSession } from "./session-provider";
import {
  ErrorPanel,
  Icon,
  Loading,
  PageHeading,
  Time,
  useResource,
} from "./ui";
import { WorkflowDialog } from "./workflow-action";
import type { WorkflowAction } from "./workflow-intent";
import { HistoryPanel, NotesPanel } from "./incident-activity";
import { AssistancePanel } from "./assistance-panel";
import { IncidentTimeline } from "./incident-timeline";
import { IncidentReport } from "./incident-report";
import { InvestigationHold } from "./investigation-hold";
import {
  AlertTable,
  BackButton,
  endpoint,
  Facts,
  InvestigationCaveat,
  kindLabels,
  RecordPager,
  Reference,
  RefreshButton,
  SensorEpisodeFacts,
  Severity,
  Status,
  usePages,
  type AlertRef,
  type Incident,
  type IncidentRef,
  type Receipt,
} from "./investigation-common";

function AssignmentPanel({
  target,
  expected,
  changed,
}: {
  target: IncidentRef;
  expected: string | null;
  changed: () => void;
}) {
  const query = useResource(
    "incident_assignment_api_v1_incidents__incident_id__assignment_get",
    {
      path: { incident_id: target.id },
      query: { kind: target.kind },
    },
  );
  const ready = !query.isFetching && !query.isPending && !query.isError;
  const actual = query.data?.assignee?.id ?? null;
  useEffect(() => {
    if (ready && actual !== expected) changed();
  }, [ready, actual, expected, changed]);
  return (
    <section className="panel" aria-labelledby="case-assignment-title">
      <h2 id="case-assignment-title">Selected assignee</h2>
      {query.isPending || query.isFetching ? (
        <Loading text="Checking the selected assignee…" />
      ) : query.isError ? (
        <ErrorPanel error={query.error} retry={() => void query.refetch()} />
      ) : query.data.assignee ? (
        <>
          <strong>{query.data.assignee.display_name}</strong>
          <p className="small">
            Current role: {query.data.assignee.role} · Account{" "}
            {query.data.assignee.active ? "active" : "inactive"}
          </p>
          {(!query.data.assignee.active ||
            query.data.assignee.role === "viewer") && (
            <p className="form-notice">
              The selected person is no longer eligible for a new assignment.
              The recorded assignment remains visible for human review.
            </p>
          )}
        </>
      ) : (
        <p>No person is assigned.</p>
      )}
    </section>
  );
}

function MembersPanel({
  target,
  openAlert,
}: {
  target: IncidentRef;
  openAlert: (ref: AlertRef) => void;
}) {
  const pages = usePages();
  const query = useResource(
    "incident_alerts_api_v1_incidents__incident_id__alerts_get",
    {
      path: { incident_id: target.id },
      query: { kind: target.kind, limit: 10, after: pages.after },
    },
  );
  return (
    <section className="panel" aria-labelledby="case-members-title">
      <div className="panel-heading">
        <div>
          <h2 id="case-members-title">Linked investigative alerts</h2>
          <p>
            {target.kind === "manual"
              ? "Explicit human attachments preserve each alert's automatic membership."
              : "Original rule-generated membership. Human status is separate from these signals."}
          </p>
        </div>
      </div>
      {query.isPending || query.isFetching ? (
        <Loading text="Loading owned incident membership…" />
      ) : query.isError ? (
        <ErrorPanel error={query.error} retry={() => void query.refetch()} />
      ) : (
        <>
          <p className="small">
            {query.data.items.length} alerts on this page
            {query.data.next_cursor ? "; more pages available" : ""}.
          </p>
          {query.data.items.length ? (
            <AlertTable items={query.data.items} choose={openAlert} />
          ) : (
            <p>
              No alerts on this page. An empty manual investigation has unknown
              severity.
            </p>
          )}
          <RecordPager
            label="Linked alerts"
            pages={pages}
            next={query.data.next_cursor}
          />
        </>
      )}
    </section>
  );
}

export function IncidentRecord({
  reviewRetirement,
  target,
  back,
  openAlert,
}: {
  reviewRetirement: (title: string) => void;
  target: IncidentRef;
  back: () => void;
  openAlert: (ref: AlertRef) => void;
}) {
  const { session, state } = useSession();
  const query = useResource(
    "incident_detail_api_v1_incidents__incident_id__get",
    {
      path: { incident_id: target.id },
      query: { kind: target.kind },
    },
  );
  const [editing, setEditing] = useState<{
    action: WorkflowAction;
    target: Incident;
    initialNote?: string;
  }>();
  const [ack, setAck] = useState<Receipt>();
  const [reporting, setReporting] = useState(false);
  const [observed, setObserved] = useState(0);
  const [assignmentChanged, setAssignmentChanged] = useState(false);
  const observe = useCallback(
    (version: number) => setObserved((current) => Math.max(current, version)),
    [],
  );
  const changed = useCallback(() => setAssignmentChanged(true), []);
  const item = !query.isFetching && !query.isError ? query.data : undefined;
  const stale =
    item !== undefined && (observed > item.version || assignmentChanged);
  const mayWrite =
    state.user?.role === "admin" || state.user?.role === "analyst";
  const writable = mayWrite && !stale && !!item && item.version < 2 ** 31 - 1;
  function refresh() {
    setAssignmentChanged(false);
    // The detail loading state unmounts its child panels. Mark their reads stale
    // without starting requests that would immediately be cancelled and repeated
    // on remount. Fetch the parent first; each visible panel then reads once.
    void session.queries.invalidateQueries({ refetchType: "none" });
    void query.refetch();
  }
  function review() {
    setEditing(undefined);
    refresh();
  }
  function open(action: WorkflowAction) {
    if (item && writable) setEditing({ action, target: item });
  }
  function saved(receipt: Receipt) {
    setEditing(undefined);
    setAck(receipt);
    refresh();
  }
  function reviewDraft(draft: string, version: number) {
    const current = session.getSnapshot();
    if (
      item &&
      writable &&
      item.version === version &&
      current.status === "ready" &&
      current.epoch === state.epoch
    )
      setEditing({
        action: { type: "note" },
        target: item,
        initialNote: draft,
      });
  }
  if (reporting && item)
    return (
      <IncidentReport
        target={target}
        incident={item}
        back={() => setReporting(false)}
      />
    );
  return (
    <>
      <BackButton label="Back to investigations" back={back} />
      {ack && (
        <p className="form-notice" role="status">
          Human action acknowledged at version {ack.resulting_version}. Review
          the current record below.
        </p>
      )}
      {query.isPending || query.isFetching ? (
        <Loading text="Loading the current investigation…" />
      ) : query.isError ? (
        <ErrorPanel error={query.error} retry={refresh} />
      ) : (
        item && (
          <>
            <PageHeading
              eyebrow={kindLabels[item.kind] + " investigation"}
              title={item.title}
              actions={
                <>
                  <button
                    type="button"
                    className="button secondary"
                    onClick={() => setReporting(true)}
                  >
                    <Icon icon={File01Icon} size={19} />
                    Export report
                  </button>
                  <RefreshButton busy={query.isFetching} refresh={refresh} />
                </>
              }
            >
              {item.summary}
            </PageHeading>
            <InvestigationCaveat />
            {stale && (
              <p className="form-notice" role="status">
                A more recent human action or assignment is available. Refresh
                this investigation before making another change.
              </p>
            )}
            {item.version === 2 ** 31 - 1 && (
              <p className="form-notice">
                Further changes are unavailable because this record reached its
                version limit.
              </p>
            )}
            <section className="panel" aria-labelledby="case-state-title">
              <div className="panel-heading">
                <div>
                  <h2 id="case-state-title">
                    <Icon icon={Layers01Icon} size={36} /> Human investigation
                    state
                  </h2>
                  <p>
                    Human disposition does not establish compromise, capture
                    coverage or clinical condition.
                  </p>
                </div>
              </div>
              <div className="record-badges">
                <Status value={item.status} />
                <Severity value={item.severity_max} />
                <span className="pill">Human version {item.version}</span>
              </div>
              <Facts
                values={[
                  [
                    "Investigation reference",
                    <Reference key="id" value={item.id} />,
                  ],
                  [
                    "Registered case time",
                    <Time key="created" value={item.created_at} />,
                  ],
                  [
                    "Last record update",
                    <Time key="updated" value={item.updated_at} />,
                  ],
                  ["Recorded linked alert count", item.alert_count],
                  [
                    "Human resolution time",
                    <Time key="resolved" value={item.resolved_at} />,
                  ],
                  ["Human resolution reason", item.resolution_reason],
                ]}
              />
              {!mayWrite ? (
                <p className="small">
                  Read-only access · Human actions require an analyst or
                  administrator.
                </p>
              ) : (
                <div
                  className="case-actions"
                  role="group"
                  aria-label="Human investigation actions"
                >
                  <button
                    type="button"
                    className="button"
                    disabled={!writable}
                    onClick={() => open({ type: "note" })}
                  >
                    <Icon icon={PlusSignIcon} size={20} />
                    Add note
                  </button>
                  <button
                    type="button"
                    className="button secondary"
                    disabled={!writable}
                    onClick={() => open({ type: "assign" })}
                  >
                    Change assignee
                  </button>
                  {item.kind === "manual" && (
                    <button
                      type="button"
                      className="button secondary"
                      disabled={!writable || item.alert_count >= 1000}
                      onClick={() => open({ type: "attach" })}
                    >
                      Attach alert
                    </button>
                  )}
                  {item.status === "open" && (
                    <button
                      type="button"
                      className="button secondary"
                      disabled={!writable}
                      onClick={() =>
                        open({ type: "status", status: "under_review" })
                      }
                    >
                      Mark under review
                    </button>
                  )}
                  {item.status === "under_review" && (
                    <button
                      type="button"
                      className="button secondary"
                      disabled={!writable}
                      onClick={() => open({ type: "status", status: "open" })}
                    >
                      Return to open
                    </button>
                  )}
                  {item.status !== "resolved" ? (
                    <button
                      type="button"
                      className="button secondary"
                      disabled={!writable}
                      onClick={() =>
                        open({ type: "status", status: "resolved" })
                      }
                    >
                      Resolve investigation
                    </button>
                  ) : (
                    <button
                      type="button"
                      className="button secondary"
                      disabled={!writable}
                      onClick={() => open({ type: "reopen" })}
                    >
                      Reopen investigation
                    </button>
                  )}
                </div>
              )}
            </section>
            {state.user?.role === "admin" && (
              <>
                <InvestigationHold
                  key={item.kind + ":" + item.id}
                  item={item}
                  stale={stale}
                  refreshInvestigation={refresh}
                />
                <section
                  className="panel"
                  aria-label="Investigation retirement"
                >
                  <div className="panel-heading">
                    <div className="retention-heading">
                      <Icon icon={Archive01Icon} size={36} />
                      <h2>Investigation retirement</h2>
                    </div>
                    <button
                      className="button secondary"
                      disabled={stale}
                      onClick={() => reviewRetirement(item.title)}
                    >
                      Review investigation retirement
                    </button>
                  </div>
                  <p>
                    Check the retention period and any active hold before
                    reviewing content removal.
                  </p>
                </section>
              </>
            )}
            <div className="detail-grid">
              <section className="panel" aria-labelledby="case-origin-title">
                <h2 id="case-origin-title">Original investigation basis</h2>
                {item.kind === "manual" ? (
                  <p>
                    Created by a human using human record time. Severity derives
                    only from explicitly attached rule alerts; confidence
                    belongs to each individual signal.
                  </p>
                ) : item.kind === "sensor" ? (
                  <>
                    <p>
                      A server-derived telemetry gap, not proof of device
                      compromise or unavailability. Recovery preserves human
                      status.
                    </p>
                    <SensorEpisodeFacts episode={item.episode} />
                  </>
                ) : item.kind === "signal" ? (
                  <>
                    <p>
                      Deterministic source-event grouping of {item.family}{" "}
                      signals for one subject. Human notes and status do not
                      rewrite the original event window.
                    </p>
                    <Facts
                      values={[
                        [
                          "Subject",
                          item.device_id ? (
                            <Reference key="device" value={item.device_id} />
                          ) : (
                            "Segment address " + (item.subject_ip ?? "unknown")
                          ),
                        ],
                        [
                          "Source window anchor",
                          <Time key="bucket" value={item.bucket_at} />,
                        ],
                        [
                          "First source event",
                          <Time key="first" value={item.first_seen_at} />,
                        ],
                        [
                          "Last source event",
                          <Time key="last" value={item.last_seen_at} />,
                        ],
                      ]}
                    />
                  </>
                ) : (
                  <>
                    <p>
                      Deterministic source-event grouping. Human notes and
                      status do not rewrite the original event window.
                    </p>
                    <Facts
                      values={[
                        [
                          "Device reference",
                          <Reference key="device" value={item.device_id} />,
                        ],
                        [
                          "Responder endpoint",
                          endpoint(item.responder_ip, item.responder_port) +
                            " · " +
                            item.transport,
                        ],
                        [
                          "Source window anchor",
                          <Time key="bucket" value={item.bucket_at} />,
                        ],
                        [
                          "First source event",
                          <Time key="first" value={item.first_seen_at} />,
                        ],
                        [
                          "Last source event",
                          <Time key="last" value={item.last_seen_at} />,
                        ],
                      ]}
                    />
                  </>
                )}
              </section>
              <AssignmentPanel
                target={target}
                expected={item.assigned_user_id}
                changed={changed}
              />
            </div>
            <MembersPanel target={target} openAlert={openAlert} />
            {writable && (
              <AssistancePanel
                key={`${item.kind}:${item.id}:${item.version}:${state.epoch}`}
                target={item}
                reviewDraft={reviewDraft}
                refreshTarget={refresh}
              />
            )}
            <IncidentTimeline target={target} openAlert={openAlert} />
            <div className="activity-grid">
              <NotesPanel target={target} observe={observe} />
              <HistoryPanel
                target={target}
                observe={observe}
                openAlert={openAlert}
              />
            </div>
          </>
        )
      )}
      {editing && (
        <WorkflowDialog
          action={editing.action}
          target={editing.target}
          saved={saved}
          close={() => setEditing(undefined)}
          review={review}
          initialNote={editing.initialNote}
        />
      )}
    </>
  );
}
