"use client";

import "../app/overview.css";
import {
  useEffect,
  useRef,
  useState,
  type CSSProperties,
  type ReactNode,
} from "react";
import {
  AlertCircleIcon,
  ArrowUpRight01Icon,
  Briefcase01Icon,
  ComputerIcon,
  PauseIcon,
  PlayIcon,
  Radar01Icon,
  InformationCircleIcon,
} from "@hugeicons/core-free-icons";
import {
  ErrorPanel,
  Icon,
  Loading,
  PageHeading,
  Time,
  useResource,
} from "./ui";
import { liveRefresh, useLiveRefresh } from "./live-refresh";
import {
  RefreshButton,
  Severity,
  Status,
  kindLabels,
  type AlertRef,
} from "./investigation-common";

type Props = {
  openDevices: () => void;
  openSensors: () => void;
  openAlerts: () => void;
  openIncidents: () => void;
  openAlert: (target: AlertRef) => void;
};

const LIVE_INTERVAL = 60_000;
/** One-time-per-page-session flags: the entrance and count-up never replay. */
const played = { value: false };

export function Count({ value }: { value: string }) {
  return (
    <span className="exact-count">
      {value.replace(/\B(?=(\d{3})+(?!\d))/g, ",")}
    </span>
  );
}

type Style = CSSProperties & Record<`--${string}`, string | number>;

/**
 * The DOM text is always the exact final count. While `animate` is set, the
 * real text is transparent and a CSS counter overlay animates up to it. The
 * overlay only exists under `prefers-reduced-motion: no-preference`.
 */
function MetricValue({ value, animate }: { value: string; animate: boolean }) {
  const count = Number(value);
  const reduced = () =>
    window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  const previous = useRef<number | null>(null);
  const [from, setFrom] = useState(0);
  const [run, setRun] = useState(0);
  const [active, setActive] = useState(
    animate && count > 0 && count < 1000 && !reduced(),
  );
  // A later change counts from the old value to the new one. Text stays final.
  useEffect(() => {
    const before = previous.current;
    previous.current = count;
    if (before === null || before === count) return;
    if (count < 1000 && before < 1000 && !reduced()) {
      setFrom(before);
      setRun((value) => value + 1);
      setActive(true);
    }
  }, [count]);
  useEffect(() => {
    if (!active) return;
    const timer = window.setTimeout(() => setActive(false), 1400);
    return () => window.clearTimeout(timer);
  }, [active, run]);
  return (
    <strong
      key={run}
      className={"metric-value" + (active ? " is-counting" : "")}
      style={{ "--mg-n": count, "--mg-from": from } as Style}
      onAnimationEnd={() => setActive(false)}
    >
      <Count value={value} />
    </strong>
  );
}

function ArrowChip({
  label,
  onClick,
  small = false,
}: {
  label: string;
  onClick: () => void;
  small?: boolean;
}) {
  return (
    <button
      type="button"
      className={"arrow-chip" + (small ? " small" : "")}
      aria-label={label}
      title={label}
      onClick={onClick}
    >
      <span className="arrow-chip-disc">
        <Icon icon={ArrowUpRight01Icon} size={18} strokeWidth={2} />
      </span>
    </button>
  );
}

function StatCard({
  title,
  icon,
  value,
  link,
  open,
  animate,
  step,
  hero = false,
  children,
}: {
  title: string;
  icon: Parameters<typeof Icon>[0]["icon"];
  value: string;
  link: string;
  open: () => void;
  animate: boolean;
  step: number;
  hero?: boolean;
  children: ReactNode;
}) {
  return (
    <section
      className={"overview-stat card" + (hero ? " hero" : "")}
      style={{ "--step": step } as Style}
    >
      <header className="stat-head">
        <span className="stat-title">
          <Icon icon={icon} size={20} strokeWidth={2} />
          <h2>{title}</h2>
        </span>
        <ArrowChip label={link} onClick={open} />
      </header>
      <MetricValue value={value} animate={animate} />
      <div className="stat-foot">{children}</div>
    </section>
  );
}

