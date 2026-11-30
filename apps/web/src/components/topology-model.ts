/**
 * Pure model for the topology map. Everything here is derived from API
 * records; nothing is invented. Alert counts are attributions, not totals.
 */
import type { Outputs } from "../lib/api/client.ts";

export type Sensor = Outputs["sensors_api_v1_sensors_get"]["items"][number];
export type Segment =
  Outputs["segments_api_v1_capture_segments_get"]["items"][number];
export type DeviceItem = Outputs["devices_api_v1_devices_get"]["items"][number];
export type Mapping =
  Outputs["mappings_api_v1_device_mappings_get"]["items"][number];
export type AlertItem = Outputs["alerts_api_v1_alerts_get"]["items"][number];
export type Device = Extract<DeviceItem, { name: string }>;

export type NodeKind = "sensor" | "segment" | "device" | "unmapped";
export type NodeState =
  | "contact_recent"
  | "telemetry_gap"
  | "contact_unknown"
  | "credential_revoked"
  | "plain";

export type TopologyNode = {
  key: string;
  kind: NodeKind;
  id: string | null;
  label: string;
  detail: string;
  alerts: number;
  state: NodeState;
  stateLabel: string;
};
export type TopologyEdge = { from: string; to: string };
export type Topology = {
  sensors: TopologyNode[];
  segments: TopologyNode[];
  devices: TopologyNode[];
  edges: TopologyEdge[];
};

export function isDevice(item: DeviceItem): item is Device {
  return "name" in item;
}

export function sensorState(sensor: Sensor): {
  state: NodeState;
  label: string;
} {
  if (sensor.credential_status === "revoked")
    return { state: "credential_revoked", label: "Credential revoked" };
  if (sensor.health.state === "recent")
    return { state: "contact_recent", label: "Recent contact" };
  if (sensor.health.state === "stale")
    return { state: "telemetry_gap", label: "Telemetry gap" };
  return { state: "contact_unknown", label: "Contact unknown" };
}

export type Counts = {
  device: Map<string, number>;
  sensor: Map<string, number>;
  segment: Map<string, number>;
};
export function countAlerts(alerts: AlertItem[]): Counts {
  const counts: Counts = {
    device: new Map(),
    sensor: new Map(),
    segment: new Map(),
  };
  const bump = (map: Map<string, number>, key: string | null | undefined) => {
    if (key) map.set(key, (map.get(key) ?? 0) + 1);
  };
  for (const alert of alerts) {
    if (alert.kind === "network") bump(counts.device, alert.device_id);
    else if (alert.kind === "signal") {
      bump(counts.device, alert.device_id);
      if (!alert.device_id) bump(counts.segment, alert.capture_segment_id);
    } else if (alert.kind === "sensor") {
      bump(counts.sensor, alert.episode.sensor_id);
    }
  }
  return counts;
}

export function buildTopology(input: {
  sensors: Sensor[];
  segments: Segment[];
  devices: Device[];
  mappings: Mapping[];
  counts: Counts;
}): Topology {
  const { counts } = input;
  const segments: TopologyNode[] = input.segments.map((segment) => ({
    key: "segment:" + segment.id,
    kind: "segment",
    id: segment.id,
    label: segment.name,
    detail: segment.capture_scope,
    alerts: counts.segment.get(segment.id) ?? 0,
    state: "plain",
    stateLabel: segment.archived_at ? "Archived" : "Capture segment",
  }));
  const known = new Set(input.segments.map((segment) => segment.id));
  const edges: TopologyEdge[] = [];
  const sensors: TopologyNode[] = input.sensors.map((sensor) => {
    const { state, label } = sensorState(sensor);
    if (known.has(sensor.capture_segment_id))
      edges.push({
        from: "sensor:" + sensor.id,
        to: "segment:" + sensor.capture_segment_id,
      });
    return {
      key: "sensor:" + sensor.id,
      kind: "sensor",
      id: sensor.id,
      label: sensor.name,
      detail: sensor.capture_mode.replace("_", " "),
      alerts: counts.sensor.get(sensor.id) ?? 0,
      state,
      stateLabel: label,
    };
  });
  const mapped = new Set<string>();
  const seen = new Set<string>();
  for (const mapping of input.mappings) {
    if (!known.has(mapping.capture_segment_id)) continue;
    const key = mapping.capture_segment_id + ":" + mapping.device_id;
    if (seen.has(key)) continue;
    seen.add(key);
    mapped.add(mapping.device_id);
    edges.push({
      from: "segment:" + mapping.capture_segment_id,
      to: "device:" + mapping.device_id,
    });
  }
  const devices: TopologyNode[] = input.devices.map((device) => ({
    key: "device:" + device.id,
    kind: mapped.has(device.id) ? "device" : "unmapped",
    id: device.id,
    label: device.name,
    detail: device.asset_tag,
    alerts: counts.device.get(device.id) ?? 0,
    state: "plain",
    stateLabel: mapped.has(device.id)
      ? "Registered device"
      : "No static mapping",
  }));
  return { sensors, segments, devices, edges };
}
