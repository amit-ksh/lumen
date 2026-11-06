"use client";

import type { Inputs } from "../lib/api/client.ts";
import { useSession } from "./session-provider";
import { ErrorPanel, Loading, Time, useResource } from "./ui";
import {
  endpoint,
  RecordPager,
  Reference,
  RefreshButton,
  usePages,
} from "./investigation-common";

type EventFilters = Omit<
  NonNullable<Inputs["events_api_v1_events_get"]["query"]>,
  "limit" | "after"
>;
type Props = { deviceId: string; openEvents?: (filters: EventFilters) => void };

export function DevicePeers(props: Props) {
  return <PeerRecords key={props.deviceId} {...props} />;
}

function PeerRecords({ deviceId, openEvents }: Props) {
  const { state } = useSession();
  const mayReadEvents =
    state.user?.role === "admin" || state.user?.role === "analyst";
  const pages = usePages();
  const resource = useResource(
    "observed_peers_api_v1_devices__device_id__peers_get",
    {
      path: { device_id: deviceId },
      query: { limit: 10, after: pages.after },
    },
  );
  return (
    <section className="panel" aria-label="Observed peer metadata">
      <header className="panel-heading">
        <div>
          <h2>Observed peers</h2>
          <p>
            Retained records attributed to this device at observation time.
            Service was not observed.
          </p>
        </div>
        <RefreshButton
          busy={resource.isFetching}
          refresh={() => void resource.refetch()}
        />
      </header>
      {resource.isError ? (
        <ErrorPanel
          error={resource.error}
          retry={() => void resource.refetch()}
        />
      ) : resource.isPending || resource.isFetching ? (
        <Loading text="Loading original observed peer groups…" />
      ) : resource.data.items.length ? (
        <div
          className="table-scroll"
          role="region"
          aria-label="Observed endpoints and original clocks"
          tabIndex={0}
        >
          <table>
            <thead>
              <tr>
                <th scope="col">Responder endpoint</th>
                <th scope="col">Recorded events</th>
                <th scope="col">Original identity confidence</th>
                <th scope="col">Source observed range</th>
                <th scope="col">Server receive range</th>
                <th scope="col">Capture segment</th>
                <th scope="col">Evidence access</th>
              </tr>
            </thead>
            <tbody>
              {resource.data.items.map((peer) => (
                <tr
                  key={[
                    peer.capture_segment_id,
                    peer.responder_ip,
                    peer.responder_port,
                    peer.transport,
                  ].join("|")}
                >
                  <th scope="row">
                    <span className="endpoint">
                      {endpoint(peer.responder_ip, peer.responder_port)}
                    </span>
                    <span className="cell-detail">
                      {peer.transport} · Service not observed
                    </span>
                  </th>
                  <td>
                    {peer.event_count}
                    <span className="cell-detail">
                      {peer.skew_suspected_count} with suspected clock skew
                    </span>
                  </td>
                  <td>
                    High {peer.identity_confidence_counts.high}
                    <span className="cell-detail">
                      Medium {peer.identity_confidence_counts.medium}
                    </span>
                    <span className="cell-detail">
                      Low {peer.identity_confidence_counts.low} · Unknown{" "}
                      {peer.identity_confidence_counts.unknown}
                    </span>
                  </td>
                  <td>
                    <Time value={peer.first_observed_at} />
                    <span className="cell-detail">
                      to <Time value={peer.last_observed_at} />
                    </span>
                  </td>
                  <td>
                    <Time value={peer.first_received_at} />
                    <span className="cell-detail">
                      to <Time value={peer.last_received_at} />
                    </span>
                  </td>
                  <td>
                    <Reference value={peer.capture_segment_id} />
                  </td>
                  <td>
                    {mayReadEvents && openEvents ? (
                      <button
                        type="button"
                        className="record-link"
                        onClick={() =>
                          openEvents({
                            device_id: deviceId,
                            capture_segment_id: peer.capture_segment_id,
                            responder_ip: peer.responder_ip,
                            responder_port: peer.responder_port,
                            transport: peer.transport,
                          })
                        }
                      >
                        Review matching metadata
                      </button>
                    ) : (
                      <span className="muted">Selected summary only</span>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <div className="state-panel">
          No retained peer observations for this original device attribution.
          This may reflect a visibility or identity gap.
        </div>
      )}
      <RecordPager
        label="Observed peers"
        pages={pages}
        busy={resource.isFetching}
        next={resource.isError ? null : (resource.data?.next_cursor ?? null)}
      />
    </section>
  );
}
