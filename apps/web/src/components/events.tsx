"use client";

import { EmptyState } from "./ui";
import { Activity01Icon } from "@hugeicons/core-free-icons";
import { useState, type FormEvent } from "react";
import type { Inputs } from "../lib/api/client.ts";
import { useSession } from "./session-provider";
import { SavedFilters } from "./saved-filters";
import { StatStrip, tally } from "./stat-strip";
import { CsvSelection } from "./csv-selection";
import { ErrorPanel, Loading, PageHeading, Time, useResource } from "./ui";
import {
  BackButton,
  endpoint,
  Facts,
  InvestigationCaveat,
  RecordPager,
  Reference,
  RefreshButton,
  usePages,
} from "./investigation-common";

type EventFilters = NonNullable<Inputs["events_api_v1_events_get"]["query"]>;
const references = [
  ["device_id", "Device reference"],
  ["sensor_id", "Sensor reference"],
  ["capture_segment_id", "Capture segment reference"],
  ["source_session_id", "Source session reference"],
] as const;
const uuidPattern =
  "[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}";
function flag(value: boolean | null) {
  return value === null ? "Not recorded" : value ? "True" : "False";
}

export function EventRecord({ id, back }: { id: string; back: () => void }) {
  const { state } = useSession();
  return state.user?.role === "admin" || state.user?.role === "analyst" ? (
    <AuthorizedEventRecord id={id} back={back} />
  ) : (
    <>
      <BackButton label="Back to investigations" back={back} />
      <section className="panel">
        <h1>Network event access</h1>
        <p>
          Full normalized metadata requires analyst or administrator access.
        </p>
      </section>
    </>
  );
}

