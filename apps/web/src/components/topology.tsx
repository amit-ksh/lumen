"use client";

import "../app/topology.css";
import { useMemo, useState, type KeyboardEvent } from "react";
import { useQuery } from "@tanstack/react-query";
import {
  Layers01Icon,
  Menu01Icon,
  Radar01Icon,
  ComputerIcon,
  HierarchySquare01Icon,
} from "@hugeicons/core-free-icons";
import { ApiFailure } from "../lib/api/client.ts";
import { useSession } from "./session-provider";
import { EmptyState, ErrorPanel, Icon, Loading, PageHeading } from "./ui";
import { RefreshButton } from "./investigation-common";
import {
  buildTopology,
  countAlerts,
  isDevice,
  type AlertItem,
  type Device,
  type Mapping,
  type Segment,
  type Sensor,
  type Topology as TopologyModel,
  type TopologyNode,
} from "./topology-model";

type Opener = (kind: "sensor" | "segment" | "device", id: string) => void;

const PAGE = 100;
/** Read budget: each role has 120 reads a minute, so every list is capped. */
const MAX_PAGES = {
  sensors: 2,
  segments: 2,
  devices: 3,
  mappings: 3,
  alerts: 3,
};

type Paged<T> = { items: T[]; next_cursor: string | null };
async function collect<T>(
  pages: number,
  read: (after: string | undefined) => Promise<Paged<T>>,
): Promise<{ items: T[]; truncated: boolean }> {
  const items: T[] = [];
  let after: string | undefined;
  for (let page = 0; page < pages; page++) {
    const result = await read(after);
    items.push(...result.items);
    if (!result.next_cursor) return { items, truncated: false };
    after = result.next_cursor;
  }
  return { items, truncated: true };
}

type Section<T> =
  | { status: "ok"; items: T[]; truncated: boolean }
  | { status: "withheld" }
  | { status: "failed" };
type Loaded = {
  sensors: Section<Sensor>;
  segments: Section<Segment>;
  devices: Section<Device>;
  mappings: Section<Mapping>;
  alerts: Section<AlertItem>;
};

function useTopologyData() {
  const { session, state } = useSession();
  return useQuery<Loaded, ApiFailure>({
    queryKey: [state.epoch, state.user?.tenant_id, state.user?.id, "topology"],
    enabled: state.status === "ready",
    queryFn: async ({ signal }) => {
      async function section<T>(
        pages: number,
        read: (after: string | undefined) => Promise<Paged<T>>,
      ): Promise<Section<T>> {
        try {
          return { status: "ok", ...(await collect(pages, read)) };
        } catch (error) {
          if (error instanceof ApiFailure && error.code === "forbidden")
            return { status: "withheld" };
          if (error instanceof ApiFailure && error.code === "aborted")
            throw error;
          return { status: "failed" };
        }
      }
      const [sensors, segments, devices, mappings, alerts] = await Promise.all([
        section(MAX_PAGES.sensors, (after) =>
          session.request(
            "sensors_api_v1_sensors_get",
            { query: { limit: PAGE, after } },
            signal,
          ),
        ),
        section(MAX_PAGES.segments, (after) =>
          session.request(
            "segments_api_v1_capture_segments_get",
            { query: { limit: PAGE, after, include_archived: true } },
            signal,
          ),
        ),
        section(MAX_PAGES.devices, async (after) => {
          const page = await session.request(
            "devices_api_v1_devices_get",
            { query: { limit: PAGE, after } },
            signal,
          );
          return {
            items: page.items.filter(isDevice),
            next_cursor: page.next_cursor,
          };
        }),
        section(MAX_PAGES.mappings, (after) =>
          session.request(
            "mappings_api_v1_device_mappings_get",
            { query: { limit: PAGE, after } },
            signal,
          ),
        ),
        section(MAX_PAGES.alerts, (after) =>
          session.request(
            "alerts_api_v1_alerts_get",
            { query: { limit: PAGE, after } },
            signal,
          ),
        ),
      ]);
      return { sensors, segments, devices, mappings, alerts };
    },
  });
}

const items = <T,>(section: Section<T>): T[] =>
  section.status === "ok" ? section.items : [];

const NODE_W = 216;
const NODE_H = 58;
const GAP = 14;
const PAD = 8;
const COLS = [PAD, 276, 544];
const WIDTH = COLS[2]! + NODE_W + PAD;

