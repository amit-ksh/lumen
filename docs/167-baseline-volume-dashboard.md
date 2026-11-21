# Checkpoint 167 - Exact volume approval in the dashboard

[MG-098](22-issue-backlog.md) · [FR-014/018/019 and NFR-003/004/006](02-requirements-and-acceptance.md) · [ADR-0046](adr/ADR-0046-approved-connection-volume.md)

## User workflow

The administrator's existing complete baseline draft includes **Recorded connection byte limit (optional)**. Leave it blank to review disabling volume detection, or enter a canonical whole-byte value from 1 through 9223372036854775807. The field preserves decimal text and compares range with BigInt, without conversion to a JavaScript Number. Invalid over-range pastes remain visible for rejection instead of being silently shortened into a valid limit. The help text names both directional counters, strict threshold comparison and the unavailable-evidence behavior.

The draft copies the latest published revision's exact limit, including a scheduled revision. Every new publication explicitly sends the reviewed string or null. Retirement sends null. The existing scope, owner, rationale, timing, version conflict and human consent controls apply. The review displays the exact byte value or the disabled state.

Acknowledgement validation now binds the returned limit to the reviewed limit. A missing or changed value cannot claim success. The user returns to current-policy review after an uncertain response; the UI sends no automatic retry. Current and historical policy views show the approved limit independently of observed traffic.

The supplied light HTML prototype includes the same optional field, exact range and explicit disabled wording. It remains clearly labelled as a prototype and changes no detector state. Existing layout and Hugeicons are preserved.

## Verification

The connected browser first reproduced the missing control. Client checks cover values above JavaScript's safe integer range and the signed 64-bit maximum, copied drafts, frozen intent, explicit disabling, retirement, invalid text and mismatched acknowledgements. Exact API checks reject line terminators as well as other invalid wire values.

The browser also reproduced `10000000000000000000` being silently shortened to `1000000000000000000` by a 19-character input cap. The form and prototype now retain up to 32 characters while accepting only canonical decimal limits of at most 19 digits and the signed 64-bit bound. The E2E check requires the full pasted value, a validation error and zero publication requests. Surrounding whitespace is rejected explicitly because JavaScript's end anchor can match before a final line terminator. The real API rejected all five tested line-terminator variants in 2.86 seconds.

All 354 client tests passed. The full baseline browser suite passed 20 cases before the paste-boundary refinement; final verification of that refinement is in progress. The prototype passed four desktop/mobile cases, including exact decimal range, light theme, keyboard and accessibility checks. The standard prototype test port was occupied, so these used the existing Playwright projects with a temporary static loopback server and no shared-service changes.

Final browser, build and scan results will be recorded before commit.

## Next

Complete the original NET-004 volume evidence presentation and filters, supported assistance facts and citations, ordinary forwarder acceptance and protected physical restore. Rehearse the combined schema 0030 to 0032 upgrade on an owned restore before proposing a shared promotion. Full MG-098, later record lifecycles under MG-066, managed recovery under MG-067/103 and the remaining release gates stay open. The shared developer demo remains schema 0030.
