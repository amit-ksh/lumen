"use client";

import "../app/status.css";
import type { ReactNode } from "react";
import { useQuery } from "@tanstack/react-query";
import {
  Cancel01Icon,
  CheckmarkCircle02Icon,
  HelpCircleIcon,
} from "@hugeicons/core-free-icons";
import { useSession } from "./session-provider";
import {
  ErrorPanel,
  Icon,
  Loading,
  PageHeading,
  Time,
  useResource,
} from "./ui";
import { RefreshButton } from "./investigation-common";

const VERSION = process.env.NEXT_PUBLIC_LUMEN_VERSION ?? "0.0.0";
const BUILD = process.env.NEXT_PUBLIC_LUMEN_BUILD || "dev";

type Probe =
  | { state: "ok"; stage: string | null }
  | { state: "not_ready" }
  | { state: "unreachable" };

async function probe(
  path: "live" | "ready",
  signal: AbortSignal,
): Promise<Probe> {
  try {
    const response = await fetch("/health/" + path, {
      cache: "no-store",
      credentials: "omit",
      signal,
    });
    const body: unknown = await response.json().catch(() => null);
    const stage =
      body && typeof body === "object" && "stage" in body
        ? String((body as { stage: unknown }).stage).slice(0, 40)
        : null;
    if (response.ok) return { state: "ok", stage };
    return response.status === 503
      ? { state: "not_ready" }
      : { state: "unreachable" };
  } catch {
    return { state: "unreachable" };
  }
}

type Tone = "ok" | "attention" | "unknown";
function Row({
  label,
  tone,
  value,
  note,
}: {
  label: string;
  tone: Tone;
  value: ReactNode;
  note?: ReactNode;
}) {
  return (
    <li className={"status-row tone-" + tone}>
      <span className="status-mark" aria-hidden="true">
        <Icon
          icon={
            tone === "ok"
              ? CheckmarkCircle02Icon
              : tone === "attention"
                ? Cancel01Icon
                : HelpCircleIcon
          }
          size={22}
          strokeWidth={2}
        />
      </span>
      <div>
        <strong>{label}</strong>
        <p>{note}</p>
      </div>
      <span className="pill neutral status-value">{value}</span>
    </li>
  );
}

export function SystemStatus() {
  const { state } = useSession();
  const health = useQuery({
    queryKey: [state.epoch, state.user?.id, "health"],
    enabled: state.status === "ready",
    queryFn: async ({ signal }) => ({
      live: await probe("live", signal),
      ready: await probe("ready", signal),
      checkedAt: new Date().toISOString(),
    }),
  });
  const summary = useResource(
    "monitoring_summary_api_v1_dashboard_summary_get",
    {},
  );
  const refresh = () => {
    void health.refetch();
    void summary.refetch();
  };
  const sensors = summary.data?.sensors;
  const live = health.data?.live;
  const ready = health.data?.ready;
  return (
    <>
      <PageHeading
        eyebrow="Operations"
        title="System status"
        actions={
          <RefreshButton
            busy={health.isFetching || summary.isFetching}
            refresh={refresh}
          />
        }
      >
        What the API reports about itself right now. Anything it does not report
        is shown as not reported, never as healthy.
      </PageHeading>
      {health.isPending || summary.isPending ? (
        <Loading text="Checking the API…" />
      ) : (
        <>
          <section className="panel" aria-labelledby="status-api">
            <h2 id="status-api">Service</h2>
            <ul className="status-list">
              <Row
                label="API liveness"
                tone={live?.state === "ok" ? "ok" : "attention"}
                value={live?.state === "ok" ? "Responding" : "Not reachable"}
                note="The API process answered a liveness request."
              />
              <Row
                label="API readiness"
                tone={
                  ready?.state === "ok"
                    ? "ok"
                    : ready?.state === "not_ready"
                      ? "attention"
                      : "unknown"
                }
                value={
                  ready?.state === "ok"
                    ? "Ready"
                    : ready?.state === "not_ready"
                      ? "Not ready"
                      : "Not reported"
                }
                note={
                  ready?.state === "ok" && ready.stage
                    ? "Reported stage: " +
                      ready.stage +
                      ". Readiness confirms the database schema check passed."
                    : "Readiness confirms the database schema check passed."
                }
              />
              <Row
                label="Schema and migration version"
                tone="unknown"
                value="Not reported"
                note="The API reports only that the schema check passed, not a version number."
              />
              <Row
                label="Detection worker last run"
                tone="unknown"
                value="Not reported"
                note={
                  summary.data?.alerts.latest_created_at ? (
                    <>
                      The worker does not report runs. The newest retained alert
                      was recorded{" "}
                      <Time value={summary.data.alerts.latest_created_at} />.
                    </>
                  ) : (
                    "The worker does not report runs and no alert is retained."
                  )
                }
              />
              <Row
                label="Build and version"
                tone="ok"
                value={"v" + VERSION + " · " + BUILD}
                note="Web build identifiers. The API does not report its own build."
              />
            </ul>
          </section>
          <section className="panel" aria-labelledby="status-sensors">
            <h2 id="status-sensors">Sensor contact</h2>
            {summary.isError ? (
              <ErrorPanel
                error={summary.error}
                retry={() => void summary.refetch()}
              />
            ) : sensors ? (
              <>
                <ul className="status-list">
                  <Row
                    label="Recent contact"
                    tone={Number(sensors.recent_contact) > 0 ? "ok" : "unknown"}
                    value={sensors.recent_contact}
                    note={
                      "of " +
                      sensors.registered +
                      " registered sensors sent a heartbeat recently."
                    }
                  />
                  <Row
                    label="Telemetry gap (stale contact)"
                    tone={
                      Number(sensors.stale_contact) > 0 ? "attention" : "ok"
                    }
                    value={sensors.stale_contact}
                    note="No recent heartbeat. A visibility question, not a finding about any device."
                  />
                  <Row
                    label="Contact unknown"
                    tone="unknown"
                    value={sensors.unknown_contact}
                    note="Registered but no heartbeat state is known yet."
                  />
                  <Row
                    label="Clock uncertain"
                    tone={
                      Number(sensors.clock_uncertain) > 0 ? "attention" : "ok"
                    }
                    value={sensors.clock_uncertain}
                    note="Sensors whose reported time could not be trusted."
                  />
                  <Row
                    label="Latest heartbeat received"
                    tone={sensors.latest_received_at ? "ok" : "unknown"}
                    value={
                      sensors.latest_received_at ? (
                        <Time value={sensors.latest_received_at} />
                      ) : (
                        "None"
                      )
                    }
                    note="Server receive time. Contact does not prove capture coverage."
                  />
                </ul>
                <p className="small muted">
                  Counts as of <Time value={summary.data.as_of} />. API checks
                  ran <Time value={health.data?.checkedAt ?? null} />.
                </p>
              </>
            ) : null}
          </section>
        </>
      )}
    </>
  );
}
