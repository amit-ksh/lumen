"use client";

import { useState } from "react";
import { useSession } from "./session-provider";
import { SegmentEditor } from "./segment-editor";
import type { Segment } from "./identity-draft.ts";
import {
  Radar01Icon,
  RefreshIcon,
  Layers01Icon,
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

export function Visibility({ segments = false }: { segments?: boolean }) {
  const [cursors, setCursors] = useState<(string | undefined)[]>([undefined]);
  return segments ? (
    <Segments cursors={cursors} setCursors={setCursors} />
  ) : (
    <Sensors cursors={cursors} setCursors={setCursors} />
  );
}
type CursorProps = {
  cursors: (string | undefined)[];
  setCursors: (values: (string | undefined)[]) => void;
};
function Sensors({ cursors, setCursors }: CursorProps) {
  const query = useResource("sensors_api_v1_sensors_get", {
    query: { limit: 20, after: cursors.at(-1) },
  });
  return (
    <>
      <PageHeading
        eyebrow="Observation visibility"
        title="Sensors"
        actions={
          <button
            className="button secondary"
            onClick={() => void query.refetch()}
            disabled={query.isFetching}
          >
            <Icon icon={RefreshIcon} size={18} />
            Refresh
          </button>
        }
      >
        Collector contact and declared capture context.
      </PageHeading>
      <div className="visibility-note">
        <Icon icon={Radar01Icon} size={40} />
        <div>
          <strong>Contact and coverage are separate signals</strong>
          <p>
            Heartbeat timestamps describe sensor contact. Capture coverage and
            device availability remain unverified.
          </p>
        </div>
      </div>
      <section className="panel">
        <h2>Registered sensors</h2>
        {query.isPending || query.isFetching ? (
          <Loading />
        ) : query.isError ? (
          <ErrorPanel error={query.error} retry={() => void query.refetch()} />
        ) : (
          <>
            {!query.data.items.length && (
              <div className="state-panel">
                No sensors have been registered in this workspace.
              </div>
            )}
            <div className="sensor-grid">
              {query.data.items.map((sensor) => (
                <article className="sensor-card" key={sensor.id}>
                  <div className="panel-heading">
                    <div>
                      <h3>{sensor.name}</h3>
                      <p>{sensor.slug}</p>
                    </div>
                    <span
                      className={`pill ${sensor.health.state === "recent" ? "soft" : "warning"}`}
                    >
                      {sensor.health.state === "recent"
                        ? "Recent contact"
                        : sensor.health.state === "stale"
                          ? "Stale contact"
                          : "Contact unknown"}
                    </span>
                  </div>
                  <dl>
                    <dt>Last contact</dt>
                    <dd>
                      <Time value={sensor.last_seen_at} />
                    </dd>
                    <dt>Declared capture mode</dt>
                    <dd>{sensor.capture_mode}</dd>
                    <dt>Capture scope</dt>
                    <dd>{sensor.capture_scope}</dd>
                    <dt>Credential status</dt>
                    <dd>{sensor.credential_status.replaceAll("_", " ")}</dd>
                  </dl>
                  <p className="small">{sensor.coverage_note}</p>
                </article>
              ))}
            </div>
            <Pagination
              label="Registered sensor pages"
              hasNext={!!query.data.next_cursor}
              hasPrevious={cursors.length > 1}
              next={() => setCursors([...cursors, query.data.next_cursor!])}
              previous={() => setCursors(cursors.slice(0, -1))}
            />
          </>
        )}
      </section>
    </>
  );
}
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
