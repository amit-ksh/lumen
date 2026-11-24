"use client";

import { useState } from "react";
import type { Outputs } from "../lib/api/client.ts";
import { ErrorPanel, Loading, Pagination, Time, useResource } from "./ui";
import { useSession } from "./session-provider";
import { ConfigurationRetentionReview } from "./configuration-retention-review";
import { ErasedConfiguration } from "./configuration-erasure";
import type { ConfigurationErasureReceipt } from "./configuration-erasure-intent";
import { BaselineEditor } from "./baseline-editor";
import type { BaselineSnapshot } from "./baseline-draft";

export { MappingPanel } from "./mapping-panel";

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
              disabled={segments.isPending || segments.isFetching}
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
          {(segments.isPending || segments.isFetching) && (
            <Loading text="Loading capture segments…" />
          )}
          {segments.data?.next_cursor || cursors.length > 1 ? (
            <Pagination
              label="Baseline capture choices"
              hasNext={!segments.isFetching && !!segments.data?.next_cursor}
              hasPrevious={!segments.isFetching && cursors.length > 1}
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
    version: number;
    erasureId?: string | null;
  }>();
  const [completedOperation, setCompletedOperation] = useState<string>();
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
  const selectedHeader = history.data?.items.find(
    (row) => row.id === historical?.revision,
  );
  const erasureId =
    selectedHeader && "erasure_id" in selectedHeader
      ? selectedHeader.erasure_id
      : historical?.erasureId;
  function refresh() {
    setEditing(false);
    void session.queries.invalidateQueries({ refetchType: "none" });
    void query.refetch();
    void history.refetch();
  }
  function saved(revision: BaselineSnapshot) {
    setAck(revision.version);
    setHistorical({
      baseline: revision.baseline_id,
      revision: revision.id,
      version: revision.version,
    });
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
                    version: item.version,
                    erasureId:
                      "erasure_id" in item ? item.erasure_id : undefined,
                  })
                }
              >
                <strong>
                  Version {item.version} · {item.state}
                  {"erasure_id" in item && " · Content removed"}
                </strong>
                <span>
                  <Time value={item.effective_from} />
                </span>
              </button>
            ))}
            <Pagination
              label="Baseline approval history"
              hasNext={history.data.next_version !== null}
              hasPrevious={versions.length > 1}
              next={() =>
                setVersions([...versions, history.data.next_version!])
              }
              previous={() => setVersions(versions.slice(0, -1))}
            />
          </>
        )}
        {historical &&
          (erasureId !== undefined ? (
            <ErasedConfiguration
              key={historical.revision}
              operationId={erasureId}
              autoOpen={erasureId === completedOperation}
              scope={{
                kind: "baseline",
                parentId: historical.baseline,
                revisionId: historical.revision,
                version: historical.version,
              }}
            >
              {selectedHeader && (
                <p className="small">
                  Recorded <Time value={selectedHeader.recorded_at} /> ·
                  Effective from <Time value={selectedHeader.effective_from} />
                </p>
              )}
            </ErasedConfiguration>
          ) : (
            <HistoricalPolicy
              baseline={historical.baseline}
              revision={historical.revision}
              deviceId={deviceId}
              segmentId={segment}
              onErased={(value) => {
                setHistorical({ ...historical, erasureId: value.id });
                setCompletedOperation(value.id);
                void history.refetch();
              }}
            />
          ))}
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
  deviceId,
  segmentId,
  onErased,
}: {
  baseline: string;
  revision: string;
  deviceId: string;
  segmentId: string;
  onErased: (value: ConfigurationErasureReceipt) => void;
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
      <ConfigurationRetentionReview
        key={revision}
        kind="baseline"
        parentId={baseline}
        revisionId={revision}
        deviceId={deviceId}
        segmentId={segmentId}
        version={query.data.version}
        onErased={onErased}
      />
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
      <h3>Recorded connection byte limit</h3>
      <p>
        {snapshot.connection_byte_limit == null ? (
          "Volume detection disabled"
        ) : (
          <strong>{snapshot.connection_byte_limit} bytes</strong>
        )}
      </p>
      <p className="small">
        NET-004 compares the sum of both recorded directional byte counters
        against this original approved limit. Equality does not trigger. Missing
        counters are unavailable evidence.
      </p>
      <h3>Approved DNS domains · {snapshot.approved_domains?.length ?? 0}</h3>
      {!snapshot.approved_domains?.length ? (
        <p>No approved domains; DNS-001 does not apply.</p>
      ) : (
        <ul className="policy-list">
          {snapshot.approved_domains.map((item) => (
            <li key={item.id}>
              <bdi className="endpoint">{item.suffix}</bdi>
            </li>
          ))}
        </ul>
      )}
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
