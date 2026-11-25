import { randomBytes } from "node:crypto";
import type { components } from "../../apps/web/src/lib/api/generated/schema.d.ts";

export const id = "9f0c2d74-289b-4a47-b175-e4c90cc5b270";
export const login = "login_route_api_v1_auth_login_post";
export const me = "me_api_v1_auth_me_get";
export const rotate = "rotate_route_api_v1_auth_rotate_session_post";
export const logout = "logout_route_api_v1_auth_logout_post";
export const devices = "devices_api_v1_devices_get";

export function assistanceDraft(): components["schemas"]["Assistance"] {
  // Schema fixture only; the native wire suite validates actual backend values.
  const ref = "case:" + "a".repeat(64);
  const digest = "0".repeat(64);
  return {
    schema_version: 2,
    generation: { state: "disabled", reason: null, ai_analysis: null },
    bundle: {
      schema_version: 1,
      prepared_at: "2026-11-05T12:00:00Z",
      facts_sha256: digest,
      minimized_evidence: {
        data_class: "synthetic_network_metadata",
        interpretation: "investigative_signals_require_human_review",
        case: {
          ref,
          kind: "manual",
          human_status: "open",
          version: 1,
          severity_max: null,
          total_alerts: 0,
          time_basis: "human_record_time",
          created_at: "2026-11-05T12:00:00Z",
          updated_at: "2026-11-05T12:00:00Z",
          alerts_truncated: false,
        },
        alerts: [],
        events: [],
        matches: [],
        windows: [],
        episodes: [],
      },
      local_references: [
        {
          ref,
          resource: "incident",
          record_id: id,
          kind: "manual",
          parent_alert_id: null,
        },
      ],
    },
    analysis: {
      mode: "deterministic",
      reason: "disabled",
      model_version: null,
      facts_sha256: digest,
      observed_facts: [],
      explanations: [],
      hypotheses: [],
      missing_evidence: [
        { text: "No selected rule alerts.", references: [ref] },
      ],
      recommended_checks: [],
      summary: "Local synthetic evidence explanation; cause remains unknown.",
      draft: "Draft for human review and editing. No selected rule alerts.",
    },
  };
}

/** A cached AI summary offered next to the deterministic explanation (ADR-0063). */
export function assistanceWithAiSummary(): components["schemas"]["Assistance"] {
  const value = assistanceDraft();
  value.generation = {
    state: "succeeded",
    reason: null,
    ai_analysis: {
      ...value.analysis,
      mode: "ai_assisted",
      reason: null,
      model_version: "synthetic-model-1",
      summary:
        "AI-generated investigative assistance - verify against source evidence.",
      draft: "Draft for human review and editing. AI-assisted text.",
    },
  };
  return value;
}

export function monitoringSummary(): components["schemas"]["MonitoringSummary"] {
  return {
    scope: "retained_synthetic_metadata",
    coverage_status: "unverified",
    as_of: "2026-11-06T00:00:00.123456Z",
    inventory: { registered: "0", active: "0", archived: "0" },
    sensors: {
      registered: "0",
      recent_contact: "0",
      stale_contact: "0",
      unknown_contact: "0",
      clock_uncertain: "0",
      latest_received_at: null,
    },
    alerts: {
      total: "0",
      network: "0",
      sensor: "0",
      signal: "0",
      low: "0",
      medium: "0",
      latest_created_at: null,
    },
    incidents: {
      total: "0",
      network: "0",
      sensor: "0",
      manual: "0",
      signal: "0",
      open: "0",
      under_review: "0",
      resolved: "0",
      unassigned: "0",
      latest_created_at: null,
    },
    events: {
      retained: "9223372036854775807",
      resolved_identity: "0",
      unknown_identity: "9223372036854775807",
      ambiguous_identity: "0",
      skew_suspected: "0",
      latest_observed_at: "2026-11-05T00:00:00Z",
      latest_received_at: "2026-11-05T12:00:00Z",
    },
  };
}

export function observedPeers(): components["schemas"]["ObservedPeerPage"] {
  return {
    scope: "retained_records",
    device_id: id,
    next_cursor: null,
    items: [
      {
        capture_segment_id: id,
        responder_ip: "2001:db8::20",
        responder_port: 0,
        transport: "udp",
        service: null,
        source_type: "fixture",
        clock_basis: "registered_fixture",
        event_count: "2",
        identity_confidence_counts: {
          high: "1",
          medium: "1",
          low: "0",
          unknown: "0",
        },
        skew_suspected_count: "2",
        first_observed_at: "2026-11-05T00:00:00Z",
        last_observed_at: "2026-11-05T00:00:00.000001Z",
        first_received_at: "2026-11-05T12:00:00Z",
        last_received_at: "2026-11-05T12:00:01Z",
      },
    ],
  };
}

export function workflowReceipt(): components["schemas"]["ReceiptView"] {
  return {
    operation_id: id,
    kind: "manual",
    incident_id: id,
    action: "created",
    resulting_version: 1,
    recorded_at: "2026-11-06T01:00:00.123456Z",
  };
}

export function networkAlert(): components["schemas"]["NetworkAlertView"] {
  return {
    id,
    kind: "network",
    rule_id: "NET-003",
    rule_version: 1,
    spec_sha256: "a".repeat(64),
    title: "Repeated synthetic connection failures",
    description: "Investigative signal from reviewed synthetic metadata.",
    severity: "medium",
    evidence_confidence: "high",
    identity_confidence: "high",
    time_basis: "source_event_time",
    device_id: id,
    responder_ip: "198.51.100.20",
    responder_port: 443,
    transport: "tcp",
    bucket_at: "2026-11-04T12:00:00Z",
    match_count: 2,
    first_seen_at: "2026-11-04T12:00:00Z",
    last_seen_at: "2026-11-04T12:00:30Z",
    created_at: "2026-11-05T12:00:00Z",
    updated_at: "2026-11-05T12:00:01Z",
  };
}

export function sensorAlert(): components["schemas"]["SensorAlertView"] {
  return {
    id,
    kind: "sensor",
    rule_id: "SYS-001",
    rule_version: 1,
    spec_sha256: "b".repeat(64),
    title: "Sensor visibility gap",
    description: "Heartbeat timing is a visibility gap requiring human review.",
    severity: "low",
    evidence_confidence: "high",
    identity_confidence: "unknown",
    time_basis: "server_time",
    created_at: "2026-11-05T12:03:10Z",
    updated_at: "2026-11-05T12:03:12Z",
    episode: {
      id,
      sensor_id: id,
      capture_segment_id: id,
      capture_mode: "fixture",
      enrolled_at: "2026-11-05T11:00:00Z",
      basis_heartbeat_id: id,
      basis_sequence: "9223372036854775806",
      basis_at: "2026-11-05T12:00:00Z",
      reason: "heartbeat_overdue",
      started_at: "2026-11-05T12:03:00.000001Z",
      detected_at: "2026-11-05T12:03:10Z",
      recovery_heartbeat_id: id,
      recovery_sequence: "9223372036854775807",
      recovery_at: "2026-11-05T12:03:12Z",
      threshold_seconds: 180,
      strictly_greater: true,
    },
  };
}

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
    observed_names: [],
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