function place(topology: TopologyModel) {
  const at = new Map<string, { x: number; y: number }>();
  const lanes = [topology.sensors, topology.segments, topology.devices];
  lanes.forEach((lane, column) =>
    lane.forEach((node, row) =>
      at.set(node.key, {
        x: COLS[column]!,
        y: PAD + 30 + row * (NODE_H + GAP),
      }),
    ),
  );
  const rows = Math.max(1, ...lanes.map((lane) => lane.length));
  return { at, height: PAD * 2 + 30 + rows * (NODE_H + GAP) };
}

function clip(text: string, max: number) {
  return text.length > max ? text.slice(0, max - 1) + "…" : text;
}
const alertsLabel = (count: number) =>
  count === 0
    ? "no retained alerts attributed"
    : count + (count === 1 ? " retained alert" : " retained alerts");

function kindName(node: TopologyNode) {
  return node.kind === "sensor"
    ? "Sensor"
    : node.kind === "segment"
      ? "Capture segment"
      : "Device";
}
function describe(node: TopologyNode) {
  return `${kindName(node)} ${node.label}. ${node.stateLabel}. ${alertsLabel(node.alerts)}.`;
}
function openKind(node: TopologyNode): "sensor" | "segment" | "device" {
  return node.kind === "sensor"
    ? "sensor"
    : node.kind === "segment"
      ? "segment"
      : "device";
}

function MapView({
  topology,
  open,
}: {
  topology: TopologyModel;
  open: Opener;
}) {
  const { at, height } = useMemo(() => place(topology), [topology]);
  const [active, setActive] = useState<string>();
  const linked = useMemo(() => {
    const set = new Set<string>();
    if (!active) return set;
    set.add(active);
    // Walk both directions so a device highlights its sensors too.
    let grew = true;
    while (grew) {
      grew = false;
      for (const edge of topology.edges) {
        if (set.has(edge.from) !== set.has(edge.to)) {
          set.add(edge.from);
          set.add(edge.to);
          grew = true;
        }
      }
    }
    return set;
  }, [active, topology.edges]);
  function press(event: KeyboardEvent, node: TopologyNode) {
    if ((event.key === "Enter" || event.key === " ") && node.id) {
      event.preventDefault();
      open(openKind(node), node.id);
    }
  }
  const all = [...topology.sensors, ...topology.segments, ...topology.devices];
  const headings = ["Sensors", "Capture segments", "Devices"];
  const sensorState = new Map(topology.sensors.map((s) => [s.key, s.state]));
  return (
    <div className="topo-scroll">
      <svg
        className="topo-svg"
        viewBox={`0 0 ${WIDTH} ${height}`}
        role="group"
        aria-label="Topology map of sensors, capture segments and devices. A keyboard list of the same nodes is available in List view."
      >
        <defs>
          <pattern
            id="topo-gap"
            width="8"
            height="8"
            patternUnits="userSpaceOnUse"
            patternTransform="rotate(45)"
          >
            <rect width="8" height="8" className="topo-gap-bg" />
            <line x1="0" y1="0" x2="0" y2="8" className="topo-gap-line" />
          </pattern>
        </defs>
        {headings.map((heading, index) => (
          <text
            key={heading}
            x={COLS[index]}
            y={PAD + 14}
            className="topo-heading"
          >
            {heading}
          </text>
        ))}
        {topology.edges.map((edge) => {
          const a = at.get(edge.from);
          const b = at.get(edge.to);
          if (!a || !b) return null;
          const x1 = a.x + NODE_W;
          const y1 = a.y + NODE_H / 2;
          const x2 = b.x;
          const y2 = b.y + NODE_H / 2;
          const mid = (x1 + x2) / 2;
          const on = active && linked.has(edge.from) && linked.has(edge.to);
          const uncertain =
            edge.from.startsWith("sensor:") &&
            sensorState.get(edge.from) !== "contact_recent";
          return (
            <path
              key={edge.from + ">" + edge.to}
              d={`M${x1},${y1} C${mid},${y1} ${mid},${y2} ${x2},${y2}`}
              className={
                "topo-edge" +
                (on ? " on" : active ? " dim" : "") +
                (uncertain ? " uncertain" : "")
              }
            />
          );
        })}
        {all.map((node) => {
          const p = at.get(node.key);
          if (!p) return null;
          const dim = active && !linked.has(node.key);
          const digits = String(node.alerts).length;
          return (
            <g
              key={node.key}
              transform={`translate(${p.x} ${p.y})`}
              role="button"
              tabIndex={0}
              aria-describedby={"d-" + node.key}
              className={
                `topo-node kind-${node.kind} state-${node.state}` +
                (node.alerts > 0 ? " has-alerts" : "") +
                (dim ? " dim" : "")
              }
              onClick={() => node.id && open(openKind(node), node.id)}
              onKeyDown={(event) => press(event, node)}
              onMouseEnter={() => setActive(node.key)}
              onMouseLeave={() => setActive(undefined)}
              onFocus={() => setActive(node.key)}
              onBlur={() => setActive(undefined)}
            >
              <desc id={"d-" + node.key}>
                {describe(node)} Opens its detail.
              </desc>
              <rect
                className="topo-box"
                width={NODE_W}
                height={NODE_H}
                rx="14"
              />
              {node.state === "telemetry_gap" && (
                <rect
                  className="topo-hatch"
                  width={NODE_W}
                  height={NODE_H}
                  rx="14"
                />
              )}
              <text className="topo-label" x="16" y="24">
                {clip(node.label, 23)}
              </text>
              <text className="topo-sub" x="16" y="43">
                {clip(node.stateLabel + " · " + node.detail, 30)}
              </text>
              {node.alerts > 0 && (
                <g
                  transform={`translate(${NODE_W - 8} 6)`}
                  className="topo-badge"
                >
                  <rect
                    x={-(digits * 8 + 10)}
                    y="-6"
                    width={digits * 8 + 16}
                    height="22"
                    rx="11"
                  />
                  <text x={-(digits * 4 + 2)} y="9.5" textAnchor="middle">
                    {node.alerts}
                  </text>
                </g>
              )}
            </g>
          );
        })}
      </svg>
    </div>
  );
}

