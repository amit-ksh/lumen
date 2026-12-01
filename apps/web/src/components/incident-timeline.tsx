"use client";

import "../app/timeline.css";
import { useMemo, useState } from "react";
import {
  AlertCircleIcon,
  Briefcase01Icon,
  Link01Icon,
  Note01Icon,
  RefreshIcon,
  UserIcon,
  Flag01Icon,
} from "@hugeicons/core-free-icons";
import { ErrorPanel, Icon, Loading, Time, useResource } from "./ui";
import { NoteContent } from "./note-content";
import type { AlertRef, IncidentRef } from "./investigation-common";
import {
  buildTimeline,
  type TimelineEntry,
  type TimelineKind,
} from "./incident-timeline-model";

const icons: Record<TimelineKind, Parameters<typeof Icon>[0]["icon"]> = {
  created: Briefcase01Icon,
  attached: Link01Icon,
  noted: Note01Icon,
  status_changed: Flag01Icon,
  reopened: RefreshIcon,
  assigned: UserIcon,
  alert: AlertCircleIcon,
};
const PAGE = 50;

/** One bounded read each of history, notes and linked alerts. */
export function useTimelineData(target: IncidentRef) {
  const path = { incident_id: target.id };
  const query = { kind: target.kind, limit: PAGE };
  const history = useResource(
    "incident_history_api_v1_incidents__incident_id__history_get",
    { path, query },
  );
  const notes = useResource(
    "incident_notes_api_v1_incidents__incident_id__notes_get",
    { path, query },
  );
  const alerts = useResource(
    "incident_alerts_api_v1_incidents__incident_id__alerts_get",
    { path, query },
  );
  const entries = useMemo(
    () =>
      history.data && notes.data && alerts.data
        ? buildTimeline({
            history: history.data.items,
            notes: notes.data.items,
            alerts: alerts.data.items,
          })
        : undefined,
    [history.data, notes.data, alerts.data],
  );
  const truncated =
    !!history.data?.next_cursor ||
    !!notes.data?.next_cursor ||
    !!alerts.data?.next_cursor;
  const failed = [history, notes, alerts].find((item) => item.isError);
  return {
    entries,
    truncated,
    pending: history.isPending || notes.isPending || alerts.isPending,
    error: failed?.error,
    retry: () => {
      void history.refetch();
      void notes.refetch();
      void alerts.refetch();
    },
  };
}

export function TimelineList({
  entries,
  openAlert,
}: {
  entries: TimelineEntry[];
  openAlert?: (ref: AlertRef) => void;
}) {
  return (
    <ol className="timeline">
      {entries.map((entry) => (
        <li key={entry.key} className={"timeline-item kind-" + entry.kind}>
          <span className="timeline-dot" aria-hidden="true">
            <Icon icon={icons[entry.kind]} size={18} strokeWidth={2} />
          </span>
          <div className="timeline-body">
            <div className="timeline-head">
              <strong>{entry.title}</strong>
              <span className="timeline-when">
                <Time value={entry.at} />
                {entry.until && entry.until !== entry.at && (
                  <>
                    {" to "}
                    <Time value={entry.until} />
                  </>
                )}
              </span>
            </div>
            <p className="timeline-basis small">
              <span className="pill neutral">
                {entry.basis === "source_event"
                  ? "Source event time"
                  : "Server record time"}
              </span>
              {entry.recordedAt && (
                <span>
                  Recorded <Time value={entry.recordedAt} />
                </span>
              )}
              {entry.actor && <span>{entry.actor}</span>}
            </p>
            {entry.note ? (
              <NoteContent
                body={entry.note.body}
                body_format={entry.note.body_format}
                headingLevel={3}
              />
            ) : (
              entry.text && <p className="timeline-text">{entry.text}</p>
            )}
            {entry.alert && openAlert && (
              <button
                type="button"
                className="button secondary timeline-action"
                onClick={() => openAlert(entry.alert!)}
              >
                Review {entry.alert.kind} alert
              </button>
            )}
          </div>
        </li>
      ))}
    </ol>
  );
}

export function IncidentTimeline({
  target,
  openAlert,
}: {
  target: IncidentRef;
  openAlert: (ref: AlertRef) => void;
}) {
  // Read only on request: the panels below already page the same records, and
  // three extra lists on every human action would spend the investigation read budget.
  const [open, setOpen] = useState(false);
  return (
    <section className="panel" aria-labelledby="case-timeline-title">
      <div className="panel-heading">
        <div>
          <h2 id="case-timeline-title">Investigation timeline</h2>
          <p>
            Human actions, notes and linked alerts in time order, oldest first.
            Each entry names its clock: source event time or server record time.
          </p>
        </div>
        <button
          type="button"
          className="button secondary"
          aria-expanded={open}
          aria-controls="case-timeline-body"
          onClick={() => setOpen((value) => !value)}
        >
          {open ? "Hide timeline" : "Show timeline"}
        </button>
      </div>
      <div id="case-timeline-body" hidden={!open}>
        {open && <TimelineBody target={target} openAlert={openAlert} />}
      </div>
    </section>
  );
}

function TimelineBody({
  target,
  openAlert,
}: {
  target: IncidentRef;
  openAlert: (ref: AlertRef) => void;
}) {
  const data = useTimelineData(target);
  if (data.error) return <ErrorPanel error={data.error} retry={data.retry} />;
  if (data.pending || !data.entries)
    return <Loading text="Merging recorded activity…" />;
  return (
    <>
      {data.entries.length === 0 ? (
        <p>No recorded activity yet.</p>
      ) : (
        <TimelineList entries={data.entries} openAlert={openAlert} />
      )}
      {data.truncated && (
        <p className="small muted">
          Only the newest {PAGE} records of each kind were read. Older activity
          is in the panels below.
        </p>
      )}
    </>
  );
}
