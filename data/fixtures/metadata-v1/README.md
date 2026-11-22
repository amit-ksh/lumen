# Reviewed synthetic metadata scenarios

These fourteen inputs are hand-authored Zeek-shaped L3/L4 metadata, not captures,
native Zeek output, medical-device behavior or clinical simulation. They contain
no packet payload or patient/customer data. The original `normal.jsonl` and its
manifest are preserved byte-for-byte. Packaged copies have identical bytes and
are tested against the closed metadata contract and descriptor/clock pins.

The deterministic regression profile maps `192.0.2.11` with high static identity
to one fictional device in a synthetic segment, approves peer `198.51.100.20` and
global TCP port 443 with an active immutable baseline, and leaves `192.0.2.99`
unmapped. Source time is the registered November 2026 fixture clock. Each source
has stable manifest record keys; retries reuse the source, intentional runs use a
new UUID. Table results assume file-order admission and that explicit profile.

| Input | Records | Expected alert groups / positive matches |
|---|---:|---|
| normal | 1 | None |
| new-peer | 1 | NET-001: 1 / 1 |
| new-port | 1 | NET-002: 1 / 1 |
| unknown-origin | 1 | None; unresolved identity |
| failures | 6 | NET-003: 1 / 2; mixed TCP S0/REJ, 25 seconds |
| window-edges | 6 | NET-003: 1 / 1; count 4 at 60 seconds, 5 one microsecond later |
| failure-ties | 5 | NET-003: 1 / 5; equal source time, reverse key order |
| failure-near-misses | 9 | NET-001: 1 / 1; NET-002: 2 / 2; no NET-003 |
| bucket-boundary | 7 | NET-003: 2 / 3; rolling count spans two grouping buckets |
| peer-edges | 5 | NET-001: 2 / 2; NET-002: 3 / 4; no NET-003; four actual endpoint groups |
| capacity-1000 | 1000 | NET-001: 1 / 100; NET-002: 1 / 100; no NET-003; 800 normal observations |
| capacity-volume-1000 | 1000 | With a separately approved 500-byte limit: NET-001: 1 / 100; NET-002: 1 / 100; NET-004: 1 / 200; no NET-003 |
| baseline-change | 2 | First NET-001:1 /1, second no match after explicit approval at12:00:00.500000Z |

The peer-edges read-boundary case uses IPv4/IPv6 documentation responders,
TCP/UDP, both port limits (0 and 65535), and two distinct records for the same
endpoint. Its five original source times span exactly 400 milliseconds; split
receipt batches retain their separate server times. It exercises SCN-002/003/007/008
and MG-050/051/053 reads without expanding collection. With the profile above,
the two unapproved peers and three disallowed port/transport groups match as
listed; SF/UDP records never count toward NET-003. This is fixture metadata only.

The near-miss fixture separates four same-tuple failures from an SF connection,
UDP observation, different peer, different port and unknown origin. A connection
to unapproved UDP/443 also matches NET-002 independently of the TCP/8443 match.
A connection
state is an observed rule input, not a finding about intent. No service is inferred
from a port. The ordinary seed scopes services to its approved peer; using that
different profile can make a new peer also match NET-002. The independent
predicates and exact historical baseline must be shown with each result.

NET-003 eligibility is fixed at acceptance, independently of worker order.
Permutations within the 30-second lateness allowance converge; older excluded
records remain stored with explicit reasons. Equal timestamps are counted; ASCII
keys order the five witness samples. Positive snapshots are retained when an
eligible late record raises a prior near miss or count. Different source clock
domains have independent rolling counters; related positive anchors retain the
existing source-independent alert/incident grouping key.

These fixtures support SCN-001/002/003/004/006/007/008 and boundary regressions.
Complete SYS-001 SCN-005, SCN-009/010 workflow and full native/live/capacity/release
acceptance remain required. Use the reviewed forwarder fixture selector; no
arbitrary file, interface, packet generation or external network is required.

The capacity input has100 ten-record cycles: eight approved peer/TCP443 SF
observations, one unapproved reserved peer/TCP443 and one approved peer/TCP8443.
Each stable key, UID, source port and10ms source time is explicit. The source
spans9.99 seconds in the same grouping bucket. All byte counters/durations are
zero and no application service is claimed. Under the global TCP443 profile,
two independent positive groups retain two tuple-scoped incidents; all1000 records receive
three rule evaluations. This is a reviewed synthetic benchmark, not native Zeek
output, representative medical traffic, saturation evidence or a production SLA.

The baseline-change fixture is hand-authored metadata at2026-11-05T12:00:00Z
and12:00:01Z, with stable keys baseline-before/after. Both contact reserved peer
198.51.100.21/TCP443. Its combined TCP regression first approves only peer20
and global TCP443, admits the first record, then publishes an ordinary complete
peer20/21 snapshot at12:00:00.500000Z. The second selects the new revision; old
facts/evidence retain their original references. Malformed/oversized local line
quarantine, repaired rotation, duplicate replay and server-time sensor gap/
recovery use this same reviewed source. It is not native Zeek or device behavior.


The `volume` fixture supplies seven recorded-counter boundaries for an explicitly
approved 500-byte connection limit. Expected NET-004 matches are `volume-004`
(sum 501) and `volume-006` (a sum above signed 64-bit range).
Zero, 499 and 500 remain below the trigger. An absent origin counter and an
unmapped origin remain non-applicable. The rule's worker and evidence
implementation are tracked under MG-098 and ADR-0046.

The separate capacity-volume-1000 workload preserves the original capacity source times and endpoint pattern. At the original approved limit of 500, it has 100 equal totals, 100 totals of 501, 100 exact totals of 18446744073709551614, 100 absent origin counters and 600 recorded zero totals. Thus 700 volume outcomes are below/equal, 100 have unavailable counters and 200 match. Each input counter remains within signed 64-bit range. The original workload and every other fixture remain unchanged. The repeated guarded Linux test measures this configured fourth-rule profile separately from the legacy three-rule profile.
