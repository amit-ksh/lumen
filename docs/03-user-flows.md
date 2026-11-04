# 03 — User Flows

## A. Local demo bootstrap

1. Developer starts PostgreSQL and supporting services.
2. API runs migrations and seeds one demo tenant, three fictional devices, one sensor, baselines and demo users.
3. Zeek processes a synthetic PCAP or controlled lab capture.
4. Forwarder validates JSONL and authenticates to the API.
5. API normalizes, resolves identity, persists idempotently and evaluates deterministic rules.
6. Dashboard shows sensor heartbeat, observed events and alerts.

## B. Review an alert

1. Analyst opens Alerts and selects an alert.
2. UI shows rule, severity, source events, endpoints, protocol/port, identity method/confidence, sensor and visibility note.
3. Analyst opens related Incident timeline.
4. Analyst adds a note and changes status to `under_review` or `resolved`.
5. API authorizes the action, records audit event and preserves history.

## C. Approve a baseline peer

1. Admin inspects a peer observed on a demo device.
2. Admin verifies it is expected in the synthetic lab.
3. Admin adds allowed peer/service with rationale and scope.
4. Future matching connections no longer trigger that rule.
5. Existing alerts remain historical; baseline edits do not rewrite history or silently close incidents.

## D. Sensor health gap

1. Heartbeat stops beyond the configured threshold.
2. API marks sensor `stale` and creates/updates a telemetry-gap alert.
3. UI states that visibility may be incomplete and no conclusion about device security follows from missing telemetry.
4. On recovery, record recovery time; preserve the prior alert and audit trail.

## E. Optional AI investigation

1. Analyst requests an explanation for an alert/incident.
2. Backend assembles a bounded evidence bundle.
3. Backend minimizes/pseudonymizes unneeded identifiers.
4. Provider adapter receives only that evidence and fixed policy.
5. Response is schema-validated; facts must map to evidence IDs.
6. UI labels it AI-generated/unverified.
7. Analyst chooses whether to copy/save the draft. AI never changes incident state.

## Error/edge flows

- Invalid Zeek record: quarantine to bounded dead-letter record; worker continues.
- Duplicate event: idempotent acknowledgement; no duplicate alert.
- Unknown device: retain as unresolved; do not guess.
- Clock skew: preserve source and receive times; flag quality; do not silently rewrite order.
- Expired sensor token: reject and require rotation.
- AI provider unavailable: core detection continues.
- Empty capture: show no observed events and a visibility warning, not “all devices safe”.
