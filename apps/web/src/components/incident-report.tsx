"use client";

import "../app/report.css";
import { useEffect, useRef, useState } from "react";
import { PrinterIcon } from "@hugeicons/core-free-icons";
import type { Outputs } from "../lib/api/client.ts";
import { useSession } from "./session-provider";
import { ErrorPanel, Icon, Loading, Time, useResource } from "./ui";
import {
  BackButton,
  Reference,
  Status,
  kindLabels,
  type Incident,
  type IncidentRef,
} from "./investigation-common";
import { TimelineList, useTimelineData } from "./incident-timeline";
import type { LinkedAlert } from "./incident-timeline-model";

type Evidence =
  Outputs["alert_evidence_api_v1_alerts__alert_id__evidence_get"]["items"][number];
const MAX_EVIDENCE_ALERTS = 8;

/** Source time next to receive time for the identity and DNS signal families. */
function SignalEvidence({ alert }: { alert: LinkedAlert }) {
  const query = useResource(
    "alert_evidence_api_v1_alerts__alert_id__evidence_get",
    {
      path: { alert_id: alert.id },
      query: { kind: "signal", limit: 5 },
    },
  );
  if (query.isPending) return <p className="small">Reading evidence…</p>;
  if (query.isError)
    return <p className="small">Evidence metadata: not reported.</p>;
  const rows = query.data.items.filter(
    (entry): entry is Extract<Evidence, { observed_at: string }> =>
      "observed_at" in entry,
  );
  if (!rows.length)
    return <p className="small">No evidence records are retained.</p>;
  return (
    <ul className="report-evidence">
      {rows.map((entry, index) => (
        <li key={index}>
          <span>
            Source observed <Time value={entry.observed_at} />
          </span>
          <span>
            Server received <Time value={entry.received_at} />
          </span>
          {entry.kind === "identity_evaluation" &&
            (entry.macs_withheld ? (
              <span>Hardware addresses are withheld for your role.</span>
            ) : (
              <span>
                Hardware address <bdi className="mono">{entry.mac}</bdi>
              </span>
            ))}
          {entry.kind === "dns_observation" &&
            (entry.names_withheld ? (
              <span>Observed names are withheld for your role.</span>
            ) : (
              <span>
                Query name <bdi className="mono">{entry.query}</bdi>
              </span>
            ))}
        </li>
      ))}
    </ul>
  );
}

function sourceWindow(alert: LinkedAlert) {
  if (alert.kind === "sensor")
    return {
      basis: "Server detection time",
      from: alert.episode.detected_at,
      to: null as string | null,
    };
  return {
    basis: "Source event time",
    from: alert.first_seen_at,
    to: alert.last_seen_at,
  };
}

function AlertRows({ alerts }: { alerts: LinkedAlert[] }) {
  let evidenceShown = 0;
  return (
    <ol className="report-alerts">
      {alerts.map((alert) => {
        const window = sourceWindow(alert);
        const withEvidence =
          alert.kind === "signal" && evidenceShown++ < MAX_EVIDENCE_ALERTS;
        return (
          <li key={alert.id}>
            <h3>
              {alert.rule_id} · version {alert.rule_version}
              <span className="small"> {kindLabels[alert.kind]} alert</span>
            </h3>
            <dl className="report-facts">
              <div>
                <dt>Severity</dt>
                <dd>{alert.severity}</dd>
              </div>
              <div>
                <dt>Evidence confidence</dt>
                <dd>{alert.evidence_confidence}</dd>
              </div>
              <div>
                <dt>Identity confidence</dt>
                <dd>{alert.identity_confidence}</dd>
              </div>
              <div>
                <dt>{window.basis}</dt>
                <dd>
                  <Time value={window.from} />
                  {window.to && window.to !== window.from && (
                    <>
                      {" to "}
                      <Time value={window.to} />
                    </>
                  )}
                </dd>
              </div>
              <div>
                <dt>Server record time</dt>
                <dd>
                  <Time value={alert.created_at} />
                </dd>
              </div>
              <div>
                <dt>Specification digest</dt>
                <dd className="mono">{alert.spec_sha256}</dd>
              </div>
              <div>
                <dt>Alert reference</dt>
                <dd>
                  <Reference value={alert.id} />
                </dd>
              </div>
            </dl>
            <p>{alert.kind === "sensor" ? alert.title : alert.description}</p>
            {withEvidence && <SignalEvidence alert={alert} />}
          </li>
        );
      })}
    </ol>
  );
}