function ListView({
  topology,
  open,
}: {
  topology: TopologyModel;
  open: Opener;
}) {
  const groups = [
    { title: "Sensors", icon: Radar01Icon, nodes: topology.sensors },
    { title: "Capture segments", icon: Layers01Icon, nodes: topology.segments },
    { title: "Devices", icon: ComputerIcon, nodes: topology.devices },
  ];
  const names = new Map(
    [...topology.sensors, ...topology.segments, ...topology.devices].map(
      (item) => [item.key, item.label],
    ),
  );
  const linksOf = (node: TopologyNode) =>
    topology.edges
      .filter((edge) => edge.from === node.key || edge.to === node.key)
      .map((edge) => names.get(edge.from === node.key ? edge.to : edge.from))
      .filter(Boolean)
      .join(", ");
  return (
    <div className="topo-lists">
      {groups.map((group) => (
        <section className="topo-group" key={group.title}>
          <h2>
            <Icon icon={group.icon} size={22} strokeWidth={2} />
            {group.title}
            <span className="pill neutral">{group.nodes.length}</span>
          </h2>
          {group.nodes.length === 0 ? (
            <p className="muted">None reported in this view.</p>
          ) : (
            <ul>
              {group.nodes.map((node) => (
                <li key={node.key}>
                  <button
                    type="button"
                    className={"topo-row state-" + node.state}
                    onClick={() => node.id && open(openKind(node), node.id)}
                  >
                    <span className="topo-row-main">
                      <strong>{node.label}</strong>
                      <span className="small muted">
                        {node.stateLabel} · {node.detail}
                      </span>
                      {linksOf(node) && (
                        <span className="small muted">
                          Linked: {linksOf(node)}
                        </span>
                      )}
                    </span>
                    <span
                      className={
                        "pill " + (node.alerts > 0 ? "warning" : "neutral")
                      }
                    >
                      {alertsLabel(node.alerts)}
                    </span>
                    <span className="sr-only">Open detail</span>
                  </button>
                </li>
              ))}
            </ul>
          )}
        </section>
      ))}
    </div>
  );
}

