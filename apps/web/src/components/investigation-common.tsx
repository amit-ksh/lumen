"use client";

import { useState, type ReactNode } from "react";
import {
  ArrowLeft01Icon,
  RefreshIcon,
  InformationCircleIcon,
} from "@hugeicons/core-free-icons";
import type { Outputs } from "../lib/api/client.ts";
import { Icon, Time } from "./ui";

export type Incident =
  Outputs["incident_detail_api_v1_incidents__incident_id__get"];
export type Alert = Outputs["alert_detail_api_v1_alerts__alert_id__get"];
export type IncidentRef = { kind: Incident["kind"]; id: string };
export type AlertRef = { kind: Alert["kind"]; id: string };
export type Receipt = Outputs["create_incident_api_v1_incidents_post"];

export const kindLabels = {
  network: "Network",
  sensor: "Sensor visibility",
  manual: "Manual",
  signal: "Signal",
};
export const statusLabels = {
  open: "Open",
  under_review: "Under review",
  resolved: "Resolved",
};
export function usePages() {
  const [positions, setPositions] = useState<(string | undefined)[]>([
    undefined,
  ]);
  return {
    after: positions.at(-1),
    hasPrevious: positions.length > 1,
    next: (cursor: string) => setPositions((current) => [...current, cursor]),
    previous: () => setPositions((current) => current.slice(0, -1)),
    reset: () => setPositions([undefined]),
  };
}
export function RecordPager({
  label,
  pages,
  next,
  busy = false,
}: {
  label: string;
  pages: ReturnType<typeof usePages>;
  next: string | null;
  busy?: boolean;
}) {
  return (
    <nav className="pagination" aria-label={label + " pages"}>
      <button
        type="button"
        className="button secondary"
        disabled={busy || !pages.hasPrevious}
        onClick={pages.previous}
        aria-label={"Previous page of " + label.toLowerCase()}
      >
        Previous page
      </button>
      <button
        type="button"
        className="button secondary"
        disabled={busy || !next}
        onClick={() => {
          if (next) pages.next(next);
        }}
        aria-label={"Next page of " + label.toLowerCase()}
      >
        Next page
      </button>
    </nav>
  );
}
export function BackButton({
  label,
  back,
}: {
  label: string;
  back: () => void;
}) {
  return (
    <button type="button" className="button secondary" onClick={back}>
      <Icon icon={ArrowLeft01Icon} size={19} />
      {label}
    </button>
  );
}
export function RefreshButton({
  busy,
  refresh,
}: {
  busy: boolean;
  refresh: () => void;
}) {
  return (
    <button
      type="button"
      className="button secondary"
      onClick={refresh}
      disabled={busy}
    >
      <Icon icon={RefreshIcon} size={19} />
      Refresh
    </button>
  );
}
export function InvestigationCaveat() {
  return (
    <div className="visibility-note">
      <Icon icon={InformationCircleIcon} size={36} />
      <div>
        <strong>Investigative signals · Synthetic lab</strong>
        <p>
          Alerts support human review. Sensor contact, capture visibility and
          device identity are separate; these records do not establish clinical
          condition.
        </p>
      </div>
    </div>
  );
}
export function Status({ value }: { value: Incident["status"] }) {
  return (
    <span className={"pill human-status status-" + value}>
      {statusLabels[value]}
    </span>
  );
}
export function Severity({ value }: { value: Alert["severity"] | null }) {
  return (
    <span className={"pill severity severity-" + (value ?? "unknown")}>
      {value === null
        ? "Severity unknown"
        : value === "medium"
          ? "Medium severity"
          : "Low severity"}
    </span>
  );
}
export function Facts({
  values,
}: {
  values: readonly (readonly [string, ReactNode])[];
}) {
  return (
    <dl className="record-facts">
      {values.map(([label, value]) => (
        <div key={label}>
          <dt>{label}</dt>
          <dd>{value ?? <span className="muted">Not recorded</span>}</dd>
        </div>
      ))}
    </dl>
  );
}
export function Reference({ value }: { value: string | null }) {
  return value ? (
    <span className="reference-value">{value}</span>
  ) : (
    <span className="muted">Not recorded</span>
  );
}
export function endpoint(address: string, port: number) {
  return (address.includes(":") ? "[" + address + "]" : address) + ":" + port;
}
export function SourcePeriod({ record }: { record: Incident | Alert }) {
  if (record.kind === "manual")
    return (
      <>
        <span className="muted">Human record time</span>
        <Time value={record.created_at} />
      </>
    );
  if (record.kind === "sensor")
    return (
      <>
        <span className="muted">Server receipt basis</span>
        <Time value={record.episode.basis_at} />
      </>
    );
  return (
    <>
      <span className="muted">Source event time</span>
      <Time value={record.first_seen_at} />
    </>
  );
}
export function AlertTable({
  items,
  choose,
  actionLabel = "Review alert",
}: {
  items: readonly Alert[];
  choose: (ref: AlertRef) => void;
  actionLabel?: string;
}) {
  return (
    <div
      className="table-scroll"
      role="region"
      aria-label="Alert records"
      tabIndex={0}
    >
      <table>
        <thead>
          <tr>
            <th scope="col">Investigative signal</th>
            <th scope="col">Severity</th>
            <th scope="col">Rule / evidence</th>
            <th scope="col">Original time basis</th>
            <th scope="col">Action</th>
          </tr>
        </thead>
        <tbody>
          {items.map((item) => (
            <tr key={item.kind + ":" + item.id}>
              <td>
                <strong>{item.title}</strong>
                <span className="cell-subtitle">{kindLabels[item.kind]}</span>
              </td>
              <td>
                <Severity value={item.severity} />
              </td>
              <td>
                {item.rule_id} · v{item.rule_version}
                <span className="cell-subtitle">
                  Evidence: {item.evidence_confidence}
                </span>
              </td>
              <td>
                <SourcePeriod record={item} />
              </td>
              <td>
                <button
                  type="button"
                  className="button secondary"
                  onClick={() => choose({ kind: item.kind, id: item.id })}
                  aria-label={actionLabel + ": " + item.title}
                >
                  {actionLabel}
                </button>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
export function SensorEpisodeFacts({
  episode,
}: {
  episode: Extract<Alert, { kind: "sensor" }>["episode"];
}) {
  return (
    <Facts
      values={[
        [
          "Sensor reference",
          <Reference key="sensor" value={episode.sensor_id} />,
        ],
        [
          "Capture segment reference",
          <Reference key="segment" value={episode.capture_segment_id} />,
        ],
        ["Declared capture mode", episode.capture_mode],
        [
          "Gap basis",
          episode.reason === "never_seen_overdue"
            ? "Enrollment without recorded contact"
            : "Recorded heartbeat overdue",
        ],
        ["Server basis time", <Time key="basis" value={episode.basis_at} />],
        ["Basis receipt sequence", episode.basis_sequence],
        ["Gap started", <Time key="start" value={episode.started_at} />],
        ["Gap detected", <Time key="detect" value={episode.detected_at} />],
        [
          "Gap threshold",
          "Strictly more than " + episode.threshold_seconds + " seconds",
        ],
        [
          "Recorded recovery",
          episode.recovery_at ? (
            <Time key="recovery" value={episode.recovery_at} />
          ) : (
            "Recovery not recorded"
          ),
        ],
        ["Recovery receipt sequence", episode.recovery_sequence],
      ]}
    />
  );
}