function AuditReferences({ incident }: { incident: Incident }) {
  const { state } = useSession();
  const admin = state.user?.role === "admin";
  const query = useResource(
    "audit_events_api_v1_audit_events_get",
    { query: { resource_id: incident.id, limit: 50 } },
    admin,
  );
  if (!admin)
    return (
      <p>
        Audit references are available to administrators only. Not shown for
        your role.
      </p>
    );
  if (query.isPending) return <p>Reading audit references…</p>;
  if (query.isError) return <p>Audit references: not reported.</p>;
  if (!query.data.items.length)
    return <p>No audit entries reference this investigation.</p>;
  return (
    <div
      className="report-scroll"
      tabIndex={0}
      role="region"
      aria-label="Audit references table"
    >
      <table className="report-table">
        <thead>
          <tr>
            <th scope="col">Sequence</th>
            <th scope="col">Action</th>
            <th scope="col">Recorded</th>
            <th scope="col">Request</th>
            <th scope="col">Entry digest</th>
          </tr>
        </thead>
        <tbody>
          {query.data.items.map((entry) => (
            <tr key={entry.id}>
              <td>{entry.sequence}</td>
              <td>{entry.action}</td>
              <td>
                <Time value={entry.occurred_at} />
              </td>
              <td className="mono">{entry.request_id}</td>
              <td className="mono">{entry.entry_hash.slice(0, 16)}…</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function IncidentReport({
  target,
  incident,
  back,
}: {
  target: IncidentRef;
  incident: Incident;
  back: () => void;
}) {
  const { state } = useSession();
  const heading = useRef<HTMLHeadingElement>(null);
  const [generatedAt] = useState(() => new Date().toISOString());
  const data = useTimelineData(target);
  const alerts = useResource(
    "incident_alerts_api_v1_incidents__incident_id__alerts_get",
    {
      path: { incident_id: target.id },
      query: { kind: target.kind, limit: 50 },
    },
  );
  useEffect(() => heading.current?.focus({ preventScroll: true }), []);
  return (
    <div className="report-page">
      <div className="report-toolbar">
        <BackButton label="Back to investigation" back={back} />
        <button type="button" className="button" onClick={() => window.print()}>
          <Icon icon={PrinterIcon} size={19} />
          Download / Print
        </button>
        <p className="small">
          Opens your browser print dialog. Choose &quot;Save as PDF&quot; to
          download.
        </p>
      </div>
      <article className="report" aria-labelledby="report-title">
        <p className="report-banner" role="note">
          Synthetic lab data · investigative signals, not confirmed compromise
        </p>
        <header className="report-header">
          <p className="eyebrow">
            {kindLabels[incident.kind]} investigation report
          </p>
          <h1 id="report-title" ref={heading} tabIndex={-1}>
            {incident.title}
          </h1>
          <p>{incident.summary}</p>
          <dl className="report-facts">
            <div>
              <dt>Generated at</dt>
              <dd>
                <Time value={generatedAt} />
              </dd>
            </div>
            <div>
              <dt>Generated by</dt>
              <dd>
                {state.user?.display_name} ({state.user?.role})
              </dd>
            </div>
            <div>
              <dt>Investigation reference</dt>
              <dd>
                <Reference value={incident.id} />
              </dd>
            </div>
          </dl>
        </header>

        <section aria-labelledby="report-summary">
          <h2 id="report-summary">Summary</h2>
          <dl className="report-facts">
            <div>
              <dt>Human status</dt>
              <dd>
                <Status value={incident.status} />
              </dd>
            </div>
            <div>
              <dt>Human version</dt>
              <dd>{incident.version}</dd>
            </div>
            <div>
              <dt>Highest linked severity</dt>
              <dd>{incident.severity_max ?? "none recorded"}</dd>
            </div>
            <div>
              <dt>Registered</dt>
              <dd>
                <Time value={incident.created_at} />
              </dd>
            </div>
            <div>
              <dt>Last record update</dt>
              <dd>
                <Time value={incident.updated_at} />
              </dd>
            </div>
            <div>
              <dt>Resolution</dt>
              <dd>
                {incident.resolved_at ? (
                  <>
                    <Time value={incident.resolved_at} />.{" "}
                    {incident.resolution_reason}
                  </>
                ) : (
                  "Not resolved"
                )}
              </dd>
            </div>
            <div>
              <dt>Recorded linked alerts</dt>
              <dd>{incident.alert_count}</dd>
            </div>
          </dl>
        </section>

        <section aria-labelledby="report-alerts">
          <h2 id="report-alerts">Linked alerts and evidence metadata</h2>
          {alerts.isError ? (
            <ErrorPanel
              error={alerts.error}
              retry={() => void alerts.refetch()}
            />
          ) : alerts.isPending ? (
            <Loading text="Reading linked alerts…" />
          ) : alerts.data.items.length === 0 ? (
            <p>No alerts are linked to this investigation.</p>
          ) : (
            <>
              <AlertRows alerts={alerts.data.items} />
              {alerts.data.next_cursor && (
                <p className="small">
                  Only the first {alerts.data.items.length} linked alerts are
                  included.
                </p>
              )}
            </>
          )}
          <p className="small">
            Evidence metadata only: rule, confidence, times and digests. No
            packet payloads are collected or included.
          </p>
        </section>

        <section aria-labelledby="report-timeline">
          <h2 id="report-timeline">Timeline</h2>
          {data.error ? (
            <ErrorPanel error={data.error} retry={data.retry} />
          ) : data.pending || !data.entries ? (
            <Loading text="Merging recorded activity…" />
          ) : data.entries.length === 0 ? (
            <p>No recorded activity.</p>
          ) : (
            <TimelineList entries={data.entries} />
          )}
        </section>

        <section aria-labelledby="report-audit">
          <h2 id="report-audit">Audit references</h2>
          <AuditReferences incident={incident} />
        </section>

        <footer className="report-footer">
          <p>
            Lumen is an agentless metadata monitor for a synthetic lab. Alerts
            are investigative signals for a person to review. Silence or a
            missing sensor is a telemetry gap, not proof of anything. This
            report does not describe any device&apos;s clinical condition and
            advises no action on a device.
          </p>
        </footer>
      </article>
    </div>
  );
}
