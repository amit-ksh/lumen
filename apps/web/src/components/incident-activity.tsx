"use client";

import { useEffect } from "react";
import { NoteContent } from "./note-content";
import type { Outputs } from "../lib/api/client.ts";
import { ErrorPanel, Loading, Time, useResource } from "./ui";
import {
  Facts,
  RecordPager,
  Reference,
  Status,
  usePages,
  type AlertRef,
  type IncidentRef,
} from "./investigation-common";

type Disposition =
  Outputs["incident_history_api_v1_incidents__incident_id__history_get"]["anchor"]["state"];
const actionLabels = {
  created: "Investigation created",
  attached: "Alert attached",
  noted: "Note added",
  assigned: "Assignment changed",
  status_changed: "Status changed",
  reopened: "Investigation reopened",
};
function StateFacts({ state }: { state: Disposition }) {
  return (
    <Facts
      values={[
        ["Human status", <Status key="status" value={state.status} />],
        ["Human version", state.version],
        [
          "Assigned user reference",
          <Reference key="person" value={state.assigned_user_id} />,
        ],
        ["Resolution time", <Time key="resolved" value={state.resolved_at} />],
        ["Resolution reason", state.resolution_reason],
      ]}
    />
  );
}
export function NotesPanel({
  target,
  observe,
}: {
  target: IncidentRef;
  observe: (version: number) => void;
}) {
  const pages = usePages();
  const query = useResource(
    "incident_notes_api_v1_incidents__incident_id__notes_get",
    {
      path: { incident_id: target.id },
      query: { kind: target.kind, limit: 10, after: pages.after },
    },
  );
  const newest =
    !pages.after && !query.isFetching && !query.isError
      ? query.data?.items[0]?.version
      : undefined;
  useEffect(() => {
    if (newest !== undefined) observe(newest);
  }, [newest, observe]);
  return (
    <section className="panel" aria-labelledby="case-notes-title">
      <div className="panel-heading">
        <div>
          <h2 id="case-notes-title">Investigation notes</h2>
          <p>
            Immutable human annotations · No patient or clinical information.
          </p>
        </div>
      </div>
      {query.isPending || query.isFetching ? (
        <Loading text="Loading recorded notes…" />
      ) : query.isError ? (
        <ErrorPanel error={query.error} retry={() => void query.refetch()} />
      ) : (
        <>
          {!query.data.items.length && <p>No notes on this page.</p>}
          <ol className="case-activity">
            {query.data.items.map((note) => (
              <li key={note.id}>
                <div className="activity-heading">
                  <strong>{note.actor_name}</strong>
                  <span className="small">
                    Human version {note.version} ·{" "}
                    <Time value={note.created_at} />
                  </span>
                </div>
                <NoteContent body={note.body} body_format={note.body_format} />
                {note.body_format === "markdown" && (
                  <details>
                    <summary>Original Markdown source</summary>
                    <pre className="note-source" tabIndex={0}>
                      {note.body}
                    </pre>
                  </details>
                )}
                <details>
                  <summary>Note reference</summary>
                  <Reference value={note.id} />
                </details>
              </li>
            ))}
          </ol>
          <RecordPager
            label="Notes"
            pages={pages}
            next={query.data.next_cursor}
          />
        </>
      )}
    </section>
  );
}
export function HistoryPanel({
  target,
  observe,
  openAlert,
}: {
  target: IncidentRef;
  observe: (version: number) => void;
  openAlert: (ref: AlertRef) => void;
}) {
  const pages = usePages();
  const query = useResource(
    "incident_history_api_v1_incidents__incident_id__history_get",
    {
      path: { incident_id: target.id },
      query: { kind: target.kind, limit: 10, after: pages.after },
    },
  );
  const newest =
    !pages.after && !query.isFetching && !query.isError
      ? query.data?.items[0]?.version
      : undefined;
  useEffect(() => {
    if (newest !== undefined) observe(newest);
  }, [newest, observe]);
  return (
    <section className="panel" aria-labelledby="case-history-title">
      <div className="panel-heading">
        <div>
          <h2 id="case-history-title">Human action history</h2>
          <p>
            Recorded in human version order, newest first. Times are server
            record times.
          </p>
        </div>
      </div>
      {query.isPending || query.isFetching ? (
        <Loading text="Loading checked human history…" />
      ) : query.isError ? (
        <ErrorPanel error={query.error} retry={() => void query.refetch()} />
      ) : (
        <>
          <details className="history-anchor">
            <summary>
              Registered starting state · human version{" "}
              {query.data.anchor.state.version}
            </summary>
            <p>
              This history begins with the registered snapshot. Earlier human
              actions are not represented.
            </p>
            <p className="small">
              Registered <Time value={query.data.anchor.registered_at} />
            </p>
            <StateFacts state={query.data.anchor.state} />
          </details>
          {!query.data.items.length && <p>No human actions on this page.</p>}
          <ol className="case-activity">
            {query.data.items.map((entry) => (
              <li key={entry.id}>
                <div className="activity-heading">
                  <strong>
                    {actionLabels[entry.action]} · v{entry.version}
                  </strong>
                  <span className="small">
                    {entry.actor_name} · <Time value={entry.created_at} />
                  </span>
                </div>
                <p className="note-body">{entry.rationale}</p>
                {entry.alert_ref && (
                  <button
                    type="button"
                    className="button secondary"
                    onClick={() => {
                      if (entry.alert_ref) openAlert(entry.alert_ref);
                    }}
                  >
                    Review attached {entry.alert_ref.kind} alert
                  </button>
                )}
                {entry.note_id && (
                  <p className="small">
                    Related note: <Reference value={entry.note_id} />
                  </p>
                )}
                <details>
                  <summary>Recorded state and action reference</summary>
                  <h3>Before this action</h3>
                  {entry.before_state ? (
                    <StateFacts state={entry.before_state} />
                  ) : (
                    <p>No previous human state: manual creation.</p>
                  )}
                  <h3>After this action</h3>
                  <StateFacts state={entry.after_state} />
                  <p className="small">
                    Action reference: <Reference value={entry.operation_id} />
                  </p>
                </details>
              </li>
            ))}
          </ol>
          <RecordPager
            label="Human history"
            pages={pages}
            next={query.data.next_cursor}
          />
        </>
      )}
    </section>
  );
}
