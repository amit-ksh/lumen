"use client";

import { useState } from "react";
import { ApiFailure, type Outputs } from "../lib/api/client.ts";
import { useSession } from "./session-provider";
import { ActionError, ErrorPanel, Loading, useResource } from "./ui";
import { IdentitySettingsPanel } from "./identity-settings-panel";
import { ImportsPanel } from "./imports-panel";

type Settings = Outputs["dns_settings_api_v1_dns_settings_get"];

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
    <>
      <section className="dns-settings" aria-labelledby="dns-settings-heading">
        <h2 id="dns-settings-heading">DNS enrichment (synthetic fixtures)</h2>
        <p>
          Off by default. When enabled, a sensor that you also opt in may submit
          allowlisted fields of synthetic DNS fixtures whose names end in
          reserved labels (<code>.test</code>, <code>.example</code>,{" "}
          <code>.invalid</code>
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
                      busy ||
                      (!sensor.opted_in && sensor.capture_mode === "live")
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
      <IdentitySettingsPanel />
      <ImportsPanel />
    </>
  );
}
