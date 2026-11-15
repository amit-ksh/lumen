# ADR-0039: Safe formatted investigation notes

- Status: Accepted design; implementation acceptance requires observed evidence
- Issues: MG-097; FR-015/016/018/019; NFR-003/004/006/007/012
- Extends: ADR-0029; preserves the full retained roadmap

Add explicit body_format = plain_text | markdown to bounded immutable human notes
for manual, network and sensor investigations. Requests default to plain_text;
reads require the persisted format. Existing source text, author/version/history,
receipt and audit bytes are preserved. Markdown source keeps the same NFC/Unicode,
4,000-scalar and request/SQL/rate/page bounds as plain annotations. No new telemetry,
clinical input, provider egress, media upload or device action is introduced.

Migration0020 adds a non-null bounded format column/check and a plain_text server
default. Existing rows become explicitly plain without interpreting old asterisks,
links or HTML-like text. Empty/prior upgrade and model drift must pass. Downgrade
refuses any Markdown row rather than silently changing its interpretation; an
all-plain rollback preserves original bytes/history. Never rewrite old notes or
reclassify them based on their content.

Keep the exact preexisting canonical operation digest for plain_text, whether its
format is omitted or explicitly supplied. Include body_format for Markdown so an
identical operation cannot change representation. All other action encodings,
prior-receipt-before-version behavior, tenant/actor/typed-parent FKs, row versions,
current RBAC/CSRF and transactional receipt/note/history/audit writes remain.
Audit records only existing references/field names; no note body or preview.

The markdown marker denotes the safe CommonMark0.31.2 presentation contract in
this ADR. Future changes that reinterpret stored source require a new explicit
format value/ADR and compatibility tests; dependency updates must preserve the
existing format's semantics.

The browser increment uses a maintained CommonMark renderer rather than a custom
parser. Allow semantic paragraphs, emphasis/strong, lists, code, quotes, headings
and breaks. Skip raw HTML; render links as text and omit image/media/resource
loading. Do not install raw-HTML, arbitrary plugin or executable-code handlers.
Preserve plain notes as literal text. Provide keyboard-accessible composition,
preview and explicit human review with immutable original retry intent, current
session fences and safe desktop/mobile light Hugeicons controls. Headings must
not disrupt the surrounding document outline. A formatted note is a human
annotation, never model advice, confirmed compromise or clinical guidance.

Primary design references: [CommonMark0.31.2](https://spec.commonmark.org/0.31.2/)
and the maintained [react-markdown options/security guidance](https://github.com/remarkjs/react-markdown#security).
Backend storage/contract acceptance precedes the formatted UI dependency; it does
not close MG-097 or any full sprint/release/retained tier. No renderer dependency
is needed by the API. The UI dependency must be pinned, scanned and tested when
actually added; these references are design evidence, not installation evidence.

Acceptance: HTTP roundtrip/retry and format-change conflicts for all three kinds;
legacy digest equality and replay; missing/invalid/unknown format and Unicode/body
bounds; tenant/parent/role/session/CSRF negatives; real PostgreSQL constraint,
upgrade/downgrade/rollback/concurrent-version evidence; unchanged receipt/audit
encoding; generated strict contract/wire/client coverage. The UI additionally
requires actual formatting/preview/plain-history, XSS/URL/media no-egress, unknown
outcome/session/focus, keyboard/Axe/overflow and complete application regression.


UI implementation reference: [checkpoint100](../100-safe-formatted-note-ui.md)
pins react-markdown10.1.0 and its locked graph, with explicit plain/Markdown
choice, immutable source review and a shared allowlisted renderer. Link nodes
unwrap to their text; image nodes have no retained children; raw HTML is skipped.
URL transformation returns no usable URL as an additional bound. No plugins are
configured. All source heading levels map to h3 in recorded notes and h4 under
the preview heading, preserving the host outline. Scrollable original-source
boxes have keyboard focus. No browser acceptance is inferred from this design;
actual results/failures remain in the checkpoint and state ledger.


Local UI acceptance: checkpoint100 records all309 client and252 native cases
passing, zero retries, current-source visual/accessibility/security and canonical
Unicode verification. Historical failed runs and unresolved resource qualification
remain recorded. This does not confer production or independent release approval.