function Legend() {
  return (
    <section className="panel topo-legend" aria-label="Legend">
      <h2>Legend</h2>
      <ul>
        <li>
          <span className="swatch recent" aria-hidden="true" />
          <span>
            Sensor with a recent heartbeat. Contact only: capture coverage is
            unverified.
          </span>
        </li>
        <li>
          <span className="swatch gap" aria-hidden="true" />
          <span>
            Telemetry gap: no recent heartbeat. Missing contact is a visibility
            question, not a finding about any device.
          </span>
        </li>
        <li>
          <span className="swatch unknown" aria-hidden="true" />
          <span>
            Contact unknown or credential revoked: nothing is reported.
          </span>
        </li>
        <li>
          <span className="swatch badge" aria-hidden="true">
            3
          </span>
          <span>
            Retained alerts attributed to that node. Investigative signals, not
            confirmed compromise.
          </span>
        </li>
        <li>
          <span className="swatch edge" aria-hidden="true" />
          <span>
            Sensor captures a segment; segment holds a statically mapped device.
            Dashed: contact not confirmed.
          </span>
        </li>
      </ul>
    </section>
  );
}

export function Topology({ open }: { open: Opener }) {
  const query = useTopologyData();
  const [view, setView] = useState<"map" | "list">(() =>
    typeof window !== "undefined" &&
    window.matchMedia("(max-width: 760px)").matches
      ? "list"
      : "map",
  );
  const data = query.data;
  const topology = useMemo(() => {
    if (!data) return undefined;
    return buildTopology({
      sensors: items(data.sensors),
      segments: items(data.segments),
      devices: items(data.devices),
      mappings: items(data.mappings),
      counts: countAlerts(items(data.alerts)),
    });
  }, [data]);
  const notes: string[] = [];
  if (data) {
    const names = {
      sensors: "Sensors",
      segments: "Capture segments",
      devices: "Devices",
      mappings: "Device mappings",
      alerts: "Alerts",
    } as const;
    for (const key of Object.keys(names) as (keyof typeof names)[]) {
      const section = data[key];
      if (section.status === "withheld")
        notes.push(`${names[key]} are not available to your role.`);
      else if (section.status === "failed")
        notes.push(`${names[key]} could not be read. Not reported.`);
      else if (section.truncated)
        notes.push(
          `Only the first ${section.items.length} ${names[key].toLowerCase()} were read; more exist.`,
        );
    }
  }
  const empty =
    topology &&
    !topology.sensors.length &&
    !topology.segments.length &&
    !topology.devices.length;
  return (
    <>
      <PageHeading
        eyebrow="Capture context"
        title="Topology"
        actions={
          <>
            <div className="segmented" role="group" aria-label="Topology view">
              <button
                type="button"
                aria-pressed={view === "map"}
                onClick={() => setView("map")}
              >
                <Icon icon={HierarchySquare01Icon} size={18} strokeWidth={2} />
                Map
              </button>
              <button
                type="button"
                aria-pressed={view === "list"}
                onClick={() => setView("list")}
              >
                <Icon icon={Menu01Icon} size={18} strokeWidth={2} />
                List
              </button>
            </div>
            <RefreshButton
              busy={query.isFetching}
              refresh={() => void query.refetch()}
            />
          </>
        }
      >
        Sensors, the capture segments they watch and the devices mapped to those
        segments, with retained alert counts. A configuration map, not a
        measurement of live traffic.
      </PageHeading>
      {query.isError ? (
        <ErrorPanel error={query.error} retry={() => void query.refetch()} />
      ) : !topology ? (
        <Loading text="Reading sensors, segments, devices and alerts…" />
      ) : empty ? (
        <EmptyState
          icon={HierarchySquare01Icon}
          title="Nothing to map yet"
          action={{ label: "Refresh", run: () => void query.refetch() }}
        >
          No sensors, capture segments or devices are visible to this role.
          Register a capture segment and a sensor first. An empty map is not
          evidence of a quiet network.
        </EmptyState>
      ) : (
        <>
          {notes.length > 0 && (
            <div className="form-notice" role="status">
              {notes.map((note) => (
                <p key={note}>{note}</p>
              ))}
            </div>
          )}
          <div className="topo-layout">
            <section className="panel topo-stage" aria-label="Topology">
              {view === "map" ? (
                <MapView topology={topology} open={open} />
              ) : (
                <ListView topology={topology} open={open} />
              )}
            </section>
            <Legend />
          </div>
        </>
      )}
    </>
  );
}
