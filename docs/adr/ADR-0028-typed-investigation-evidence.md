# ADR-0028: Typed network and sensor investigation evidence

- Status: Accepted; read dependency verified in [checkpoint 50](../50-typed-investigation-read-api.md); full human/manual workflow remains required
- Date: 2026-11-05
- Issues: MG-053/054/094; FR-013/014/015/019; NFR-003/004/006
- Extends: ADR-0007/0009/0017/0026/0027

Implement seven bounded read operations: unified alert/incident lists, typed
details, alert evidence, NET-003 positive snapshots and incident membership.
All current browser roles may read these approved investigative projections.
Full normalized-event detail remains analyst/admin only. Never return its DTO,
raw input, counters/history, credential/hash/lease fields or arbitrary rule JSON
through viewer evidence. Return original rule/version/digest and original
mapping/baseline/source references with separate time and confidence fields.

Network and sensor IDs are separate namespaces. Details/nested requests require
`kind=network|sensor`; every returned item carries its kind. Never infer kind by
trying tables in order. Lists merge at most two bounded indexed branch pages
ordered by immutable `(created_at, kind, id)` descending. The cursor includes
kind and binds tenant, actor, purpose, parent and canonical filters. Existing
event cursors remain compatible. This is live browsing, not a frozen snapshot.

NET evidence is an explicit selected-fact allowlist linked to positive stored
evaluations, not a new metadata export. NET-003 snapshots preserve original
count and exactly five distinct stored witnesses, with their source clock,
anchor and historical policy refs. Do not recompute history using today's
policy. Missing required evidence/count/membership returns safe unavailable,
not empty proof. Non-NET-003 snapshot requests explicitly report inapplicability.
SYS evidence exposes server enrollment/receipt/sequence/threshold/recovery facts
and declared capture scope; no invented device identity or source event clock.
Encode heartbeat int64 sequences as decimal strings. Recovery and human incident
disposition remain separate; reads do not change severity/status/assignment.

Apply tenant predicates to every owned lookup/join, closed validated filters,
duplicate-query rejection, max 100 items, hash-only read budgets and transaction-
local three-second SQL deadlines. Add only missing browsing/snapshot indexes
through an additive reversible migration. Protect current records and reviewed
source fixtures. Authentication, current role and parent scope are rechecked on
every page; cursor/UUID knowledge is not authority.

Acceptance requires real PostgreSQL role/tenant/typed-ID collision, missing and
foreign parent, precision/time/filter/cursor/tie/limit/rate/session, positive
network/SYS/NET-003 history and evidence-corruption cases; empty/prior upgrades
and model drift; exhaustive real browser-wire validation and generated client
checks; existing regression/browser/build/security gates and native row
preservation/API proof. Document actual results before committing.

Manual create/attach, notes/history/status/reopen/assignment remain required
next under MG-054/094. Choose an additive typed manual-investigation model with
real composite FKs and immutable mutation receipts/history before that coding;
do not weaken automatic group constraints or attach unconstrained IDs. This
read dependency does not complete a sprint, the full UI, AI, release or any
retained feature. AI stays off with no OpenAI credential access or new egress.
