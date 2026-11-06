"use client";

import { useState } from "react";
import type { Outputs } from "../lib/api/client.ts";
import { ErrorPanel, Loading, Pagination, Time, useResource } from "./ui";
import { useSession } from "./session-provider";
import { BaselineEditor } from "./baseline-editor";
import type { BaselineSnapshot } from "./baseline-draft";

export function MappingPanel({
  deviceId,
  selectSegment,
}: {
  deviceId: string;
  selectSegment: (id: string) => void;
}) {
  const [cursors, setCursors] = useState<(string | undefined)[]>([undefined]);
  const query = useResource("mappings_api_v1_device_mappings_get", {
    query: { device_id: deviceId, limit: 10, after: cursors.at(-1) },
  });
  return (
    <section className="panel">
      <h2>Static identity configuration</h2>
      <p>
        Published mapping approvals describe configuration. An IP address alone
        does not establish hardware identity.
      </p>
      {query.isPending || query.isFetching ? (
        <Loading />
      ) : query.isError ? (
        <ErrorPanel error={query.error} retry={() => void query.refetch()} />
      ) : (
        <>
          {!query.data.items.length && (
            <p>No static mapping has been configured.</p>
          )}
          {query.data.items.map((mapping) => (
            <MappingHistory
              key={mapping.id}
              id={mapping.id}
              version={mapping.version}
              segment={mapping.capture_segment_id}
              select={() => selectSegment(mapping.capture_segment_id)}
            />
          ))}
          <Pagination
            hasNext={!!query.data.next_cursor}
            hasPrevious={cursors.length > 1}
            next={() => setCursors([...cursors, query.data.next_cursor!])}
            previous={() => setCursors(cursors.slice(0, -1))}
          />
        </>
      )}
    </section>
  );
}
function MappingHistory({
  id,
  version,
  segment,
  select,
}: {
  id: string;
  version: number;
  segment: string;
  select: () => void;
}) {
  const [versions, setVersions] = useState([0]);
  const metadata = useResource(
    "segment_detail_api_v1_capture_segments__segment_id__get",
    { path: { segment_id: segment } },
  );
  const query = useResource(
    "mapping_history_api_v1_device_mappings__mapping_id__revisions_get",
    {
      path: { mapping_id: id },
      query: { limit: 5, after_version: versions.at(-1) },
    },
  );
  return (
    <div className="history-block">
      <h3>{metadata.data?.name ?? "Capture segment"}</h3>
      <p className="break-id">Segment {segment}</p>
      <p className="muted">Latest published version {version}</p>
      <button className="text-button" onClick={select}>
        Review baseline in this segment →
      </button>
      {query.isPending || query.isFetching ? (
        <Loading />
      ) : query.isError ? (
        <ErrorPanel error={query.error} retry={() => void query.refetch()} />
      ) : (
        <>
          {query.data.items.map((revision) => (
            <article className="history-item" key={revision.id}>
              <div className="inline-facts">
                <strong className="endpoint">{revision.address}</strong>
                <span className="pill neutral">
                  v{revision.version} · {revision.state}
                </span>
              </div>
              <p>
                Configured identity confidence:{" "}
                <strong>{revision.identity_confidence}</strong>
              </p>
              <p className="small">
                Effective from <Time value={revision.effective_from} />
                {revision.effective_until && (
                  <>
                    {" "}
                    until <Time value={revision.effective_until} />
                  </>
                )}
              </p>
              <p>{revision.rationale}</p>
            </article>
          ))}
          <Pagination
            hasNext={query.data.next_version !== null}
            hasPrevious={versions.length > 1}
            next={() => setVersions([...versions, query.data.next_version!])}
            previous={() => setVersions(versions.slice(0, -1))}
          />
        </>
      )}
    </div>
  );
}

