import { randomBytes } from "node:crypto";
import type { components } from "../../apps/web/src/lib/api/generated/schema.d.ts";

export const id = "9f0c2d74-289b-4a47-b175-e4c90cc5b270";
export const login = "login_route_api_v1_auth_login_post";
export const me = "me_api_v1_auth_me_get";
export const rotate = "rotate_route_api_v1_auth_rotate_session_post";
export const logout = "logout_route_api_v1_auth_logout_post";
export const devices = "devices_api_v1_devices_get";

export function session(letter = "a"): components["schemas"]["SessionView"] {
  return {
    user: {
      id,
      tenant_id: id,
      username: "admin",
      display_name: "Fictional admin",
      role: "admin",
      active: true,
      version: 1,
    },
    csrf_token: "v1." + letter.repeat(43),
    expires_at: "2026-11-05T12:00:00.123456Z",
  };
}
export function loginArgs() {
  return {
    body: {
      tenant_slug: "synthetic-lab",
      username: "admin",
      password: randomBytes(24).toString("base64url"),
    },
  };
}
export function json(value: unknown, init: ResponseInit = {}) {
  return new Response(JSON.stringify(value), {
    status: 200,
    ...init,
    headers: { "Content-Type": "application/json", ...init.headers },
  });
}
export function fakeFetch(
  respond: (
    url: string,
    init: RequestInit,
    index: number,
  ) => Response | Promise<Response>,
) {
  const calls: { url: string; init: RequestInit }[] = [];
  const fetcher: typeof fetch = async (input, init = {}) => {
    const url = String(input);
    calls.push({ url, init });
    return respond(url, init, calls.length - 1);
  };
  return { calls, fetcher };
}
export function deferred<T>() {
  let resolve!: (value: T) => void;
  const promise = new Promise<T>((done) => {
    resolve = done;
  });
  return { promise, resolve };
}

export function eventMetadata(): components["schemas"]["EventDetail"] {
  return {
    id,
    observed_at: "2026-11-05T00:00:00.123456Z",
    received_at: "2026-11-05T12:00:00.654321Z",
    snapshot_at: "2026-11-05T12:00:00.654321Z",
    source_type: "fixture",
    clock_basis: "registered_fixture",
    fixture_id: "metadata-v1-normal",
    sensor_id: id,
    capture_segment_id: id,
    source_session_id: id,
    origin_ip: "192.0.2.11",
    responder_ip: "198.51.100.20",
    origin_port: 49152,
    responder_port: 443,
    transport: "tcp",
    connection_state: "SF",
    time_quality: "skew_suspected",
    identity_status: "unknown",
    identity_method: "unresolved",
    identity_confidence: "unknown",
    device_id: null,
    baseline_reason: "identity_unresolved",
    schema_version: 1,
    fingerprint_version: 1,
    source_event_id: "SyntheticC001",
    stable_record_key: "normal-001",
    event_fingerprint: "0".repeat(64),
    mapping_id: null,
    mapping_revision_id: null,
    baseline_id: null,
    baseline_revision_id: null,
    candidate_count_lower_bound: 0,
    candidates_truncated: false,
    candidates: [],
    service: null,
    duration_ms: "0." + "0".repeat(67) + "12345678901234567890123456789",
    origin_bytes: "9223372036854775807",
    response_bytes: null,
    origin_packets: "3",
    response_packets: "3",
    origin_ip_bytes: null,
    response_ip_bytes: null,
    missed_bytes: null,
    history: null,
    local_orig: null,
    local_resp: null,
    ip_proto: 6,
  };
}