type Summary = NonNullable<
  ReturnType<
    typeof useResource<"monitoring_summary_api_v1_dashboard_summary_get">
  >["data"]
>;

function pct(part: number, total: number) {
  return total > 0 ? Math.round((part / total) * 100) : 0;
}

function IdentityBars({ events }: { events: Summary["events"] }) {
  const rows = [
    {
      key: "resolved",
      label: "Resolved",
      n: Number(events.resolved_identity),
      raw: events.resolved_identity,
    },
    {
      key: "ambiguous",
      label: "Ambiguous",
      n: Number(events.ambiguous_identity),
      raw: events.ambiguous_identity,
    },
    {
      key: "unknown",
      label: "Unknown",
      n: Number(events.unknown_identity),
      raw: events.unknown_identity,
    },
  ];
  const total = Number(events.retained);
  const max = Math.max(...rows.map((row) => row.n), 1);
  return (
    <>
      <div className="bars" role="group" aria-labelledby="identity-heading">
        {rows.map((row, index) => (
          <div className="bar-col" key={row.key}>
            <div className="bar-track">
              <span
                className={
                  "bar-slot bar-" + row.key + (row.n === 0 ? " is-empty" : "")
                }
                style={
                  {
                    "--bar-h":
                      row.n > 0 ? Math.max(30, (row.n / max) * 100) : 100,
                    "--bar-i": index,
                  } as Style
                }
              >
                <span className="bar-fill" />
                <span className="bar-chip">
                  <Count value={row.raw} />
                  {total > 0 && <> · {pct(row.n, total)}%</>}
                </span>
              </span>
            </div>
            <span className="bar-label">{row.label}</span>
          </div>
        ))}
      </div>
      <table className="sr-only">
        <caption>Retained event identity at original observation</caption>
        <thead>
          <tr>
            <th scope="col">Identity</th>
            <th scope="col">Events</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={row.key}>
              <th scope="row">{row.label}</th>
              <td>{row.raw}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="card-foot">
        Clock skew suspected: <Count value={events.skew_suspected} />. Striped
        columns have no retained events in that category; that is not a measure
        of safety.
      </p>
    </>
  );
}

const ARC = "M 22 104 A 80 80 0 0 1 182 104";