const gapCopy = {
  missing: "No baseline has been approved for this segment.",
  not_yet_effective: "The approved baseline is scheduled for a later time.",
  retired: "The selected baseline has been retired.",
  expired: "The selected baseline has expired.",
  inventory_archived: "The inventory record is archived.",
  active: "An approved baseline is active for this segment.",
};
export function BaselinePanel({
  deviceId,
  segment,
  setSegment,
  archived = false,
}: {
  deviceId: string;
  segment: string;
  setSegment: (id: string) => void;
  archived?: boolean;
}) {
  const [cursors, setCursors] = useState<(string | undefined)[]>([undefined]);
  const segments = useResource("segments_api_v1_capture_segments_get", {
    query: { limit: 20, after: cursors.at(-1) },
  });
  return (
    <section className="panel">
      <h2>Approved baseline</h2>
      <p>
        Choose a capture segment to review its effective policy and retained
        approvals.
      </p>
      {segments.isError ? (
        <ErrorPanel
          error={segments.error}
          retry={() => void segments.refetch()}
        />
      ) : (
        <>
          <label>
            Capture segment
            <select
              value={segment}
              onChange={(event) => setSegment(event.target.value)}
            >
              <option value="">Choose a capture segment</option>
              {segment &&
                !segments.data?.items.some((item) => item.id === segment) && (
                  <option value={segment}>
                    Selected mapping segment · {segment}
                  </option>
                )}
              {segments.data?.items.map((item) => (
                <option key={item.id} value={item.id}>
                  {item.name}
                </option>
              ))}
            </select>
          </label>
          {segments.data?.next_cursor || cursors.length > 1 ? (
            <Pagination
              hasNext={!!segments.data?.next_cursor}
              hasPrevious={cursors.length > 1}
              next={() => setCursors([...cursors, segments.data!.next_cursor!])}
              previous={() => setCursors(cursors.slice(0, -1))}
            />
          ) : null}
          {segment ? (
            <PolicyContext
              key={segment}
              deviceId={deviceId}
              segment={segment}
              archived={archived}
            />
          ) : (
            <div className="state-panel compact">
              Select a segment to inspect approved configuration.
            </div>
          )}
        </>
      )}
    </section>
  );
}
function PolicyContext({
  deviceId,
  segment,
  archived,
}: {
  deviceId: string;
  segment: string;
  archived: boolean;
}) {
  const { session, state } = useSession();
  const [editing, setEditing] = useState(false);
  const [ack, setAck] = useState<number>();
  const query = useResource("current_api_v1_devices__device_id__baseline_get", {
    path: { device_id: deviceId },
    query: { capture_segment_id: segment },
  });
  const [versions, setVersions] = useState([0]);
  const [historical, setHistorical] = useState<{
    baseline: string;
    revision: string;
  }>();
  const history = useResource(
    "history_api_v1_devices__device_id__baseline_revisions_get",
    {
      path: { device_id: deviceId },
      query: {
        capture_segment_id: segment,
        limit: 5,
        after_version: versions.at(-1),
      },
    },
  );
  function refresh() {
    setEditing(false);
    void session.queries.invalidateQueries({ refetchType: "none" });
    void query.refetch();
    void history.refetch();
  }
  function saved(revision: BaselineSnapshot) {
    setAck(revision.version);
    setHistorical({ baseline: revision.baseline_id, revision: revision.id });
    refresh();
  }
  if (query.isPending || query.isFetching) return <Loading />;
  if (query.isError) return <ErrorPanel error={query.error} retry={refresh} />;
  return (
    <>
      {ack && (
        <p role="status" className="form-notice">
          Publication response received for version {ack}. Review the current
          policy and retained approval history below.
        </p>
      )}
      <div
        className={`policy-state ${query.data.status === "active" ? "soft" : "warning"}`}
      >
        <p>Status at last successful check</p>
        <strong>{gapCopy[query.data.reason]}</strong>
        <p>
          Latest publication: {query.data.published_version || "None"}
          {query.data.selected &&
            ` · selected version ${query.data.selected.version}`}
        </p>
      </div>
      <button className="text-button" onClick={refresh}>
        Refresh approved policy
      </button>
      {state.user?.role === "admin" &&
        !archived &&
        query.data.published_version < 2 ** 31 - 1 && (
          <button
            type="button"
            className="button secondary"
            onClick={() => setEditing(true)}
          >
            Draft baseline approval
          </button>
        )}
      {archived && (
        <p className="form-notice">
          This inventory record is archived. Approved history remains available;
          new publication is unavailable.
        </p>
      )}
      {query.data.status === "active" && query.data.selected && (
        <PolicySnapshot snapshot={query.data.selected} />
      )}
      <details className="approval-history">
        <summary>Approval history</summary>
        {history.isPending || history.isFetching ? (
          <Loading />
        ) : history.isError ? (
          <ErrorPanel
            error={history.error}
            retry={() => void history.refetch()}
          />
        ) : (
          <>
            {!history.data.items.length && <p>No published approvals.</p>}
            {history.data.items.map((item) => (
              <button
                className="history-choice"
                key={item.id}
                onClick={() =>
                  setHistorical({
                    baseline: item.baseline_id,
                    revision: item.id,
                  })
                }
              >
                <strong>
                  Version {item.version} · {item.state}
                </strong>
                <span>
                  <Time value={item.effective_from} />
                </span>
              </button>
            ))}
            <Pagination
              hasNext={history.data.next_version !== null}
              hasPrevious={versions.length > 1}
              next={() =>
                setVersions([...versions, history.data.next_version!])
              }
              previous={() => setVersions(versions.slice(0, -1))}
            />
          </>
        )}
        {historical && (
          <HistoricalPolicy
            baseline={historical.baseline}
            revision={historical.revision}
          />
        )}
      </details>
      {editing && (
        <BaselineEditor
          deviceId={deviceId}
          segment={segment}
          baseline={query.data.baseline_id}
          version={query.data.published_version}
          saved={saved}
          close={() => setEditing(false)}
          review={refresh}
        />
      )}
    </>
  );
}
function HistoricalPolicy({
  baseline,
  revision,
}: {
  baseline: string;
  revision: string;
}) {
  const query = useResource(
    "detail_api_v1_baselines__baseline_id__revisions__revision_id__get",
    { path: { baseline_id: baseline, revision_id: revision } },
  );
  if (query.isPending || query.isFetching) return <Loading />;
  if (query.isError)
    return (
      <ErrorPanel error={query.error} retry={() => void query.refetch()} />
    );
  return (
    <div className="historical-policy">
      <h3>Historical approved configuration · v{query.data.version}</h3>
      <PolicySnapshot snapshot={query.data} />
    </div>
  );
}
type Snapshot = NonNullable<
  Outputs["current_api_v1_devices__device_id__baseline_get"]["selected"]
