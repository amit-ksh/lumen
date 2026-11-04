# 04 — Architecture

## 1. Overview

Use a modular monolith for the API and a small set of runnable processes. The system is passive and agentless.

```text
Synthetic simulator / optional QNX lab host
                  |
       isolated lab network or PCAP
                  |
        Zeek (conn.log JSONL)
                  |
    sensor-forwarder / replay worker
                  | authenticated batch API
                  v
        FastAPI ingestion boundary
                  |
       validate -> normalize -> dedupe
                  |
    server-side device identity mapping
                  |
       PostgreSQL canonical event store
                  |
      deterministic rule evaluation
                  |
          alerts / incidents
                  |
    Next.js analyst/admin dashboard
                  |
     optional bounded AI evidence summary
```

## 2. Trust boundaries

1. **Observed network:** untrusted metadata. Remote IP/hostname is not proof of physical identity.
2. **Sensor/forwarder:** semi-trusted collector. Authenticate it, validate every record, bound batches; derive sensor identity from credential.
3. **API:** primary validation and authorization boundary.
4. **Database:** canonical events, tokens hashes, users, incidents and audit; only service role may access.
5. **Browser:** untrusted client; authorization stays server-side.
6. **External AI provider:** separate egress boundary; disabled by default, receives only synthetic/minimized evidence after explicit configuration.

## 3. Components

### Web (`apps/web`)

Next.js App Router + TypeScript; pages: Overview, Devices, Device detail, Sensors, Alerts, Incidents, Baselines, Audit, Settings. Use TanStack Query for server state and a typed API client. No direct DB or Zeek access.

### API (`apps/api`)

Modules: `auth`, `tenancy`, `inventory`, `sensors`, `ingestion`, `normalization`, `baselines`, `detections`, `alerts`, `incidents`, `audit`, optional `investigation_ai`, `health`. Keep business logic out of route handlers and avoid circular dependencies.

### Sensor forwarder (`apps/sensor-forwarder`)

Reads Zeek JSONL; tracks file identity and byte offset; validates records; sends bounded batches with per-sensor credential; retries transient failures with backoff; uses idempotency for safe restart; writes bounded/redacted dead-letter records. It does not read/forward packet payloads or raw PCAPs.

### Zeek (`infra/zeek`)

Pin a verified Zeek release. Enable JSON `conn.log` for MVP. Keep `dns.log` disabled until privacy review. Configure log rotation. Replay synthetic PCAPs for local demos; live capture requires Linux and a documented isolated capture point.

### Simulator (`apps/simulator`)

Generates fictional benign network behaviours and deterministic scenarios. Not a clinical device emulator; no clinical or safety behaviour.

## 4. Data flow

1. Zeek emits JSONL connection record with `uid`, timestamp, endpoints, protocol, connection state and byte/packet counters.
2. Forwarder reads it and authenticates; request body does not select tenant/sensor/device identity.
3. API maps credential to tenant and sensor.
4. API validates, computes fingerprint, idempotently stores.
5. API resolves origin device using configured mapping. Unknown/ambiguous identity remains unresolved.
6. Deterministic rules evaluate baseline and store evidence references.
7. Alerts may be grouped using bounded deterministic conditions.
8. UI queries authorized API endpoints.

## 5. Deployment modes

- **Developer/CI:** PostgreSQL + API + web; Zeek PCAP replay and fixtures.
- **Isolated lab:** Zeek on Linux VM/host on an isolated network; simulator benign traffic; mirror/TAP capture.
- **Future customer:** customer-approved passive sensor at documented capture point, network segmentation, change control, retention and identity reviewed by customer security/IT/biomed.

Do not use host-wide promiscuous capture by default. Do not scan production hospital networks for the demo.

## 6. Architecture qualities

Modular boundaries without premature microservices; idempotent ingestion; repeatable detection; evidence lineage; tenant-scoped authorization from day one; bounded retention/logs/batches; sensor visibility distinct from device state; optional AI isolated from core detection.