function Gauge({ sensors }: { sensors: Summary["sensors"] }) {
  const recent = Number(sensors.recent_contact);
  const stale = Number(sensors.stale_contact);
  const unknown = Number(sensors.unknown_contact);
  const registered = Number(sensors.registered);
  const sum = recent + stale + unknown;
  const share = (n: number) => (sum > 0 ? (n / sum) * 100 : 0);
  // Solid green is only ever the recent share. Stale and unknown are hatched.
  const arcs = [
    { key: "unknown", n: unknown, start: share(recent + stale) },
    { key: "stale", n: stale, start: share(recent) },
    { key: "recent", n: recent, start: 0 },
  ];
  const stroke = {
    recent: "var(--color-chart-1)",
    stale: "url(#stale-stripe)",
    unknown: "url(#gap-stripe)",
  } as const;
  return (
    <>
      <div className="gauge">
        <svg viewBox="0 0 204 120" aria-hidden="true" focusable="false">
          <defs>
            <pattern
              id="gap-stripe"
              width="6"
              height="6"
              patternUnits="userSpaceOnUse"
              patternTransform="rotate(45)"
            >
              <rect
                width="6"
                height="6"
                style={{ fill: "var(--color-pattern-bg)" }}
              />
              <line
                x1="0"
                y1="0"
                x2="0"
                y2="6"
                style={{ stroke: "var(--color-pattern-line)" }}
                strokeWidth="1.6"
              />
            </pattern>
            <pattern
              id="stale-stripe"
              width="6"
              height="6"
              patternUnits="userSpaceOnUse"
              patternTransform="rotate(45)"
            >
              <rect
                width="6"
                height="6"
                style={{ fill: "var(--color-pattern-warn-bg)" }}
              />
              <line
                x1="0"
                y1="0"
                x2="0"
                y2="6"
                style={{ stroke: "var(--color-pattern-warn-line)" }}
                strokeWidth="2.4"
              />
            </pattern>
          </defs>
          <path
            d={ARC}
            pathLength={100}
            fill="none"
            style={{ stroke: "var(--color-pattern-bg)" }}
            strokeWidth={24}
            strokeLinecap="round"
          />
          {registered === 0 || sum === 0 ? (
            <path
              d={ARC}
              pathLength={100}
              fill="none"
              stroke="url(#gap-stripe)"
              strokeWidth={24}
              strokeLinecap="round"
            />
          ) : (
            arcs.map((arc, index) =>
              arc.n > 0 ? (
                <path
                  key={arc.key}
                  className={"arc arc-" + arc.key}
                  d={ARC}
                  pathLength={100}
                  fill="none"
                  stroke={stroke[arc.key as keyof typeof stroke]}
                  strokeWidth={24}
                  strokeLinecap={arc.key === "recent" ? "round" : "butt"}
                  strokeDasharray={`${share(arc.n)} 100`}
                  strokeDashoffset={-arc.start}
                  style={{ "--arc-i": 2 - index } as Style}
                />
              ) : null,
            )
          )}
        </svg>
        <div className="gauge-center">
          {registered === 0 ? (
            <p className="gauge-sub">No sensors registered: no visibility.</p>
          ) : (
            <>
              <strong className="gauge-value">
                <Count value={sensors.recent_contact} /> of{" "}
                <Count value={sensors.registered} />
              </strong>
              <span className="gauge-sub">sensors with recent heartbeat</span>
            </>
          )}
        </div>
      </div>
      <ul className="legend">
        <li>
          <i className="swatch swatch-recent" />
          Recent <Count value={sensors.recent_contact} />
        </li>
        <li>
          <i className="swatch swatch-stale" />
          Stale <Count value={sensors.stale_contact} />
        </li>
        <li>
          <i className="swatch swatch-unknown" />
          Unknown <Count value={sensors.unknown_contact} />
        </li>
      </ul>
      <p className="card-foot">
        Heartbeat confirms receipt, not capture coverage.
      </p>
    </>
  );
}

function pad(n: number) {
  return String(n).padStart(2, "0");
}
function elapsed(seconds: number) {
  const s = Math.max(0, Math.floor(seconds));
  return (
    pad(Math.floor(s / 3600)) +
    ":" +
    pad(Math.floor((s % 3600) / 60)) +
    ":" +
    pad(s % 60)
  );
}

function HeartbeatCard({
  summary,
  fetchedAt,
  pulse,
}: {
  summary: Summary;
  fetchedAt: number;
  pulse: number;
}) {
  const [paused, setPaused] = useState(false);
  // The ring runs only after a newer heartbeat arrives, and is removed within 5s.
  const [finished, setFinished] = useState(0);
  const ringing = pulse > 0 && finished !== pulse;
  useEffect(() => {
    if (pulse === 0) return;
    const timer = window.setTimeout(() => setFinished(pulse), 4900);
    return () => window.clearTimeout(timer);
  }, [pulse]);
  const [now, setNow] = useState(fetchedAt);
  useEffect(() => {
    if (paused) return;
    const timer = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(timer);
  }, [paused, fetchedAt]);
  const latest = summary.sensors.latest_received_at;
  const base = latest
    ? (Date.parse(summary.as_of) - Date.parse(latest)) / 1000
    : null;
  const seconds =
    base === null ? null : base + Math.max(0, now - fetchedAt) / 1000;
  const gap =
    Number(summary.sensors.recent_contact) === 0 ||
    Number(summary.sensors.stale_contact) > 0;
  return (
    <section className="card feature" aria-labelledby="heartbeat-heading">
      <header className="feature-head">
        <h2 id="heartbeat-heading">Sensor heartbeat</h2>
        <span className="beat" aria-hidden="true">
          {ringing && <i key={pulse} className="beat-ring" />}
          <i className="beat-dot" />
        </span>
      </header>
      <p className="feature-clock">
        {seconds === null ? "Not recorded" : elapsed(seconds)}
      </p>
      <p className="feature-caption">Elapsed since latest receipt</p>
      <p className="feature-time">
        <Time value={latest} />
      </p>
      {gap && (
        <p className="feature-gap">
          Silence is a telemetry gap, not a safe state.
        </p>
      )}
      <button
        type="button"
        className="feature-toggle"
        aria-pressed={paused}
        onClick={() => setPaused((value) => !value)}
      >
        <span className="swap" aria-hidden="true">
          <span className="swap-a">
            <Icon icon={PauseIcon} size={18} strokeWidth={2} />
          </span>
          <span className="swap-b">
            <Icon icon={PlayIcon} size={18} strokeWidth={2} />
          </span>
        </span>
        Pause live time
      </button>
    </section>
  );
}

