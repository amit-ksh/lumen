# Checkpoint109: Human review of investigation assistance

Status: local human workflow and pinned build/static gates verified.
Depends on [checkpoint108](108-assistance-api.md) and
[ADR-0044](adr/ADR-0044-assistance-authorization-phases.md). Implements local MG-074
under FR-021 and NFR-003/004/005/006. Full retained application and enabled external
provider/release acceptance remain separate requirements.

## Scope and implementation

Read AGENTS, implementation state, roadmap, PRODUCT/DESIGN/UI specification,
privacy/AI controls, active reference, SessionController, IncidentRecord,
WorkflowDialog/intent/note renderer, typed contract and client/native fixtures.
Reuse house controls, authentication and write paths. No migrations, dependency
versions or credentials change.

The typed request helper captures actor/tenant/role/epoch and selected case version.
It checks identity, digest agreement, local references/parent alerts, mode/model
labels and nonempty text. Cancellation or changed authority/selection cannot
publish a candidate. Browser agreement is not cryptographic evidence proof.
The bodyless POST submits no evidence or provider settings.

The light36px Hugeicons panel prepares on explicit click. It handles loading,
cancel, discard, unavailable and stale versions. Escaped sections distinguish
original facts, hypotheses, limitations and read-only checks. Citation review
reuses read-only AlertRecord inside the panel, preserving the same snapshot and
draft without extra preparation/budget consumption. Conflicts offer explicit
investigation refresh, then explicit preparation. There are no automatic writes.

Review transfers the complete draft into the original versioned note dialog.
Assisted plain text and Markdown require immutable normalized-source/preview
review before explicit save. Ordinary human notes retain existing behavior.
Over4,000-character drafts remain intact for human editing. Existing operation
receipts, unknown outcomes and retries remain. Plain preview preserves line
breaks. No new write endpoint, storage/clipboard, clinical action or provider use.

The active HTML reference includes a labelled static assistance preview. Its
NoteEditIcon symbol is generated from the installed package using existing
materialization logic. It is a preview, not a live API client.

## Actual verification and retained failures

- Initial two helper cases fail for the missing feature, then pass. Expanded23
  produce21 passes/two real gaps: mutable selection and blank model identity.
  Central fixes then pass all23 and all337 client cases.
- An optional note-format type error is fixed with the API's existing plain_text
  default, without a cast or weakened contract.
- After Docker recovery the first three real journeys pass desktop/mobile:
  six cases101.34s driver, zero retries, owned cleanup. They verify human edit/
  review before one note save, unchanged state before consent, complete4001-
  character editing and cancellation of a late actual response.
- Broader analyst regressions plus those journeys pass56 desktop/mobile cases,
  278.33s driver, zero retries and owned cleanup. This precedes the review fixes;
  do not present it as a final60-case execution.
- One fresh whole-UI source review finds0 Critical,1 Important and2 Minor issues.
  Actual end-user reproduction fails three desktop journeys: citation navigation
  loses the draft, plain preview collapses lines, stale retry lacks refresh.
  One fix pass retains the existing alert in place, shares literal note CSS and
  offers explicit parent refresh. Retain all observed failures.
- Scoped confirmation passes10 desktop/mobile journeys66.38s driver/48.3s browser,
  zero retries and owned cleanup, including citation retention and stale refresh.
  Prepared/edit/review journeys run existing Axe/focus/overflow checks. Desktop/
  mobile prepared/review screenshots are inspected: light surfaces, wrapping and
  literal preview confirmed.
- First production prebuild rejects a missing mockup icon symbol. Generate it
  from the installed package; next build passes30.97s. Nested Node22 warning
  reveals Windows PATH casing collision. Do not use that result as pinned-runtime
  acceptance. Normalize the runtime-only PATH, verify nested Node24.22.2 and rerun
  scoped browser/static/build gates. Final receipts are recorded before commit.
- Fresh unchanged hash-pinned Python/web advisory audits find no known
  vulnerabilities6.02s/1.08s. No detector, timeout, test or permission is weakened.

## Review executor rulings and wrong-call costs

One fresh source review, one defect fix pass and scoped confirmation. No recursive
review cycle. Runtime pin verification follows an observed environment discrepancy.

| Concern | Executor ruling | Cost if wrong |
|---|---|---|
| Citation navigation unmounts draft | Reuse read-only AlertRecord in place; linked-case test confirms one preparation. | Lost context and exhausted preparation budget. |
| Plain preview collapses lines | Share existing literal note-body CSS and assert exact visible edited text. | Approving a different presentation. |
| Stale retry repeats old selection | Explicit parent refresh then explicit preparation. | Repeated failure consumes budget. |
| Automatic note/status changes | Keep ordinary explicit operation/receipt save only. | Unauthorized mutation. |
| Assisted plain-text consent | Require source/preview review as for assisted Markdown. | Unreviewed generated note saved. |
| Duplicate/cancel/late replies | Keep immediate request identity, abort and unmount fences. | Stale output after cancellation/navigation. |
| Current authority | Preserve epoch/actor/tenant/role and session guards. | Old or cross-session output. |
| Case/version mismatch | Validate exact kind/id/version before display/transfer. | Wrong or outdated case draft. |
| Concurrent change after editor opens | Retain server expected-version enforcement/recovery. | Overwritten or falsely accepted stale write. |
| Unknown save outcome | Preserve original receipt and retry identity. | Duplicate note or misleading success. |
| Normalization/long drafts | Retain full source, normalize/count, require human editing. | Silent truncation or invalid source. |
| XSS/navigation | Escaped text and typed known local references only. | Script execution or untrusted destination. |
| Digest interpretation | Claim agreement; backend validates actual evidence. | Shape mistaken for authority. |
| Keyboard/focus | Reuse dialog controls, focus headings and return target. | Inaccessible review or lost context. |
| Limits/confidence | Retain bounded envelope and distinct uncertainty labels. | Resource pressure or overstated conclusions. |
| Provider/clinical boundary | No default provider or control actions. | Unapproved disclosure/unsafe advice. |
| Static preview | Label reference-only behavior; generate real icon symbols. | False functionality or broken reference. |

## Final checkpoint qualification

Pinned nested Node24.22.2 is verified. Final scoped desktop/mobile browser10 passes
70.11s driver, zero retries, owned cleanup; typing3.59s, lint8.81s, all337 clients
5.33s, formatting6.48s,78/69 contract drift10.05s and production build18.59s pass.
Toolchain doctor10 checks pass1.74s; separate service readiness is recorded in the
final receipt. Final Python996/static evidence is checkpoint109-final-python.json.
Fresh Python/web audits are zero findings. All frozen non-document source inputs
match checkpoint109-final-source.json. Final link/inventory/private/stash/secret
and staging checks are recorded in checkpoint109-handoff.json and checkpoint109-
final-preservation.json. No live provider, production deployment or whole-release
acceptance is claimed. Local completed checkpoint code is committed after those
checks; identify the concrete commit with Git rather than a guessed future hash.

## Remaining scope and next issues

MG-075 must reconcile browser/provider deadlines and complete intended-use, tier,
model, region, retention, disclosure, credential and enablement review before any
external request. MG-084 separate-chat code needs integration and actual approved
local receiver qualification. MG-099 load/availability, MG-107 Zeek, MG-109 image
security, fresh complete native/browser/release and independent/customer gates
remain. Finite local evidence cannot guarantee zero errors.
