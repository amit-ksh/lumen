"use client";

import { useState } from "react";
import { useSession } from "./session-provider";
import { SegmentEditor } from "./segment-editor";
import { Sensors } from "./sensors";
import type { Segment } from "./identity-draft.ts";
import { Layers01Icon } from "@hugeicons/core-free-icons";
import {
  ErrorPanel,
  Icon,
  Loading,
  PageHeading,
  Pagination,
  useResource,
} from "./ui";

export function Visibility({ segments = false }: { segments?: boolean }) {
  const [cursors, setCursors] = useState<(string | undefined)[]>([undefined]);
  return segments ? (
    <Segments cursors={cursors} setCursors={setCursors} />
  ) : (
    <Sensors />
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
  const query = useResource("segments_api_v1_capture_segments_get", {
    query: { limit: 20, after: cursors.at(-1) },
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
        {query.isPending || query.isFetching ? (
          <Loading />
        ) : query.isError ? (
          <ErrorPanel error={query.error} retry={() => void query.refetch()} />
        ) : (
          <>
            {!query.data.items.length && (
              <div className="state-panel">
                No capture segments have been configured.
              </div>
            )}
            {query.data.items.map((segment) => (
              <article className="segment-card" key={segment.id}>
                <Icon icon={Layers01Icon} size={36} />
                <div>
                  <h3>{segment.name}</h3>
                  <p>{segment.capture_scope}</p>
                  <span className="small muted">{segment.slug}</span>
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
