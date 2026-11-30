"use client";

import { useState } from "react";
import { EmptyState } from "./ui";
import { useSession } from "./session-provider";
import { SegmentEditor } from "./segment-editor";
import { Sensors } from "./sensors";
import type { Segment } from "./identity-draft.ts";
import {
  SegmentHistory,
  SegmentLifecycleDialog,
  type SegmentMode,
} from "./segment-lifecycle";
import {
  Archive01Icon,
  Layers01Icon,
  PencilEdit01Icon,
} from "@hugeicons/core-free-icons";
import {
  ErrorPanel,
  Icon,
  Loading,
  PageHeading,
  Pagination,
  Time,
  useResource,
} from "./ui";

export function Visibility({
  segments = false,
  initialSensorId,
}: {
  segments?: boolean;
  initialSensorId?: string;
}) {
  const [cursors, setCursors] = useState<(string | undefined)[]>([undefined]);
  return segments ? (
    <Segments cursors={cursors} setCursors={setCursors} />
  ) : (
    <Sensors initialId={initialSensorId} />
  );
}
type CursorProps = {
  cursors: (string | undefined)[];
  setCursors: (values: (string | undefined)[]) => void;
};
function Segments({ cursors, setCursors }: CursorProps) {
  const { session, state } = useSession();
  const [editing, setEditing] = useState(false);
  const [ack, setAck] = useState<Segment>();
  const [archived, setArchived] = useState(false);
  const [lifecycle, setLifecycle] = useState<{
    segment: Segment;
    mode: SegmentMode;
  }>();
  const [history, setHistory] = useState<string>();
  const query = useResource("segments_api_v1_capture_segments_get", {
    query: { limit: 20, after: cursors.at(-1), include_archived: archived },
  });
  function refresh() {
    setEditing(false);
    void session.queries.invalidateQueries({ refetchType: "none" });
    if (cursors.length === 1) void query.refetch();
    setCursors([undefined]);
  }
  function saved(segment: Segment) {
    setAck(segment);
    refresh();
  }
  return (
    <>
      <PageHeading
        eyebrow="Capture context"
        title="Capture segments"
        actions={
          <div className="record-tags">
            <button className="button secondary" onClick={refresh}>
              Refresh capture segments
            </button>
            {state.user?.role === "admin" && (
              <button className="button" onClick={() => setEditing(true)}>
                Create capture segment
              </button>
            )}
          </div>
        }
      >
        Approved lab scopes used by static mappings, sensors and baseline
        policies.
      </PageHeading>
      {ack && (
        <p className="form-notice" role="status">
          Capture segment verified: {ack.name} · {ack.slug}. This is
          documentation; capture coverage remains unverified.
        </p>
      )}
      <section className="panel">
        <h2>Configured capture scopes</h2>
        <label className="checkbox-label">
          <input
            type="checkbox"
            checked={archived}
            onChange={(event) => {
              setArchived(event.target.checked);
              setCursors([undefined]);
            }}
          />
          Show archived
        </label>
        {query.isPending || query.isFetching ? (
          <Loading />
        ) : query.isError ? (
          <ErrorPanel error={query.error} retry={() => void query.refetch()} />
        ) : (
          <>
            {!query.data.items.length && (
              <EmptyState
                icon={Layers01Icon}
                title="No capture segments have been configured."
                action={
                  state.user?.role === "admin"
                    ? {
                        label: "Create capture segment",
                        run: () => setEditing(true),
                      }
                    : { label: "Refresh", run: refresh }
                }
              >
                Segments describe where a sensor looks. Without one, sensors and
                baselines have no scope, and nothing is covered.
              </EmptyState>
            )}
            {query.data.items.map((segment) => (
              <article className="segment-card" key={segment.id}>
                <Icon icon={Layers01Icon} size={36} />
                <div>
                  <h3>
                    {segment.name}{" "}
                    {segment.archived_at && (
                      <span className="pill neutral">Archived</span>
                    )}
                  </h3>
                  {segment.description && <p>{segment.description}</p>}
                  <p>{segment.capture_scope}</p>
                  <span className="small muted">
                    {segment.slug} · version {segment.version}
                  </span>
                  {segment.archived_at && (
                    <p className="small muted">
                      Archived <Time value={segment.archived_at} /> ·{" "}
                      {segment.archive_reason}. Existing history stays readable;
                      no new mappings or sensors are accepted.
                    </p>
                  )}
                  <div className="record-tags segment-actions">
                    <button
                      className="button quiet"
                      aria-expanded={history === segment.id}
                      aria-label={`Revision history for ${segment.name}`}
                      onClick={() =>
                        setHistory(
                          history === segment.id ? undefined : segment.id,
                        )
                      }
                    >
                      Revision history
                    </button>
                    {state.user?.role === "admin" && !segment.archived_at && (
                      <>
                        <button
                          className="button secondary"
                          aria-label={`Edit segment ${segment.name}`}
                          onClick={() =>
                            setLifecycle({ segment, mode: "edit" })
                          }
                        >
                          <Icon icon={PencilEdit01Icon} size={18} />
                          Edit segment
                        </button>
                        <button
                          className="button quiet"
                          aria-label={`Archive segment ${segment.name}`}
                          onClick={() =>
                            setLifecycle({ segment, mode: "archive" })
                          }
                        >
                          <Icon icon={Archive01Icon} size={18} />
                          Archive segment
                        </button>
                      </>
                    )}
                    {state.user?.role === "admin" && segment.archived_at && (
                      <button
                        className="button secondary"
                        aria-label={`Restore segment ${segment.name}`}
                        onClick={() =>
                          setLifecycle({ segment, mode: "restore" })
                        }
                      >
                        Restore segment
                      </button>
                    )}
                  </div>
                  {history === segment.id && (
                    <SegmentHistory segment={segment} />
                  )}
                </div>
              </article>
            ))}
            <Pagination
              label="Capture segment pages"
              hasNext={!!query.data.next_cursor}
              hasPrevious={cursors.length > 1}
              next={() => setCursors([...cursors, query.data.next_cursor!])}
              previous={() => setCursors(cursors.slice(0, -1))}
            />
          </>
        )}
      </section>
      {lifecycle && (
        <SegmentLifecycleDialog
          key={lifecycle.segment.id + lifecycle.mode}
          segment={lifecycle.segment}
          mode={lifecycle.mode}
          close={() => setLifecycle(undefined)}
        />
      )}
      {editing && (
        <SegmentEditor
          saved={saved}
          close={() => setEditing(false)}
          reconcile={refresh}
        />
      )}
    </>
  );
}
