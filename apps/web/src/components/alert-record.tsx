"use client";

import type { ReactNode } from "react";
import { AlertCircleIcon } from "@hugeicons/core-free-icons";
import type { Outputs } from "../lib/api/client.ts";
import { useSession } from "./session-provider";
import {
  ErrorPanel,
  Icon,
  Loading,
  PageHeading,
  Time,
  useResource,
} from "./ui";
import { IdentityConfidenceCopy, IdentityMethodBadge } from "./identity-badge";
import {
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
  usePages,
  type AlertRef,
} from "./investigation-common";

type Evidence =
  Outputs["alert_evidence_api_v1_alerts__alert_id__evidence_get"]["items"][number];
type EventFact = Extract<Evidence, { kind: "network" }>["event"];
const reasons = {
  peer_not_approved: "Responder peer was outside the original approved policy",
  port_transport_not_approved:
    "Responder port and transport were outside the original approved policy",
  connection_byte_limit_exceeded:
    "Recorded connection volume exceeded the original approved limit",
  failure_threshold: "The stored event-time failure threshold was met",
};
export function EventFacts({
  event,
  openEvent,
}: {
  event: EventFact;
  openEvent?: (id: string) => void;
}) {
  return (
    <>
      <Facts
        values={[
          [
            "Source observed time",
            <Time key="observed" value={event.observed_at} />,
          ],
          [
            "Server receive time",
            <Time key="received" value={event.received_at} />,
          ],
          [
            "Historical configuration time",
            <Time key="snapshot" value={event.snapshot_at} />,
          ],
          [
            "Time quality",
            event.time_quality === "normal" ? "Normal" : "Clock skew suspected",
          ],
          ["Origin address", event.origin_ip],
          [
            "Responder endpoint",
            endpoint(event.responder_ip, event.responder_port) +
              " · " +
              event.transport,
          ],
          ["Recorded connection state", event.connection_state],
          [
            "Identity method / confidence",
            event.identity_method + " · " + event.identity_confidence,
          ],
          ["Historical policy context", event.baseline_reason],
          ["Fixture provenance", event.fixture_id + " · " + event.clock_basis],
        ]}
      />
      <details>
        <summary>Original source and configuration references</summary>
        <Facts
          values={[
            ["Event reference", <Reference key="event" value={event.id} />],
            [
              "Device reference",
              <Reference key="device" value={event.device_id} />,
            ],
            [
              "Sensor reference",
              <Reference key="sensor" value={event.sensor_id} />,
            ],
            [
              "Capture segment reference",
              <Reference key="segment" value={event.capture_segment_id} />,
            ],
            [
              "Source session reference",
              <Reference key="source" value={event.source_session_id} />,
            ],
            [
              "Mapping reference",
              <Reference key="mapping" value={event.mapping_id} />,
            ],
            [
              "Original mapping revision",
              <Reference
                key="mapping-revision"
                value={event.mapping_revision_id}
              />,
            ],
            [
              "Baseline reference",
              <Reference key="baseline" value={event.baseline_id} />,
            ],
            [
              "Original baseline revision",
              <Reference
                key="baseline-revision"
                value={event.baseline_revision_id}
              />,
            ],
          ]}
        />
      </details>
      {openEvent && (
        <button
          type="button"
          className="button secondary"
          onClick={() => openEvent(event.id)}
        >
          Review full normalized event
        </button>
      )}
    </>
  );
}
function VolumeFacts({
  volume,
  restricted,
  retry,
}: {
  volume: Extract<Evidence, { kind: "network" }>["volume"];
  restricted: boolean;
  retry: () => void;
}) {
  if (restricted)
    return (
      <div role="group" aria-label="Recorded connection volume">
        <h4>Recorded connection bytes</h4>
        <p>
          Recorded byte values are available to analysts and administrators.
        </p>
      </div>
    );
  let total: string | undefined;
  if (volume) {
    const values = [
      volume.origin_bytes,
      volume.response_bytes,
      volume.connection_byte_limit,
    ];
    if (
      values.every(
        (value) =>
          value.trim() === value && /^(?:0|[1-9][0-9]{0,18})$/.test(value),
      )
    ) {
      const numbers = values.map((value) => BigInt(value));
      const [origin, response, limit] = numbers;
      if (
        numbers.every((value) => value <= BigInt("9223372036854775807")) &&
        limit > BigInt(0) &&
        origin + response > limit
      ) {
        total = (origin + response).toString();
      }
    }
  }
  return (
    <div role="group" aria-label="Recorded connection volume">
      <h4>Recorded connection bytes</h4>
      {total !== undefined && volume ? (
        <>
          <Facts
            values={[
              ["Origin recorded bytes", volume.origin_bytes + " bytes"],
              ["Response recorded bytes", volume.response_bytes + " bytes"],
              ["Recorded total", total + " bytes"],
              [
                "Original approved limit",
                volume.connection_byte_limit + " bytes",
              ],
            ]}
          />
          <p className="small">
            Origin plus response bytes strictly exceeded the limit in the
            original baseline revision. Equality does not trigger. These are
            recorded metadata counters; capture coverage remains unverified.
          </p>
        </>
      ) : (
        <>
          <p role="alert">Original recorded volume could not be verified.</p>
          <button type="button" className="text-button" onClick={retry}>
            Refresh original evidence
          </button>
        </>
      )}
    </div>
  );
}
type DnsEntry = Extract<Evidence, { kind: "dns_observation" }>;
/** Observed names are untrusted text: rendered as React text inside bdi, never as markup. */
function DnsObservationFacts({ entry }: { entry: DnsEntry }) {
  return (
    <>
      <h3>Query name outside the approved domain snapshot</h3>
      {entry.names_withheld ? (
        <p className="small">
          Observed names are withheld for your role. Counts, times and
          classification remain visible.
        </p>
      ) : (
        <p>
          Observed query name: <bdi className="mono">{entry.query}</bdi>
        </p>
      )}
      <Facts
        values={[
          [
            "Source observed time",
            <Time key="observed" value={entry.observed_at} />,
          ],
          [
            "Server receive time",
            <Time key="received" value={entry.received_at} />,
          ],
          ["Time quality", entry.time_quality],
          [
            "Query type and response code",
            entry.qtype + " · " + (entry.rcode ?? "none recorded"),
          ],
          [
            "Resolver endpoint",
            endpoint(entry.responder_ip, entry.responder_port) +
              " · " +
              entry.transport,
          ],
          ["Origin address", entry.origin_ip],
          [
            "Identity",
            entry.identity_method +
              " · confidence " +
              entry.identity_confidence,
          ],
          ["Device reference", <Reference key="d" value={entry.device_id} />],
          [
            "Baseline revision",
            "version " +
              entry.baseline_version +
              " · " +
              entry.baseline_state +
              (entry.baseline_erased ? " · content erased" : ""),
          ],
          [
            "Approved domain snapshot",
            entry.approved_domains === null ? (
              "Withheld"
            ) : (
              <span key="domains">
                {entry.approved_domains.map((suffix) => (
                  <bdi key={suffix} className="mono">
                    {suffix}{" "}
                  </bdi>
                ))}
              </span>
            ),
          ],
        ]}
      />
      <p className="small">
        Observation reference: <Reference value={entry.observation_id} />
      </p>
    </>
  );
}
type IdentityEntry = Extract<Evidence, { kind: "identity_evaluation" }>;
/** Hardware addresses are untrusted text: rendered as React text inside bdi, never as markup. */
function IdentityEvaluationFacts({ entry }: { entry: IdentityEntry }) {
  const conflict = entry.rule_id === "ID-002";
  return (
    <>
      <h3>
        {conflict
          ? "Address claimed by more than one hardware address"
          : "Approved hardware address observed at a new address"}
      </h3>
      {entry.macs_withheld ? (
        <p className="small">
          Hardware addresses are withheld for your role. Counts, times and
          classification remain visible.
        </p>
      ) : (
        <p>
          Observed hardware address: <bdi className="mono">{entry.mac}</bdi>
        </p>
      )}
      <Facts
        values={[
          [
            "Source observed time",
            <Time key="observed" value={entry.observed_at} />,
          ],
          [
            "Server receive time",
            <Time key="received" value={entry.received_at} />,
          ],
          ["Time quality", entry.time_quality],
          [
            "Observation",
            entry.observation_kind === "dhcp_lease"
              ? "DHCP lease" +
                (entry.lease_seconds ? " · " + entry.lease_seconds + " s" : "")
              : "ARP observation",
          ],
          ["Observed address", entry.address],
          conflict
            ? [
                "Conflict window",
                "within " + entry.window_seconds + " seconds on one segment",
              ]
            : ["Previous sighting address", entry.prior_address ?? "none"],
          [
            "Identity",
            <IdentityMethodBadge
              key="method"
              method={entry.identity_method}
              confidence={entry.identity_confidence}
            />,
          ],
          ["Device reference", <Reference key="d" value={entry.device_id} />],
          [
            "Binding revision",
            <Reference key="b" value={entry.binding_revision_id} />,
          ],
        ]}
      />
      <h4>Witness snapshot · {entry.witnesses.length}</h4>
      <ul className="policy-list">
        {entry.witnesses.map((witness) => (
          <li key={witness.observation_id}>
            <span>
              <Time value={witness.observed_at} /> ·{" "}
              {witness.observation_kind === "dhcp_lease" ? "DHCP" : "ARP"}
              {witness.mac !== null && (
                <>
                  {" "}
                  · <bdi className="mono">{witness.mac}</bdi>
                </>
              )}
            </span>
            <span className="break-id small">{witness.observation_id}</span>
          </li>
        ))}
      </ul>
      <IdentityConfidenceCopy />
      <p className="small">
        Evaluation reference: <Reference value={entry.evaluation_id} />
      </p>
    </>
  );
}
function EvidencePanel({
  target,
  openEvent,
}: {
  target: AlertRef;
  openEvent?: (id: string) => void;
}) {
  const { state } = useSession();
  const mayReadVolume =
    state.user?.role === "admin" || state.user?.role === "analyst";
  const pages = usePages();
  const query = useResource(
    "alert_evidence_api_v1_alerts__alert_id__evidence_get",
    {
      path: { alert_id: target.id },
      query: { kind: target.kind, limit: 10, after: pages.after },
    },
  );
  return (
    <section className="panel" aria-labelledby="alert-evidence-title">
      <div className="panel-heading">
        <div>
          <h2 id="alert-evidence-title">Original investigative evidence</h2>
          <p>
            Stored facts and configuration references. Human decisions do not
            rewrite this evidence.
          </p>
        </div>
      </div>
      {query.isPending || query.isFetching ? (
        <Loading text="Loading original owned evidence…" />
      ) : query.isError ? (
        <ErrorPanel error={query.error} retry={() => void query.refetch()} />
      ) : (
        <>
          <p className="small">
            Matched evaluations at this read: {query.data.total_matches}.{" "}
            {query.data.items.length} records on this page.
          </p>
          {!query.data.items.length && <p>No evidence on this page.</p>}
          <ol className="case-activity">
            {query.data.items.map((entry) => (
              <li
                key={
                  entry.kind === "network"
                    ? entry.evaluation_id
                    : entry.kind === "dns_observation"
                      ? entry.observation_id
                      : entry.kind === "identity_evaluation"
                        ? entry.evaluation_id
                        : entry.episode.id
                }
              >
                {entry.kind === "dns_observation" ? (
                  <DnsObservationFacts entry={entry} />
                ) : entry.kind === "identity_evaluation" ? (
                  <IdentityEvaluationFacts entry={entry} />
                ) : entry.kind === "sensor" ? (
                  <>
                    <h3>Server-derived sensor gap</h3>
                    <SensorEpisodeFacts episode={entry.episode} />
                  </>
                ) : (
                  <>
                    <h3>{reasons[entry.reason]}</h3>
                    {entry.reason === "connection_byte_limit_exceeded" && (
                      <VolumeFacts
                        volume={entry.volume}
                        restricted={!mayReadVolume}
                        retry={() => void query.refetch()}
                      />
                    )}
                    <EventFacts event={entry.event} openEvent={openEvent} />
                    <p className="small">
                      Evaluation reference:{" "}
                      <Reference value={entry.evaluation_id} />
                    </p>
                  </>
                )}
              </li>
            ))}
          </ol>
          <RecordPager
            label="Alert evidence"
            pages={pages}
            next={query.data.next_cursor}
          />
        </>
      )}
    </section>
  );
}
function FailureWindows({
  target,
  openEvent,
}: {
  target: AlertRef;
  openEvent?: (id: string) => void;
}) {
  const pages = usePages();
  const query = useResource(
    "failure_snapshots_api_v1_alerts__alert_id__failure_snapshots_get",
    {
      path: { alert_id: target.id },
      query: { kind: target.kind, limit: 5, after: pages.after },
    },
  );
  return (
    <section className="panel" aria-labelledby="failure-window-title">
      <div className="panel-heading">
        <div>
          <h2 id="failure-window-title">NET-003 event-time windows</h2>
          <p>
            Original positive snapshots and their five stored witness events.
          </p>
        </div>
      </div>
      {query.isPending || query.isFetching ? (
        <Loading text="Loading original event-time windows…" />
      ) : query.isError ? (
        <ErrorPanel error={query.error} retry={() => void query.refetch()} />
      ) : !query.data.applicable ? (
        <p>NET-003 window evidence does not apply to this rule.</p>
      ) : (
        <>
          {!query.data.items.length && (
            <p>No positive window snapshots on this page.</p>
          )}
          {query.data.items.map((window) => (
            <article className="window-snapshot" key={window.id}>
              <h3>
                Original qualifying count: {window.qualifying_count} · Threshold{" "}
                {window.threshold} within {window.window_seconds} seconds
              </h3>
              <p className="small">
                Snapshot recorded <Time value={window.recorded_at} />. Witnesses
                are selected stored evidence, not a list of every qualifying
                event.
              </p>
              <details>
                <summary>Original window anchor</summary>
                <EventFacts event={window.anchor} openEvent={openEvent} />
              </details>
              <ol className="window-witnesses">
                {window.witnesses.map((witness, index) => (
                  <li key={witness.id}>
                    <details>
                      <summary>
                        Stored witness {index + 1} ·{" "}
                        <Time value={witness.observed_at} />
                      </summary>
                      <EventFacts event={witness} openEvent={openEvent} />
                    </details>
                  </li>
                ))}
              </ol>
              <p className="small">
                Snapshot reference: <Reference value={window.id} />
              </p>
            </article>
          ))}
          <RecordPager
            label="Failure windows"
            pages={pages}
            next={query.data.next_cursor}
          />
        </>
      )}
    </section>
  );
}