>;
function PolicySnapshot({ snapshot }: { snapshot: Snapshot }) {
  return (
    <div className="policy-snapshot">
      <p>{snapshot.rationale}</p>
      <p className="small">
        Policy owner <span className="break-id">{snapshot.owner_user_id}</span>.
        Recorded <Time value={snapshot.recorded_at} />.
      </p>
      <p className="small">
        Effective <Time value={snapshot.effective_from} />
        {snapshot.effective_until && (
          <>
            {" "}
            until <Time value={snapshot.effective_until} />
          </>
        )}
      </p>
      <h3>Approved peers · {snapshot.peer_count}</h3>
      {!snapshot.peers.length ? (
        <p>Explicitly approved empty peer policy.</p>
      ) : (
        <ul className="policy-list">
          {snapshot.peers.map((peer) => (
            <li key={peer.id}>
              <span className="endpoint">{peer.address}</span>
              <span>{peer.label ?? "No configured label"}</span>
              <span className="break-id">
                Inventory annotation: {peer.peer_device_id ?? "None"}
              </span>
            </li>
          ))}
        </ul>
      )}
      <h3>Approved service tuples · {snapshot.service_count}</h3>
      {!snapshot.services.length ? (
        <p>Explicitly approved empty service policy.</p>
      ) : (
        <ul className="policy-list">
          {snapshot.services.map((item) => (
            <li key={item.id}>
              <span className="endpoint">
                {item.peer_address ?? "Device-wide"}
              </span>
              <strong>
                {item.transport.toUpperCase()} {item.port ?? "protocol-only"}
              </strong>
              {item.service && <span>Configured label: {item.service}</span>}
            </li>
          ))}
        </ul>
      )}
      <p className="small">
        Approval actor{" "}
        <span className="break-id">{snapshot.approved_by_user_id}</span>
      </p>
    </div>
  );
}