function AuthorizedEventRecord({ id, back }: { id: string; back: () => void }) {
  const query = useResource("event_detail_api_v1_events__event_id__get", {
    path: { event_id: id },
  });
  const event = query.data;
  return (
    <>
      <BackButton label="Back to network events" back={back} />
      {query.isPending || query.isFetching ? (
        <Loading text="Loading the original normalized event…" />
      ) : query.isError ? (
        <ErrorPanel error={query.error} retry={() => void query.refetch()} />
      ) : (
        event && (
          <>
            <PageHeading
              eyebrow="Analyst metadata access"
              title="Normalized network event"
              actions={
                <RefreshButton
                  busy={query.isFetching}
                  refresh={() => void query.refetch()}
                />
              }
            >
              Original network facts and historical attribution. No packet
              payload or device-internal telemetry.
            </PageHeading>
            <InvestigationCaveat />
            <section className="panel" aria-labelledby="event-time-title">
              <h2 id="event-time-title">Source and receive clocks</h2>
              <Facts
                values={[
                  [
                    "Source observed time",
                    <Time key="source-time" value={event.observed_at} />,
                  ],
                  [
                    "Server receive time",
                    <Time key="receive-time" value={event.received_at} />,
                  ],
                  [
                    "Historical snapshot time",
                    <Time key="snapshot-time" value={event.snapshot_at} />,
                  ],
                  [
                    "Time quality",
                    event.time_quality === "normal"
                      ? "Normal"
                      : "Clock skew suspected",
                  ],
                  [
                    "Source provenance",
                    event.source_type + " · " + event.fixture_id,
                  ],
                  ["Clock basis", event.clock_basis],
                ]}
              />
            </section>
            <div className="detail-grid">
              <section className="panel" aria-labelledby="event-facts-title">
                <h2 id="event-facts-title">Recorded network metadata</h2>
                <Facts
                  values={[
                    [
                      "Origin endpoint",
                      endpoint(event.origin_ip, event.origin_port),
                    ],
                    [
                      "Responder endpoint",
                      endpoint(event.responder_ip, event.responder_port),
                    ],
                    ["Transport", event.transport],
                    ["Recorded IP protocol", event.ip_proto],
                    ["Connection state", event.connection_state],
                    [
                      "Application service",
                      "Not observed under the current metadata profile",
                    ],
                    ["Duration in milliseconds", event.duration_ms],
                    ["Origin bytes", event.origin_bytes],
                    ["Response bytes", event.response_bytes],
                    ["Origin packets", event.origin_packets],
                    ["Response packets", event.response_packets],
                    ["Origin IP bytes", event.origin_ip_bytes],
                    ["Response IP bytes", event.response_ip_bytes],
                    ["Missed bytes", event.missed_bytes],
                    ["Recorded Zeek history flags", event.history],
                    ["Local origin (reported)", flag(event.local_orig)],
                    ["Local responder (reported)", flag(event.local_resp)],
                  ]}
                />
                <p className="small">
                  Counters and decimal duration retain their exact stored
                  values. Missing fields are not fabricated as zero.
                </p>
              </section>
              <section className="panel" aria-labelledby="event-identity-title">
                <h2 id="event-identity-title">
                  Original identity and policy context
                </h2>
                <Facts
                  values={[
                    ["Identity status", event.identity_status],
                    ["Identity method", event.identity_method],
                    ["Identity confidence", event.identity_confidence],
                    [
                      "Attributed device reference",
                      <Reference key="device" value={event.device_id} />,
                    ],
                    ["Policy context", event.baseline_reason],
                    [
                      "Mapping reference",
                      <Reference key="mapping" value={event.mapping_id} />,
                    ],
                    [
                      "Mapping revision",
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
                      "Baseline revision",
                      <Reference
                        key="baseline-revision"
                        value={event.baseline_revision_id}
                      />,
                    ],
                  ]}
                />
                {event.identity_status !== "resolved" && (
                  <p className="form-notice">
                    Identity was not resolved for this event. Do not infer a
                    device from its address alone.
                  </p>
                )}
                <h3>Original bounded identity candidates</h3>
                <p>
                  {event.candidates_truncated ? "At least " : ""}
                  {event.candidate_count_lower_bound} candidates
                  {event.candidates_truncated
                    ? "; the stored candidate list is truncated."
                    : "."}
                </p>
                <ul className="candidate-references">
                  {event.candidates.map((candidate) => (
                    <li key={candidate.mapping_revision_id}>
                      <Facts
                        values={[
                          [
                            "Candidate device",
                            <Reference
                              key="device"
                              value={candidate.device_id}
                            />,
                          ],
                          [
                            "Candidate mapping",
                            <Reference
                              key="mapping"
                              value={candidate.mapping_id}
                            />,
                          ],
                          [
                            "Candidate mapping revision",
                            <Reference
                              key="revision"
                              value={candidate.mapping_revision_id}
                            />,
                          ],
                        ]}
                      />
                    </li>
                  ))}
                </ul>
              </section>
            </div>
            {event.observed_names.length > 0 && (
              <section className="panel" aria-labelledby="event-names-title">
                <h2 id="event-names-title">Observed synthetic DNS names</h2>
                <p className="small">
                  Names this client resolved to the responder within five
                  minutes before the connection. This is correlation context
                  from synthetic metadata, not a claim about any process or
                  intent.
                </p>
                <ul className="policy-list">
                  {event.observed_names.map((name) => (
                    <li key={name.observation_id}>
                      <bdi className="endpoint">{name.query}</bdi>{" "}
                      <span>{name.qtype}</span>{" "}
                      <Time value={name.observed_at} />
                    </li>
                  ))}
                </ul>
              </section>
            )}
            <section className="panel" aria-labelledby="event-refs-title">
              <h2 id="event-refs-title">Original source references</h2>
              <Facts
                values={[
                  [
                    "Event reference",
                    <Reference key="event" value={event.id} />,
                  ],
                  [
                    "Sensor reference",
                    <Reference key="sensor" value={event.sensor_id} />,
                  ],
                  [
                    "Capture segment reference",
                    <Reference
                      key="segment"
                      value={event.capture_segment_id}
                    />,
                  ],
                  [
                    "Source session reference",
                    <Reference key="source" value={event.source_session_id} />,
                  ],
                  ["Original source event reference", event.source_event_id],
                  ["Stable record key", event.stable_record_key],
                  [
                    "Event fingerprint",
                    <Reference
                      key="fingerprint"
                      value={event.event_fingerprint}
                    />,
                  ],
                  ["Schema version", event.schema_version],
                  ["Fingerprint version", event.fingerprint_version],
                ]}
              />
            </section>
          </>
        )
      )}
    </>
  );
}

type EventsProps = { initialEvent?: string; initialFilters?: EventFilters };

export function Events(props: EventsProps) {
  const { state } = useSession();
  return state.user?.role === "admin" || state.user?.role === "analyst" ? (
    <AuthorizedEvents key={JSON.stringify(props)} {...props} />
  ) : (
    <section className="panel">
      <h1>Network event access</h1>
      <p>
        Full normalized metadata requires analyst or administrator access.
        Approved investigative summaries remain available in Alerts and
        Incidents.
      </p>
    </section>
  );
}

