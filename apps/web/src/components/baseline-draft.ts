import type { Inputs, Outputs } from "../lib/api/client.ts";
import { request_publish_api_v1_devices__device_id__baseline_revisions_post as validPublication } from "../lib/api/generated/validators.cjs";

export type Publication =
  Inputs["publish_api_v1_devices__device_id__baseline_revisions_post"];
export type BaselineSnapshot =
  Outputs["detail_api_v1_baselines__baseline_id__revisions__revision_id__get"];
export type PeerDraft = {
  key: string;
  address: string;
  label: string;
  deviceId: string;
};
export type ServiceDraft = {
  key: string;
  peerAddress: string;
  transport: "tcp" | "udp" | "icmp" | "unknown";
  port: string;
  service: string;
};
export type BaselineDraft = {
  state: "active" | "retired";
  owner: string;
  rationale: string;
  start: string;
  end: string;
  peers: PeerDraft[];
  services: ServiceDraft[];
};
export class PolicyValidation extends Error {}

export function initialDraft(
  owner: string,
  source?: BaselineSnapshot,
): BaselineDraft {
  return {
    state: "active",
    owner: source?.owner_user_id ?? owner,
    rationale: "",
    start: "",
    end: source?.effective_until ?? "",
    peers:
      source?.peers.map((peer) => ({
        key: crypto.randomUUID(),
        address: peer.address,
        label: peer.label ?? "",
        deviceId: peer.peer_device_id ?? "",
      })) ?? [],
    services:
      source?.services.map((service) => ({
        key: crypto.randomUUID(),
        peerAddress: service.peer_address ?? "",
        transport: service.transport,
        port: service.port === null ? "" : String(service.port),
        service: service.service ?? "",
      })) ?? [],
  };
}

function readable(raw: string, minimum: number, maximum: number, name: string) {
  const value = raw.trim();
  if (
    !value.isWellFormed() ||
    /[\u0000-\u001F\u007F]/.test(value) ||
    [...value].length < minimum ||
    [...value].length > maximum
  )
    throw new PolicyValidation(
      `${name}: use ${minimum}–${maximum} readable characters.`,
    );
  return value;
}
function utc(raw: string, name: string) {
  const value = raw.trim();
  if (!value) return null;
  if (!/^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d{1,6})?Z$/.test(value))
    throw new PolicyValidation(
      `${name}: use a UTC timestamp, for example 2026-12-01T12:00:00Z.`,
    );
  return value;
}
function timeKey(value: string) {
  const [seconds, fraction = ""] = value.slice(0, -1).split(".");
  return seconds + "." + fraction.padEnd(6, "0");
}

export function buildPublication(
  device: string,
  segment: string,
  version: number,
  draft: BaselineDraft,
): Publication {
  if (version === 0 && draft.state === "retired")
    throw new PolicyValidation("There is no published baseline to retire.");
  const start = utc(draft.start, "Effective start");
  const end = utc(draft.end, "Effective end");
  if (start && end && timeKey(end) <= timeKey(start))
    throw new PolicyValidation("Effective end must be later than the start.");
  if (draft.peers.length > 100 || draft.services.length > 100)
    throw new PolicyValidation(
      "A snapshot permits at most 100 peers and 100 service tuples.",
    );
  const peers =
    draft.state === "retired"
      ? []
      : draft.peers.map((peer) => ({
          address: peer.address.trim(),
          label: readable(peer.label, 0, 100, "Peer label") || null,
          peer_device_id: peer.deviceId || null,
        }));
  if (new Set(peers.map((peer) => peer.address)).size !== peers.length)
    throw new PolicyValidation("Each approved peer address must be unique.");
  const services =
    draft.state === "retired"
      ? []
      : draft.services.map((service) => {
          const scoped = service.peerAddress.trim() || null;
          if (scoped && !peers.some((peer) => peer.address === scoped))
            throw new PolicyValidation(
              "A scoped service must reference a peer still present in this draft.",
            );
          const hasPort =
            service.transport === "tcp" || service.transport === "udp";
          if (
            hasPort &&
            (!/^\d{1,5}$/.test(service.port) || Number(service.port) > 65535)
          )
            throw new PolicyValidation(
              "TCP/UDP needs an explicit port from 0 through 65535.",
            );
          if (!hasPort && service.port !== "")
            throw new PolicyValidation(
              "Protocol-only tuples cannot include a port.",
            );
          return {
            peer_address: scoped,
            transport: service.transport,
            port: hasPort ? Number(service.port) : null,
            service: service.service.trim() || null,
          };
        });
  if (
    new Set(services.map((service) => JSON.stringify(service))).size !==
    services.length
  )
    throw new PolicyValidation("Each complete service tuple must be unique.");
  const result: Publication = {
    path: { device_id: device },
    query: { capture_segment_id: segment },
    body: {
      expected_version: version,
      state: draft.state,
      owner_user_id: draft.owner,
      rationale: readable(draft.rationale, 10, 500, "Approval rationale"),
      effective_from: start,
      effective_until: end,
      peers,
      services,
    },
  };
  if (!validPublication(result))
    throw new PolicyValidation(
      "Check the peer IPs, inventory references, owner, UTC dates and lowercase service labels before review.",
    );
  for (const peer of peers) Object.freeze(peer);
  for (const service of services) Object.freeze(service);
  Object.freeze(peers);
  Object.freeze(services);
  Object.freeze(result.body);
  Object.freeze(result.path);
  Object.freeze(result.query);
  return Object.freeze(result);
}

export function checkPublicationReceipt(
  result: BaselineSnapshot,
  intent: Publication,
  tenant: string,
  baseline: string | null,
  actor: string,
) {
  function address(value: string | null | undefined) {
    if (!value) return null;
    return new URL("http://" + (value.includes(":") ? `[${value}]` : value))
      .hostname;
  }
  function peers(values: Publication["body"]["peers"]) {
    return values
      .map((peer) =>
        JSON.stringify([
          address(peer.address),
          peer.label ?? null,
          peer.peer_device_id ?? null,
        ]),
      )
      .sort()
      .join("\n");
  }
  function services(values: Publication["body"]["services"]) {
    return values
      .map((item) =>
        JSON.stringify([
          address(item.peer_address),
          item.transport,
          item.port ?? null,
          item.service ?? null,
        ]),
      )
      .sort()
      .join("\n");
  }
  try {
    return (
      result.tenant_id === tenant &&
      (baseline === null || result.baseline_id === baseline) &&
      result.version === intent.body.expected_version + 1 &&
      result.state === intent.body.state &&
      result.owner_user_id === intent.body.owner_user_id &&
      result.approved_by_user_id === actor &&
      result.rationale === intent.body.rationale &&
      result.peer_count === intent.body.peers.length &&
      result.service_count === intent.body.services.length &&
      result.peers.length === result.peer_count &&
      result.services.length === result.service_count &&
      peers(result.peers) === peers(intent.body.peers) &&
      services(result.services) === services(intent.body.services) &&
      (intent.body.effective_from == null ||
        timeKey(result.effective_from) ===
          timeKey(intent.body.effective_from)) &&
      (intent.body.effective_until == null
        ? result.effective_until === null
        : result.effective_until !== null &&
          timeKey(result.effective_until) ===
            timeKey(intent.body.effective_until))
    );
  } catch {
    return false;
  }
}
