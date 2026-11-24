import type { Inputs, Outputs } from "../lib/api/client.ts";
import {
  ConfigurationValidation as PolicyValidation,
  readable,
  utc,
  timeKey,
  canonicalAddress,
} from "./configuration-values.ts";
export { PolicyValidation };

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
  connectionByteLimit: string;
  domains: string;
  peers: PeerDraft[];
  services: ServiceDraft[];
};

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
    connectionByteLimit: source?.connection_byte_limit ?? "",
    domains:
      source?.approved_domains?.map((item) => item.suffix).join("\n") ?? "",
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

const domainLabel = "[a-z0-9_](?:[a-z0-9_-]{0,61}[a-z0-9_])?";
const domainShape = new RegExp(`^(?:${domainLabel}\\.)*${domainLabel}$`);
const reservedSuffix =
  /(^|\.)(test|example|invalid)$|(^|\.)(in-addr|ip6)\.arpa$/;

/** Mirrors the server's reserved-label rule; the server remains authoritative. */
export function parseDomains(text: string): string[] {
  const names = text
    .split(/\r?\n/)
    .map((line) => line.trim().toLowerCase().replace(/\.$/, ""))
    .filter(Boolean);
  if (names.length > 100)
    throw new PolicyValidation(
      "A snapshot permits at most 100 approved domains.",
    );
  for (const name of names)
    if (
      name.length > 253 ||
      !domainShape.test(name) ||
      !reservedSuffix.test(name)
    )
      throw new PolicyValidation(
        "Approved domains must be synthetic suffixes ending in .test, .example, .invalid, in-addr.arpa or ip6.arpa.",
      );
  if (new Set(names).size !== names.length)
    throw new PolicyValidation("Each approved domain must be unique.");
  return names;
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
  const connectionByteLimit =
    draft.state === "retired" ? "" : draft.connectionByteLimit;
  if (
    connectionByteLimit !== "" &&
    (connectionByteLimit.trim() !== connectionByteLimit ||
      !/^[1-9][0-9]{0,18}$/.test(connectionByteLimit) ||
      BigInt(connectionByteLimit) > BigInt("9223372036854775807"))
  )
    throw new PolicyValidation(
      "Use a whole byte limit from 1 through 9223372036854775807, or leave blank to disable volume detection.",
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
  const approvedDomains =
    draft.state === "retired" ? [] : parseDomains(draft.domains);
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
      connection_byte_limit: connectionByteLimit || null,
      approved_domains: approvedDomains,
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
  Object.freeze(approvedDomains);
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
  function peers(values: Publication["body"]["peers"]) {
    return values
      .map((peer) =>
        JSON.stringify([
          canonicalAddress(peer.address),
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
          canonicalAddress(item.peer_address),
          item.transport,
          item.port ?? null,
          item.service ?? null,
        ]),
      )
      .sort()
      .join("\n");
  }
  function domains(values: { suffix: string }[] | undefined) {
    return (values ?? [])
      .map((item) => item.suffix)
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
      result.connection_byte_limit === intent.body.connection_byte_limit &&
      result.peer_count === intent.body.peers.length &&
      result.service_count === intent.body.services.length &&
      domains(result.approved_domains) ===
        domains(
          (intent.body.approved_domains ?? []).map((suffix) => ({ suffix })),
        ) &&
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
