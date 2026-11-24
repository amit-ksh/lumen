"use client";

import { useState } from "react";
import { ApiFailure, type Outputs } from "../lib/api/client.ts";
import { useSession } from "./session-provider";
import { ActionError, ErrorPanel, Loading, Time, useResource } from "./ui";

type Settings = Outputs["dns_settings_api_v1_dns_settings_get"];
type Alert = Outputs["dns_alert_detail_api_v1_dns_alerts__alert_id__get"];

const outcomeLabel: Record<string, string> = {
  matched: "Outside approved domains",
  not_matched: "Within approved domains",
  not_applicable: "Rule not applicable",
};
const reasonLabel: Record<string, string> = {
  identity_unresolved: "Client identity unresolved or ambiguous",
  identity_not_high: "Identity confidence below high",
  baseline_not_active: "No active baseline at observation time",
  domain_baseline_not_configured: "No approved domains in the baseline",
  within_approved_domains: "Matched an approved domain suffix",
  domain_not_approved: "No approved domain suffix matched",
};

/**
 * Administrator controls for synthetic DNS enrichment (ADR-0047). Off by default; both the
 * workspace switch and each sensor opt-in must be on before the API stores anything.
 */
export function DnsSettingsPanel() {
  const { session, state } = useSession();
  const admin = state.user?.role === "admin";
  const settings = useResource(
    "dns_settings_api_v1_dns_settings_get",
    {},
    admin,
    "dns-settings",
  );
  const [busy, setBusy] = useState(false);
  const [failure, setFailure] = useState<unknown>();
  if (!admin) return null;
  async function run(work: () => Promise<unknown>) {
    if (busy) return;
    setBusy(true);
    setFailure(undefined);
    try {
      await work();
    } catch (error) {
      setFailure(error);
    } finally {
      setBusy(false);
      await settings.refetch();
    }
  }
  function toggleWorkspace(current: Settings) {
    return run(() =>
      session.request("update_dns_settings_api_v1_dns_settings_patch", {
        body: {
          workspace_version: current.workspace_version,
          enabled: !current.enabled,
        },
      }),
    );
  }
  function toggleSensor(current: Settings, index: number) {
    const sensor = current.sensors[index];
    return run(() =>
      session.request(
        "update_dns_sensor_api_v1_dns_sensors__sensor_id__patch",
        {
          path: { sensor_id: sensor.sensor_id },
          body: { version: sensor.version, opted_in: !sensor.opted_in },
        },
      ),
    );
  }
  return (
    <section className="dns-settings" aria-labelledby="dns-settings-heading">
      <h2 id="dns-settings-heading">DNS enrichment (synthetic fixtures)</h2>
      <p>
        Off by default. When enabled, a sensor that you also opt in may submit
        allowlisted fields of synthetic DNS fixtures whose names end in reserved
        labels (<code>.test</code>, <code>.example</code>, <code>.invalid</code>
        ). No packet payload, source port or free-text answer is accepted.
        Zeek&apos;s DNS analyzer, SNI and live capture remain unavailable.
      </p>
      {settings.isPending ? (
        <Loading text="Loading DNS enrichment settings…" />
      ) : settings.isError ? (
        <ErrorPanel
          error={settings.error}
          retry={() => void settings.refetch()}
        />
      ) : (
        <>
          <p role="status">
            Workspace switch:{" "}
            <strong>{settings.data.enabled ? "On" : "Off"}</strong> · settings
            version {settings.data.workspace_version}
          </p>
          <button
            className="button secondary"
            disabled={busy}
            aria-pressed={settings.data.enabled}
            onClick={() => void toggleWorkspace(settings.data)}
          >
            {settings.data.enabled
              ? "Turn DNS enrichment off"
              : "Turn DNS enrichment on"}
          </button>
          <h3>Sensor opt-in · {settings.data.sensors.length}</h3>
          {!settings.data.sensors.length && <p>No sensors are registered.</p>}
          <ul className="policy-list">
            {settings.data.sensors.map((sensor, index) => (
              <li key={sensor.sensor_id}>
                <span>
                  <bdi>{sensor.name}</bdi> · <bdi>{sensor.slug}</bdi> ·{" "}
                  {sensor.capture_mode}
                </span>
                <span>{sensor.opted_in ? "Opted in" : "Not opted in"}</span>
                <button
                  className="button secondary"
                  disabled={
                    busy || (!sensor.opted_in && sensor.capture_mode === "live")
                  }
                  aria-label={`${
                    sensor.opted_in ? "Remove opt-in for" : "Opt in"
                  } sensor ${sensor.name}`}
                  onClick={() => void toggleSensor(settings.data, index)}
                >
                  {sensor.opted_in ? "Remove opt-in" : "Opt in"}
                </button>
              </li>
            ))}
          </ul>
          <p className="small">{settings.data.boundary}</p>
        </>
      )}
      {failure !== undefined && failure instanceof ApiFailure && (
        <ActionError error={failure} />
      )}
    </section>
  );
}

