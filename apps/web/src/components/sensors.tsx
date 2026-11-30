"use client";

import { useEffect, useRef, useState } from "react";
import { EmptyState } from "./ui";
import { Radar01Icon, RefreshIcon } from "@hugeicons/core-free-icons";
import { useSession } from "./session-provider";
import {
  ErrorPanel,
  Icon,
  Loading,
  PageHeading,
  Pagination,
  Time,
  useResource,
} from "./ui";
import { SensorEditor } from "./sensor-editor";
import { SensorCertificates } from "./sensor-certificates";
import { StatStrip, tally } from "./stat-strip";
import type { Sensor, SensorAction } from "./sensor-intent.ts";

function ProvenanceBadge({ value }: { value: Sensor["source_provenance"] }) {
  if (!value) return <span className="pill neutral">No source registered</span>;
  return (
    <span className="pill soft" data-testid="source-provenance">
      {value === "reviewed_synthetic_pcap"
        ? "Reviewed synthetic PCAP (header-only Zeek)"
        : "Hand-authored synthetic fixture"}
    </span>
  );
}

function Contact({ sensor }: { sensor: Sensor }) {
  return (
    <span
      className={`pill ${sensor.health.state === "recent" ? "soft" : "warning"}`}
    >
      {sensor.health.state === "recent"
        ? "Recent contact"
        : sensor.health.state === "stale"
          ? "Stale contact"
          : "Contact unknown"}
    </span>
  );
}
export function Sensors({ initialId }: { initialId?: string } = {}) {
  const { state, session } = useSession();
  const [cursors, setCursors] = useState<(string | undefined)[]>([undefined]);
  const [selected, setSelected] = useState<string | undefined>(initialId);
  const [registering, setRegistering] = useState(false);
  const query = useResource(
    "sensors_api_v1_sensors_get",
    { query: { limit: 20, after: cursors.at(-1) } },
    !selected,
  );
  function refresh() {
    setRegistering(false);
    void session.queries.invalidateQueries({ refetchType: "none" });
    if (cursors.length === 1) void query.refetch();
    setCursors([undefined]);
  }
  function saved(sensor: Sensor) {
    setRegistering(false);
    setSelected(sensor.id);
    void session.queries.invalidateQueries({ refetchType: "none" });
  }
  if (selected)
    return <SensorDetail id={selected} back={() => setSelected(undefined)} />;
  return (
    <>
      <PageHeading
        eyebrow="Observation visibility"
        title="Sensors"
        actions={
          <div className="heading-actions">
            <button
              className="button secondary"
              onClick={refresh}
              disabled={query.isFetching}
            >
              <Icon icon={RefreshIcon} size={18} />
              Refresh
            </button>
            {state.user?.role === "admin" && (
              <button className="button" onClick={() => setRegistering(true)}>
                Register sensor
              </button>
            )}
          </div>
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
      {query.data && (
        <StatStrip
          label="Sensors on this page at a glance"
          stats={[
            {
              label: "Sensors loaded",
              value: query.data.items.length,
              note: "this page only",
              hero: true,
            },
            {
              label: "Sensors with recent contact",
              value: tally(
                query.data.items,
                (s) => s.health.state === "recent",
              ),
              note: "contact only",
            },
            {
              label: "Sensors with stale contact",
              value: tally(query.data.items, (s) => s.health.state === "stale"),
              note: "contact only",
            },
            {
              label: "Sensors with unknown contact",
              value: tally(
                query.data.items,
                (s) =>
                  s.health.state !== "recent" && s.health.state !== "stale",
              ),
              note: "contact only",
            },
          ]}
        />
      )}
      <section className="panel">
        <h2>Registered sensors</h2>
        {query.isPending || query.isFetching ? (
          <Loading />
        ) : query.isError ? (
          <ErrorPanel error={query.error} retry={refresh} />
        ) : (
          <>
            {!query.data.items.length && (
              <EmptyState
                icon={Radar01Icon}
                title="No sensors have been registered in this workspace."
                action={
                  state.user?.role === "admin"
                    ? {
                        label: "Register sensor",
                        run: () => setRegistering(true),
                      }
                    : { label: "Refresh", run: refresh }
                }
              >
                Until a sensor reports, nothing here is observed. That is a
                telemetry gap, not a clean bill of health.
              </EmptyState>
            )}
            <div className="sensor-grid">
              {query.data.items.map((sensor) => (
                <article className="sensor-card" key={sensor.id}>
                  <div className="panel-heading">
                    <div>
                      <h3>{sensor.name}</h3>
                      <p>{sensor.slug}</p>
                    </div>
                    <Contact sensor={sensor} />
                  </div>
                  <dl>
                    <dt>Last contact</dt>
                    <dd>
                      <Time value={sensor.last_seen_at} />
                    </dd>
                    <dt>Declared capture mode</dt>
                    <dd>{sensor.capture_mode}</dd>
                    <dt>Source provenance</dt>
                    <dd>
                      <ProvenanceBadge value={sensor.source_provenance} />
                    </dd>
                    <dt>Capture scope</dt>
                    <dd>{sensor.capture_scope}</dd>
                    <dt>Credential status</dt>
                    <dd>{sensor.credential_status.replaceAll("_", " ")}</dd>
                  </dl>
                  <p className="small">{sensor.coverage_note}</p>
                  <button
                    className="button secondary"
                    aria-label={"Review sensor " + sensor.slug}
                    onClick={() => setSelected(sensor.id)}
                  >
                    Review sensor
                  </button>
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
      {registering && (
        <SensorEditor
          close={() => setRegistering(false)}
          reconcile={refresh}
          saved={saved}
        />
      )}
    </>
  );
}

function SensorDetail({ id, back }: { id: string; back: () => void }) {
  const { session, state } = useSession();
  const query = useResource("sensor_detail_api_v1_sensors__sensor_id__get", {
    path: { sensor_id: id },
  });
  const [editing, setEditing] = useState<SensorAction>();
  const [ack, setAck] = useState<Sensor>();
  const panel = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!query.isFetching)
      panel.current?.querySelector<HTMLHeadingElement>("h1")?.focus();
  }, [query.isFetching]);
  function refresh() {
    setEditing(undefined);
    void session.queries.invalidateQueries({ refetchType: "none" });
    void query.refetch();
  }
  function saved(sensor: Sensor) {
    setAck(sensor);
    refresh();
  }
  const sensor = query.data;
  return (
    <div ref={panel}>
      <button className="text-button back-link" onClick={back}>
        ← Back to sensors
      </button>
      <PageHeading
        eyebrow="Sensor registry record"
        title={sensor?.name ?? "Sensor review"}
        actions={
          <button
            className="button secondary"
            disabled={query.isFetching}
            onClick={refresh}
          >
            Refresh sensor record
          </button>
        }
      >
        {sensor?.slug ?? "Declared scope and contact metadata"}
      </PageHeading>
      {ack && (
        <p className="form-notice" role="status">
          Sensor administration record confirmed at version {ack.version}.
          Current registry metadata is read below; no credential is retained
          here.
        </p>
      )}
      {query.isPending || query.isFetching ? (
        <Loading />
      ) : query.isError || !sensor ? (
        <ErrorPanel error={query.error} retry={refresh} />
      ) : (
        <>
          <section className="panel" aria-label="Sensor registration details">
            <div className="panel-heading">
              <h2>Declared registration and contact</h2>
              <Contact sensor={sensor} />
            </div>
            <dl className="record-facts">
              <div>
                <dt>Sensor reference</dt>
                <dd className="break-id">{sensor.id}</dd>
              </div>
              <div>
                <dt>Registry version</dt>
                <dd>{sensor.version}</dd>
              </div>
              <div>
                <dt>Registered at</dt>
                <dd>
                  <Time value={sensor.created_at} />
                </dd>
              </div>
              <div>
                <dt>Last contact</dt>
                <dd>
                  <Time value={sensor.last_seen_at} />
                </dd>
              </div>
              <div>
                <dt>Contact interpretation</dt>
                <dd>{sensor.health.reason.replaceAll("_", " ")}</dd>
              </div>
              <div>
                <dt>Server-reported contact age</dt>
                <dd>
                  {sensor.health.heartbeat_age_seconds === null
                    ? "Unknown"
                    : sensor.health.heartbeat_age_seconds + " seconds"}
                </dd>
              </div>
              <div>
                <dt>Heartbeat receipt sequence</dt>
                <dd>{sensor.heartbeat_sequence}</dd>
              </div>
              <div>
                <dt>Lumen credential status</dt>
                <dd>{sensor.credential_status.replaceAll("_", " ")}</dd>
              </div>
              <div>
                <dt>Declared capture mode</dt>
                <dd>{sensor.capture_mode}</dd>
              </div>
              <div>
                <dt>Source provenance</dt>
                <dd>
                  <ProvenanceBadge value={sensor.source_provenance} />
                </dd>
              </div>
              <div>
                <dt>Declared sensor interface</dt>
                <dd>{sensor.sensor_interface ?? "Not declared"}</dd>
              </div>
              <div>
                <dt>Capture segment reference</dt>
                <dd className="break-id">{sensor.capture_segment_id}</dd>
              </div>
              <div>
                <dt>Declared capture scope</dt>
                <dd>{sensor.capture_scope}</dd>
              </div>
            </dl>
            <p>
              {sensor.coverage_note} Registration and credential changes do not
              start capture or establish medical-device availability.
            </p>
            {state.user?.role === "admin" && sensor.version < 2 ** 31 - 1 && (
              <div className="case-actions">
                <button
                  className="button secondary"
                  onClick={() => setEditing("rename")}
                >
                  Rename sensor
                </button>
                <button
                  className="button secondary"
                  onClick={() => setEditing("rotate")}
                >
                  Rotate sensor credential
                </button>
                <button
                  className="button quiet"
                  onClick={() => setEditing("revoke")}
                >
                  Revoke sensor credential
                </button>
              </div>
            )}
          </section>
          {state.user?.role === "admin" && (
            <SensorCertificates sensorId={sensor.id} />
          )}
          <section className="panel" aria-label="Reported sensor diagnostics">
            <h2>Reported diagnostics</h2>
            <p>
              Values were reported by the sensor. They do not independently
              verify capture coverage, analyzer support or device health.
            </p>
            <dl className="record-facts">
              <div>
                <dt>Reported forwarder version</dt>
                <dd>
                  {sensor.reported_diagnostics?.forwarder_version ??
                    "Not reported"}
                </dd>
              </div>
              <div>
                <dt>Reported Zeek version</dt>
                <dd>
                  {sensor.reported_diagnostics?.zeek_version ?? "Not reported"}
                </dd>
              </div>
              <div>
                <dt>Reported capture state</dt>
                <dd>
                  {sensor.reported_diagnostics?.reported_capture_state ??
                    "Not reported"}
                </dd>
              </div>
              <div>
                <dt>Reported capture drops</dt>
                <dd>
                  {sensor.reported_diagnostics?.capture_drops ?? "Not reported"}
                </dd>
              </div>
              <div>
                <dt>Reported pending records</dt>
                <dd>
                  {sensor.reported_diagnostics?.pending_records ??
                    "Not reported"}
                </dd>
              </div>
            </dl>
          </section>
          {editing && (
            <SensorEditor
              sensor={sensor}
              action={editing}
              close={() => setEditing(undefined)}
              reconcile={refresh}
              saved={saved}
            />
          )}
        </>
      )}
    </div>
  );
}