function AuthorizedEvents({ initialEvent, initialFilters }: EventsProps) {
  const pages = usePages();
  const [selected, setSelected] = useState(initialEvent);
  const [filters, setFilters] = useState<EventFilters>(initialFilters ?? {});
  const [filterForm, setFilterForm] = useState(0);
  const query = useResource(
    "events_api_v1_events_get",
    { query: { ...filters, limit: 20, after: pages.after } },
    !selected,
  );
  function apply(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    const next: EventFilters = {};
    for (const name of ["origin_port", "responder_port"] as const) {
      const input = event.currentTarget.elements.namedItem(name);
      if (!(input instanceof HTMLInputElement)) return;
      input.setCustomValidity("");
      const value = input.value;
      if (value && (!/^[0-9]{1,5}$/.test(value) || Number(value) > 65535)) {
        input.setCustomValidity("Use a decimal port from 0 to 65535.");
        input.reportValidity();
        return;
      }
      if (value) next[name] = Number(value);
    }
    for (const [name] of references) {
      const value = String(data.get(name) ?? "").trim();
      if (value) next[name] = value;
    }
    for (const name of [
      "origin_ip",
      "responder_ip",
      "observed_from",
      "observed_until",
    ] as const) {
      const value = String(data.get(name) ?? "").trim();
      if (value) next[name] = value;
    }
    const transport = String(data.get("transport") ?? "");
    const identity = String(data.get("identity_status") ?? "");
    const time = String(data.get("time_quality") ?? "");
    if (transport) next.transport = transport as EventFilters["transport"];
    if (identity)
      next.identity_status = identity as EventFilters["identity_status"];
    if (time) next.time_quality = time as EventFilters["time_quality"];
    pages.reset();
    setFilters(next);
    setFilterForm((value) => value + 1);
  }
  if (selected)
    return (
      <EventRecord
        key={selected}
        id={selected}
        back={() => setSelected(undefined)}
      />
    );
  return (
    <>
      <PageHeading
        eyebrow="Analyst metadata access"
        title="Network events"
        actions={
          <RefreshButton
            busy={query.isFetching}
            refresh={() => void query.refetch()}
          />
        }
      >
        Bounded historical network metadata. Observation and server receive
        times remain separate.
      </PageHeading>
      <InvestigationCaveat />
      {query.data && (
        <StatStrip
          label="Network events on this page at a glance"
          stats={[
            {
              label: "Events loaded",
              value: query.data.items.length,
              note: "this page only",
              hero: true,
            },
            {
              label: "TCP events",
              value: tally(query.data.items, (e) => e.transport === "tcp"),
              note: "this page",
            },
            {
              label: "UDP events",
              value: tally(query.data.items, (e) => e.transport === "udp"),
              note: "this page",
            },
            {
              label: "ICMP or unknown transport",
              value: tally(
                query.data.items,
                (e) => e.transport !== "tcp" && e.transport !== "udp",
              ),
              note: "this page",
            },
          ]}
        />
      )}
      <div className="filter-toolbar">
        <section className="panel" aria-labelledby="event-filter-title">
          <h2 id="event-filter-title">Filter network events</h2>
          <form key={filterForm} onSubmit={apply}>
            <div className="filter-grid">
              <label>
                Transport
                <select name="transport" defaultValue={filters.transport ?? ""}>
                  <option value="">All transports</option>
                  <option value="tcp">TCP</option>
                  <option value="udp">UDP</option>
                  <option value="icmp">ICMP</option>
                  <option value="unknown">Unknown</option>
                </select>
              </label>
              <label>
                Original identity
                <select
                  name="identity_status"
                  defaultValue={filters.identity_status ?? ""}
                >
                  <option value="">All identity states</option>
                  <option value="resolved">Resolved</option>
                  <option value="unknown">Unknown</option>
                  <option value="ambiguous">Ambiguous</option>
                </select>
              </label>
              <label>
                Time quality
                <select
                  name="time_quality"
                  defaultValue={filters.time_quality ?? ""}
                >
                  <option value="">All time qualities</option>
                  <option value="normal">Normal</option>
                  <option value="skew_suspected">Clock skew suspected</option>
                </select>
              </label>
            </div>
            <details open={Boolean(initialFilters)}>
              <summary>Endpoint, original-time and reference filters</summary>
              <div className="filter-grid">
                <label>
                  Origin address
                  <input
                    name="origin_ip"
                    defaultValue={filters.origin_ip ?? ""}
                    maxLength={45}
                    spellCheck={false}
                  />
                </label>
                <label>
                  Responder address
                  <input
                    name="responder_ip"
                    defaultValue={filters.responder_ip ?? ""}
                    maxLength={45}
                    spellCheck={false}
                  />
                </label>
                {(["origin_port", "responder_port"] as const).map((name) => (
                  <label key={name}>
                    {name === "origin_port" ? "Origin port" : "Responder port"}
                    <input
                      name={name}
                      defaultValue={filters[name] ?? ""}
                      inputMode="numeric"
                      pattern="[0-9]{1,5}"
                      maxLength={5}
                      placeholder="0–65535"
                      onInput={(event) =>
                        event.currentTarget.setCustomValidity("")
                      }
                    />
                  </label>
                ))}
                {references.map(([name, label]) => (
                  <label key={name}>
                    {label}
                    <input
                      name={name}
                      defaultValue={filters[name] ?? ""}
                      pattern={uuidPattern}
                      maxLength={36}
                      spellCheck={false}
                    />
                  </label>
                ))}
                <label>
                  Observed from (inclusive)
                  <input
                    name="observed_from"
                    defaultValue={filters.observed_from ?? ""}
                    placeholder="2026-11-06T00:00:00Z"
                    minLength={20}
                    maxLength={32}
                    spellCheck={false}
                  />
                </label>
                <label>
                  Observed until (exclusive)
                  <input
                    name="observed_until"
                    defaultValue={filters.observed_until ?? ""}
                    placeholder="2026-11-07T00:00:00Z"
                    minLength={20}
                    maxLength={32}
                    spellCheck={false}
                  />
                </label>
              </div>
              <p className="small">
                Use ISO timestamps with UTC or an explicit offset. These bounds
                filter original source observation time.
              </p>
            </details>
            <div className="form-actions">
              <button type="submit" className="button">
                Apply event filters
              </button>
              <button
                type="button"
                className="button secondary"
                onClick={() => {
                  pages.reset();
                  setFilters({});
                  setFilterForm((value) => value + 1);
                }}
              >
                Clear event filters
              </button>
            </div>
          </form>
        </section>
        <SavedFilters
          resource="events"
          filters={filters}
          apply={(selection) => {
            if (selection.resource !== "events") return;
            pages.reset();
            setFilters({ ...selection.filters });
            setFilterForm((value) => value + 1);
          }}
        />
      </div>
      <section className="panel" aria-labelledby="events-title">
        <h2 id="events-title">Original normalized records</h2>
        {query.isPending || query.isFetching ? (
          <Loading text="Loading the authorized metadata page…" />
        ) : query.isError ? (
          <ErrorPanel error={query.error} retry={() => void query.refetch()} />
        ) : (
          <>
            <p>
              {query.data.items.length}
              {query.data.items.length === 1 ? " record" : " records"} on this
              page
              {query.data.next_cursor ? "; more pages available" : ""}. These
              are live pages; refresh from the first page for newly arrived
              records.
            </p>
            {query.data.items.length ? (
              <CsvSelection
                key={query.dataUpdatedAt}
                resource="events"
                records={query.data.items.map((event) => ({
                  kind: "event",
                  id: event.id,
                }))}
              >
                {(csv) => (
                  <div
                    className="table-scroll"
                    role="region"
                    aria-label="Normalized network events"
                    tabIndex={0}
                  >
                    <table>
                      <thead>
                        <tr>
                          {csv && <th scope="col">Select</th>}
                          <th scope="col">Source / receive time</th>
                          <th scope="col">Origin</th>
                          <th scope="col">Responder</th>
                          <th scope="col">Identity</th>
                          <th scope="col">Action</th>
                        </tr>
                      </thead>
                      <tbody>
                        {query.data.items.map((event) => (
                          <tr key={event.id}>
                            {csv && (
                              <td>
                                <label className="checkbox-label csv-row-choice">
                                  <input
                                    type="checkbox"
                                    aria-label={"Select event " + event.id}
                                    checked={csv.checked({
                                      kind: "event",
                                      id: event.id,
                                    })}
                                    disabled={csv.busy}
                                    onChange={() =>
                                      csv.toggle({
                                        kind: "event",
                                        id: event.id,
                                      })
                                    }
                                  />
                                </label>
                              </td>
                            )}
                            <td>
                              <Time value={event.observed_at} />
                              <span className="cell-subtitle">
                                Received <Time value={event.received_at} />
                              </span>
                            </td>
                            <td className="endpoint">
                              {endpoint(event.origin_ip, event.origin_port)}
                            </td>
                            <td className="endpoint">
                              {endpoint(
                                event.responder_ip,
                                event.responder_port,
                              )}
                              <span className="cell-subtitle">
                                {event.transport} ·{" "}
                                {event.connection_state ?? "State not recorded"}
                              </span>
                            </td>
                            <td>
                              {event.identity_status}
                              <span className="cell-subtitle">
                                Identity confidence: {event.identity_confidence}
                              </span>
                            </td>
                            <td>
                              <button
                                type="button"
                                className="button secondary"
                                onClick={() => setSelected(event.id)}
                                aria-label={"Review event " + event.id}
                              >
                                Review event
                              </button>
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </CsvSelection>
            ) : (
              <EmptyState
                icon={Activity01Icon}
                title="No network events retained in this view."
                action={{
                  label: "Clear event filters",
                  run: () => {
                    pages.reset();
                    setFilters({});
                    setFilterForm((value) => value + 1);
                  },
                }}
              >
                No network events match this view. Silence is a telemetry
                question: it does not establish absence of traffic or complete
                capture coverage.
              </EmptyState>
            )}
            <RecordPager
              label="Network events"
              pages={pages}
              next={query.data.next_cursor}
            />
          </>
        )}
      </section>
    </>
  );
}