function SkeletonLines() {
  return (
    <div className="skeleton-lines" aria-hidden="true">
      {[0, 1, 2].map((index) => (
        <span key={index} className="skeleton skeleton-line" />
      ))}
    </div>
  );
}

function SkeletonBento() {
  return (
    <div className="bento-host" aria-hidden="true">
      <div className="bento">
        {[3, 3, 3, 3, 6, 3, 3, 5, 4, 3].map((span, index) => (
          <div
            key={index}
            className="card skeleton"
            style={{
              gridColumn: "span " + span,
              minHeight: index < 4 ? 168 : 220,
            }}
          />
        ))}
      </div>
    </div>
  );
}

export function Overview({
  openDevices,
  openSensors,
  openAlerts,
  openIncidents,
  openAlert,
}: Props) {
  // Live refresh: one read of each source per minute while visible, pausable.
  const { live } = useLiveRefresh();
  const setLive = liveRefresh.setLive;
  const every = live ? LIVE_INTERVAL : false;
  const summary = useResource(
    "monitoring_summary_api_v1_dashboard_summary_get",
    {},
    true,
    "shared",
    every,
  );
  const alerts = useResource(
    "alerts_api_v1_alerts_get",
    { query: { limit: 4 } },
    true,
    "shared",
    every,
  );
  const cases = useResource(
    "incidents_api_v1_incidents_get",
    { query: { status: "open", limit: 4 } },
    true,
    "shared",
    every,
  );
  // Change detection. Nothing fires on the first load, only when data changes.
  const [pulse, setPulse] = useState(0);
  const [fresh, setFresh] = useState<ReadonlySet<string>>(new Set());
  const [beatNote, setBeatNote] = useState(false);
  const [alertNote, setAlertNote] = useState(0);
  const beat = useRef<string | null | undefined>(undefined);
  const seen = useRef<Set<string> | null>(null);
  // One polite live region announces a refresh once, combining what changed.
  const announce = [
    beatNote ? "Sensor heartbeat updated." : "",
    alertNote === 1
      ? "1 new alert since the last refresh."
      : alertNote > 1
        ? alertNote + " new alerts since the last refresh."
        : "",
  ]
    .filter(Boolean)
    .join(" ");
  const latest = summary.data?.sensors.latest_received_at;
  useEffect(() => {
    if (!summary.data) return;
    const before = beat.current;
    beat.current = latest ?? null;
    if (before !== undefined && latest && (!before || latest > before)) {
      setPulse((value) => value + 1);
      setBeatNote(true);
    }
  }, [summary.data, latest]);
  useEffect(() => {
    if (!alerts.data) return;
    const keys = alerts.data.items.map((item) => item.kind + ":" + item.id);
    if (seen.current) {
      const added = keys.filter((key) => !seen.current!.has(key));
      setFresh(new Set(added));
      setAlertNote(added.length);
    }
    seen.current = new Set([...(seen.current ?? []), ...keys]);
  }, [alerts.data]);
  const [first] = useState(() => !played.value);
  const value = summary.data;
  useEffect(() => {
    if (value) played.value = true;
  }, [value]);
  const animate = first;
  const contactGaps = value
    ? Number(value.sensors.stale_contact) +
      Number(value.sensors.unknown_contact)
    : 0;
  return (
    <>
      <PageHeading
        eyebrow="Monitoring workspace"
        title="Overview"
        actions={
          <>
            <RefreshButton
              busy={summary.isFetching || alerts.isFetching || cases.isFetching}
              refresh={() => {
                void summary.refetch();
                void alerts.refetch();
                void cases.refetch();
                liveRefresh.requestRead();
              }}
            />
            <button type="button" className="button" onClick={openAlerts}>
              All alerts
            </button>
          </>
        }
      >
        Review retained synthetic metadata, then follow the evidence into a
        human investigation.
      </PageHeading>
      <div className="visibility-note">
        <Icon icon={InformationCircleIcon} size={40} />
        <div>
          <strong>Synthetic lab · Capture coverage unverified</strong>
          <p>
            Sensor contact confirms received heartbeats. It does not establish
            complete traffic visibility or device condition.
          </p>
        </div>
      </div>
      {summary.isError ? (
        <ErrorPanel
          error={summary.error}
          retry={() => void summary.refetch()}
        />
      ) : summary.isPending || !value ? (
        <>
          <Loading text="Loading retained-record summary…" />
          <SkeletonBento />
        </>
      ) : (
        <>
          <div className="overview-as-of">
            <p>
              Retained records as of <Time value={value.as_of} />
            </p>
            <button
              type="button"
              className="live-toggle"
              aria-pressed={!live}
              onClick={() => setLive(!live)}
            >
              <span className="swap" aria-hidden="true">
                <span className="swap-a">
                  <Icon icon={PauseIcon} size={16} strokeWidth={2} />
                </span>
                <span className="swap-b">
                  <Icon icon={PlayIcon} size={16} strokeWidth={2} />
                </span>
              </span>
              {live ? "Pause live refresh" : "Resume live refresh"}
            </button>
            <span className="live-note">
              {live
                ? "Refreshes every 60 seconds while this tab is visible."
                : "Live refresh is paused. Data may be out of date."}
            </span>
            <div className="sr-only" aria-live="polite" data-live-region>
              {announce}
            </div>
          </div>
          <div className="bento-host">
            <div className={"bento" + (animate ? " is-entering" : "")}>
              <div className="overview-stats">
                <StatCard
                  hero
                  step={0}
                  animate={animate}
                  title="Retained alerts"
                  icon={AlertCircleIcon}
                  value={value.alerts.total}
                  link="Review investigative signals"
                  open={openAlerts}
                >
                  {Number(value.alerts.total) === 0 ? (
                    <p>
                      No retained alerts. Not evidence of complete visibility.
                    </p>
                  ) : (
                    <>
                      <p>
                        <Count value={value.alerts.network} /> network ·{" "}
                        <Count value={value.alerts.sensor} /> sensor visibility
                        · <Count value={value.alerts.signal} /> signal
                      </p>
                      <span className="chip-on-dark">
                        <Count value={value.alerts.medium} /> medium ·{" "}
                        <Count value={value.alerts.low} /> low severity
                      </span>
                    </>
                  )}
                </StatCard>
                <StatCard
                  step={1}
                  animate={animate}
                  title="Human investigations"
                  icon={Briefcase01Icon}
                  value={value.incidents.total}
                  link="Review investigations"
                  open={openIncidents}
                >
                  <p>
                    <Count value={value.incidents.open} /> open ·{" "}
                    <Count value={value.incidents.under_review} /> under review
                  </p>
                  <span className="pill soft">
                    <Count value={value.incidents.resolved} />
                    &nbsp;resolved
                  </span>
                </StatCard>
                <StatCard
                  step={1}
                  animate={animate}
                  title="Registered devices"
                  icon={ComputerIcon}
                  value={value.inventory.registered}
                  link="Review inventory"
                  open={openDevices}
                >
                  <p>
                    <Count value={value.inventory.active} /> active inventory ·{" "}
                    <Count value={value.inventory.archived} /> archived
                  </p>
                </StatCard>
                <StatCard
                  step={1}
                  animate={animate}
                  title="Sensor contact"
                  icon={Radar01Icon}
                  value={value.sensors.recent_contact}
                  link="Review sensor visibility"
                  open={openSensors}
                >
                  <p>
                    Recent · <Count value={value.sensors.stale_contact} /> stale
                    · <Count value={value.sensors.unknown_contact} /> unknown
                  </p>
                </StatCard>
              </div>
              <section
                className="card c-identity"
                style={{ "--step": 2 } as Style}
                aria-labelledby="identity-heading"
              >
                <h2 id="identity-heading">Retained event identity</h2>
                <IdentityBars events={value.events} />
              </section>
              <section
                className="card c-gaps"
                style={{ "--step": 2 } as Style}
                aria-labelledby="gaps-heading"
              >
                <h2 id="gaps-heading">Visibility gaps</h2>
                <p className="gap-headline">
                  <strong>
                    <Count value={String(contactGaps)} />
                  </strong>{" "}
                  {contactGaps === 1
                    ? "sensor without recent contact"
                    : "sensors without recent contact"}
                </p>
                <p className="gap-sub">
                  Silence is a telemetry gap, not a safe state.
                </p>
                <dl className="gap-list">
                  <div>
                    <dt>Stale contact</dt>
                    <dd>
                      <Count value={value.sensors.stale_contact} />
                    </dd>
                  </div>
                  <div>
                    <dt>Unknown contact</dt>
                    <dd>
                      <Count value={value.sensors.unknown_contact} />
                    </dd>
                  </div>
                  <div>
                    <dt>Clock uncertain</dt>
                    <dd>
                      <Count value={value.sensors.clock_uncertain} />
                    </dd>
                  </div>
                </dl>
                <button type="button" className="button" onClick={openSensors}>
                  Review visibility gaps
                </button>
              </section>
              <section
                className="card c-cases"
                style={{ "--step": 2 } as Style}
                aria-labelledby="cases-heading"
              >
                <header className="card-head">
                  <h2 id="cases-heading">Open investigations</h2>
                </header>
                {cases.isError ? (
                  <ErrorPanel
                    error={cases.error}
                    retry={() => void cases.refetch()}
                  />
                ) : cases.isPending ? (
                  <>
                    <Loading text="Loading open investigations…" />
                    <SkeletonLines />
                  </>
                ) : cases.data.items.length ? (
                  <ul className="row-list">
                    {cases.data.items.map((item) => (
                      <li
                        key={item.kind + ":" + item.id}
                        className="row case-row"
                      >
                        <span className="tile" aria-hidden="true">
                          <Icon icon={Briefcase01Icon} size={20} />
                        </span>
                        <div className="row-main">
                          <button
                            type="button"
                            className="record-link"
                            aria-label={"Review investigation: " + item.title}
                            onClick={openIncidents}
                          >
                            <strong>{item.title}</strong>
                          </button>
                          <span className="muted">{kindLabels[item.kind]}</span>
                        </div>
                        <Status value={item.status} />
                      </li>
                    ))}
                  </ul>
                ) : (
                  <div className="state-panel compact">
                    No open investigations recorded.
                  </div>
                )}
              </section>
              <section
                className="card c-alerts"
                style={{ "--step": 3 } as Style}
                role="region"
                aria-label="Recent alert signals"
              >
                <header className="card-head">
                  <div>
                    <h2>Recently recorded alerts</h2>
                    <p>
                      Severity, evidence and identity confidence remain
                      separate.
                    </p>
                  </div>
                  <button
                    type="button"
                    className="button secondary slim"
                    aria-label="See all alerts"
                    onClick={openAlerts}
                  >
                    See all
                  </button>
                </header>
                {alerts.isError ? (
                  <ErrorPanel
                    error={alerts.error}
                    retry={() => void alerts.refetch()}
                  />
                ) : alerts.isPending ? (
                  <>
                    <Loading text="Loading recent alerts…" />
                    <SkeletonLines />
                  </>
                ) : alerts.data.items.length ? (
                  <ul className="row-list">
                    {alerts.data.items.map((item) => (
                      <li
                        key={item.kind + ":" + item.id}
                        className={
                          "row alert-row" +
                          (fresh.has(item.kind + ":" + item.id)
                            ? " is-new"
                            : "")
                        }
                      >
                        <div className="row-main">
                          <strong>{item.title}</strong>
                          <div className="row-chips">
                            {fresh.has(item.kind + ":" + item.id) && (
                              <span className="pill new-chip">
                                New since refresh
                              </span>
                            )}
                            <Severity value={item.severity} />
                            <span className="pill neutral">
                              Evidence: {item.evidence_confidence}
                            </span>
                            <span className="pill neutral">
                              Identity: {item.identity_confidence}
                            </span>
                          </div>
                        </div>
                        <ArrowChip
                          label={"Review alert: " + item.title}
                          small
                          onClick={() =>
                            openAlert({ kind: item.kind, id: item.id })
                          }
                        />
                      </li>
                    ))}
                  </ul>
                ) : (
                  <div className="state-panel">
                    No retained alerts. This does not establish complete capture
                    visibility.
                  </div>
                )}
              </section>
              <section
                className="card c-gauge"
                style={{ "--step": 3 } as Style}
                aria-labelledby="gauge-heading"
              >
                <h2 id="gauge-heading">Contact status</h2>
                <Gauge sensors={value.sensors} />
              </section>
              <div className="c-heartbeat" style={{ "--step": 3 } as Style}>
                <HeartbeatCard
                  summary={value}
                  fetchedAt={summary.dataUpdatedAt}
                  pulse={pulse}
                />
              </div>
              <aside
                className="card overview-context c-scope"
                style={{ "--step": 3 } as Style}
                aria-label="Metadata scope and time"
              >
                <h2>Metadata scope</h2>
                <dl className="record-facts">
                  <div>
                    <dt>Retained events</dt>
                    <dd>
                      <Count value={value.events.retained} />
                    </dd>
                  </div>
                  <div>
                    <dt>Resolved original identity</dt>
                    <dd>
                      <Count value={value.events.resolved_identity} />
                    </dd>
                  </div>
                  <div>
                    <dt>Unknown original identity</dt>
                    <dd>
                      <Count value={value.events.unknown_identity} />
                    </dd>
                  </div>
                  <div>
                    <dt>Ambiguous original identity</dt>
                    <dd>
                      <Count value={value.events.ambiguous_identity} />
                    </dd>
                  </div>
                  <div>
                    <dt>Clock skew suspected</dt>
                    <dd>
                      <Count value={value.events.skew_suspected} />
                    </dd>
                  </div>
                  <div>
                    <dt>Latest source observed time</dt>
                    <dd>
                      <Time value={value.events.latest_observed_at} />
                    </dd>
                  </div>
                  <div>
                    <dt>Latest event receive time</dt>
                    <dd>
                      <Time value={value.events.latest_received_at} />
                    </dd>
                  </div>
                  <div>
                    <dt>Latest heartbeat receive time</dt>
                    <dd>
                      <Time value={value.sensors.latest_received_at} />
                    </dd>
                  </div>
                </dl>
                <p className="muted">
                  Original identity is an observation-time mapping, not proof of
                  physical device identity. Absence of records may reflect a
                  visibility gap.
                </p>
              </aside>
            </div>
          </div>
        </>
      )}
    </>
  );
}