/** DNS-001 alerts and their evidence. Analyst and administrator only: names are raw metadata. */
export function DnsAlertsPanel() {
  const { state } = useSession();
  const allowed =
    state.user?.role === "admin" || state.user?.role === "analyst";
  const alerts = useResource(
    "dns_alerts_api_v1_dns_alerts_get",
    { query: { limit: 25 } },
    allowed,
    "dns-alerts",
  );
  const [selected, setSelected] = useState<string>();
  if (!allowed) return null;
  return (
    <section className="dns-alerts" aria-labelledby="dns-alerts-heading">
      <h2 id="dns-alerts-heading">DNS-001 observations (synthetic)</h2>
      <p className="small">
        Investigative signals from synthetic DNS metadata. A query name outside
        the approved domains is not confirmed compromise, and silence is not
        evidence of safety.
      </p>
      {alerts.isPending ? (
        <Loading text="Loading DNS alerts…" />
      ) : alerts.isError ? (
        <ErrorPanel error={alerts.error} retry={() => void alerts.refetch()} />
      ) : !alerts.data.items.length ? (
        <p>No DNS-001 alerts. DNS enrichment may be off or nothing matched.</p>
      ) : (
        <ul className="policy-list">
          {alerts.data.items.map((alert) => (
            <li key={alert.id}>
              <span>
                <strong>{alert.title}</strong> · severity {alert.severity} ·
                evidence {alert.evidence_confidence} · identity{" "}
                {alert.identity_confidence}
              </span>
              <span>
                {alert.match_count} match{alert.match_count === 1 ? "" : "es"} ·{" "}
                <Time value={alert.first_seen_at} />
              </span>
              <button
                className="button secondary"
                aria-expanded={selected === alert.id}
                onClick={() =>
                  setSelected(selected === alert.id ? undefined : alert.id)
                }
              >
                {selected === alert.id ? "Hide facts" : "Show facts"}
              </button>
              {selected === alert.id && <AlertFacts id={alert.id} />}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

function AlertFacts({ id }: { id: string }) {
  const detail = useResource(
    "dns_alert_detail_api_v1_dns_alerts__alert_id__get",
    { path: { alert_id: id } },
    true,
    "dns-alert-detail",
  );
  if (detail.isPending) return <Loading text="Loading alert facts…" />;
  if (detail.isError)
    return (
      <ErrorPanel error={detail.error} retry={() => void detail.refetch()} />
    );
  const view: Alert = detail.data;
  return (
    <div className="dns-facts">
      <p className="small">{view.alert.description}</p>
      <dl className="record-facts">
        <div>
          <dt>Rule</dt>
          <dd>
            {view.rule.rule_id} version {view.rule.version}
          </dd>
        </div>
        <div>
          <dt>Predicate</dt>
          <dd>{view.rule.predicate}</dd>
        </div>
        <div>
          <dt>Match mode</dt>
          <dd>{view.rule.match}</dd>
        </div>
        <div>
          <dt>Identity requirement</dt>
          <dd>{view.rule.identity_requirement}</dd>
        </div>
        <div>
          <dt>Rule digest</dt>
          <dd className="break-id">{view.rule.spec_sha256}</dd>
        </div>
      </dl>
      {view.snapshots.map((snapshot) => (
        <div key={snapshot.baseline_revision_id}>
          <h3>
            Approved domains at baseline version {snapshot.baseline_version}
          </h3>
          {snapshot.erased ? (
            <p>The approved snapshot was erased by retention.</p>
          ) : !snapshot.approved_domains.length ? (
            <p>No approved domains were recorded.</p>
          ) : (
            <ul className="policy-list">
              {snapshot.approved_domains.map((suffix) => (
                <li key={suffix}>
                  <bdi className="endpoint">{suffix}</bdi>
                </li>
              ))}
            </ul>
          )}
        </div>
      ))}
      <h3>
        Evidence · showing {view.evidence.length} of {view.evidence_total}
      </h3>
      <ul className="policy-list">
        {view.evidence.map((item) => (
          <li key={item.observation.id}>
            <span>
              Query <bdi className="endpoint">{item.observation.query}</bdi> (
              {item.observation.qtype}
              {item.observation.rcode ? `, ${item.observation.rcode}` : ""})
            </span>
            <span>
              Client {item.observation.origin_ip} → resolver{" "}
              {item.observation.responder_ip}:{item.observation.responder_port}{" "}
              {item.observation.transport}
            </span>
            <span>
              Answers:{" "}
              {item.observation.answers.length
                ? item.observation.answers.join(", ")
                : "none recorded"}
            </span>
            <span>
              {outcomeLabel[item.observation.eval_outcome]} ·{" "}
              {reasonLabel[item.observation.eval_reason]} · observed{" "}
              <Time value={item.observation.observed_at} />
              {item.observation.time_quality === "skew_suspected"
                ? " · clock skew suspected"
                : ""}
            </span>
          </li>
        ))}
      </ul>
      <p className="small">{view.note}</p>
    </div>
  );
}