export function AlertRecord({
  target,
  back,
  openEvent,
  relatedCases,
  backLabel = "Back to alerts",
}: {
  target: AlertRef;
  back: () => void;
  openEvent?: (id: string) => void;
  relatedCases: ReactNode;
  backLabel?: string;
}) {
  const { session, state } = useSession();
  const query = useResource("alert_detail_api_v1_alerts__alert_id__get", {
    path: { alert_id: target.id },
    query: { kind: target.kind },
  });
  const mayReadEvents =
    state.user?.role === "admin" || state.user?.role === "analyst";
  const item = query.data;
  function refresh() {
    void session.queries.invalidateQueries({ refetchType: "none" });
    void query.refetch();
  }
  return (
    <>
      <BackButton label={backLabel} back={back} />
      {query.isPending || query.isFetching ? (
        <Loading text="Loading the current investigative signal…" />
      ) : query.isError ? (
        <ErrorPanel error={query.error} retry={refresh} />
      ) : (
        item && (
          <>
            <PageHeading
              eyebrow={kindLabels[item.kind] + " signal"}
              title={item.title}
              actions={
                <RefreshButton busy={query.isFetching} refresh={refresh} />
              }
            >
              {item.description}
            </PageHeading>
            <InvestigationCaveat />
            <div className="bento-detail">
              <section className="panel" aria-labelledby="alert-signal-title">
                <div className="panel-heading">
                  <div>
                    <h2 id="alert-signal-title">
                      <Icon icon={AlertCircleIcon} size={36} /> Rule-generated
                      signal
                    </h2>
                    <p>
                      Severity, evidence confidence and identity confidence
                      describe different properties.
                    </p>
                  </div>
                </div>
                <div className="record-badges">
                  <Severity value={item.severity} />
                  <span className="pill">
                    Evidence confidence: {item.evidence_confidence}
                  </span>
                  <span className="pill">
                    Identity confidence: {item.identity_confidence}
                  </span>
                </div>
                <Facts
                  values={[
                    ["Alert reference", <Reference key="id" value={item.id} />],
                    [
                      "Deterministic rule",
                      item.rule_id + " · version " + item.rule_version,
                    ],
                    [
                      "Rule specification digest",
                      <Reference key="digest" value={item.spec_sha256} />,
                    ],
                    [
                      "Alert record created",
                      <Time key="created" value={item.created_at} />,
                    ],
                    [
                      "Alert record updated",
                      <Time key="updated" value={item.updated_at} />,
                    ],
                  ]}
                />
                {item.kind === "sensor" ? (
                  <SensorEpisodeFacts episode={item.episode} />
                ) : item.kind === "signal" ? (
                  <Facts
                    values={[
                      ["Signal family", item.family],
                      [
                        "Subject",
                        item.device_id ? (
                          <Reference key="device" value={item.device_id} />
                        ) : (
                          "Segment address " + (item.subject_ip ?? "unknown")
                        ),
                      ],
                      [
                        "Source grouping window",
                        <Time key="anchor" value={item.bucket_at} />,
                      ],
                      [
                        "First source event",
                        <Time key="first" value={item.first_seen_at} />,
                      ],
                      [
                        "Last source event",
                        <Time key="last" value={item.last_seen_at} />,
                      ],
                      ["Recorded matched observations", item.match_count],
                    ]}
                  />
                ) : (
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
                        "Source grouping window",
                        <Time key="anchor" value={item.bucket_at} />,
                      ],
                      [
                        "First source event",
                        <Time key="first" value={item.first_seen_at} />,
                      ],
                      [
                        "Last source event",
                        <Time key="last" value={item.last_seen_at} />,
                      ],
                      ["Recorded matched evaluations", item.match_count],
                    ]}
                  />
                )}
              </section>
              <EvidencePanel
                target={target}
                openEvent={mayReadEvents ? openEvent : undefined}
              />
              <FailureWindows
                target={target}
                openEvent={mayReadEvents ? openEvent : undefined}
              />
              {relatedCases}
            </div>
          </>
        )
      )}
    </>
  );
}
