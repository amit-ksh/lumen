# ADR-0030: Actual monitoring summary and observed relationships

- Status: Accepted; implemented with local evidence in checkpoint 52
- Date: 2026-11-06
- Issues: MG-050/051/053/054/057/094; FR-001/008/015/017/019; NFR-002/003/004/006
- Extends: ADR-0007/0009/0011/0017/0027/0028/0029

Complete the read dependencies for the retained analyst screens before wiring
their UI. Add authenticated all-role selected dashboard aggregates, historical
observed-peer summaries and actual reverse alert→incident membership. These are
existing synthetic operational metadata, not new collection, L7 analysis,
capture, device-side telemetry, clinical interpretation or provider egress.

Dashboard summary describes retained tenant records at one server read reference
time. Keep inventory/archive, sensor contact, alert severity, incident kind/human
status, event identity and source/receive clocks separate. Use canonical bounded
decimal-string int64 counts. Null is unrecorded; failures are unavailable rather
than invented zeroes. Receipt contact health must match the existing SensorView,
including never-seen grace, strictly greater-than-180-second overdue, future
clock and current-credential-created-after-now uncertainty. Credential status,
capture declarations, device availability and measured coverage are distinct.
Capture coverage remains explicitly unverified.

Observed peers group original frozen event attribution by capture segment and
responder IP/port/transport. Expose counts, source/receive ranges, original
identity-confidence counts and clock-skew counts, not raw counters/history/input,
credentials or arbitrary DB JSON. Use source time filters and owned parent/
segment checks; archive/remapping does not rewrite earlier attribution. Service
remains unobserved under the existing strict metadata profile. Group ordering
uses real endpoint keys and a dedicated typed cursor payload, without fabricated
IDs/timestamps. Factor bounded signing/verification while preserving all existing
Position bytes and decode behavior; bind every cursor to current tenant/actor/
purpose/owned parent/filters. Live pages are not a repeatable snapshot.

Reverse alert membership requires an owned typed alert and real automatic or
manual FK links. Do not infer relationships by scanning filtered incident pages.
Reuse IncidentPage and typed created-time/kind/UUID paging. Existing network
alert uniqueness and sensor episode uniqueness support automatic lookup. Add an
additive manual-link reverse index; preserve all workflow and original rows.
Measure grouped-query plans before adding redundant indexes or materialization.

Add strict optional origin/responder port filters to normalized event reads for
exact endpoint drilldown. Preserve the prior events-v1 filter context whenever
new ports are absent; bind supplied ports, including zero. Existing endpoint DTOs,
raw-event analyst/admin authority and every other prior operation remain intact.
Regenerate all static/runtime contracts and test legacy contexts directly.

Enforce current session and explicit tenant predicates on every branch, closed/
duplicate queries, bounded pages and output, existing selected-read budgets and
three-second SQL deadlines. Page limits do not bound aggregate scan cost; record
actual capacity evidence and fail safely on timeout. No GET mutates domain facts.
No local count, summary or UI scaffold completes performance/release acceptance.

Acceptance: actual PostgreSQL empty/prior index upgrade and row preservation;
all roles/auth/tenant/missing parent negatives; exact aggregate partitions and
empty/unknown clocks; parity with sensor receipt-health boundaries/rotation;
historical/archived/multi-segment/IPv4/IPv6 observed groups and real reverse links;
equal typed UUIDs and cursor/filter/actor/parent tampering; legacy exact bytes/
contexts; safe query/timeout/budget handling and measured plans; every browser
operation's real wire samples, client/static/full/API/DB/browser/build/audits and
native evidence, docs/traceability and checkpoint commit. Full light Hugeicons
UI and all retained scenario/operations/release/P1/P2 work remain required.
