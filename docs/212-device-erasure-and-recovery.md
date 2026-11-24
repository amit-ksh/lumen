# Checkpoint 212 - Execute and reconcile exact device content removal

[MG-066 and MG-067](22-issue-backlog.md) | [FR-008/009/014/019 and NFR-009/011](02-requirements-and-acceptance.md) | [Retention decision](adr/ADR-0045-source-retention-state.md) | [Retained device storage](211-retained-device-storage.md)

The device removal endpoint accepts explicit administrator confirmation, a unique operation ID and the exact preview fingerprint. The test runtime acquires the tenant writer lock and recomputes the approval, current policy, retained dependencies and timing before accepting the operation. It clears the five display fields and atomically records the same-tenant retained header, typed receipt and audit entry. The original UUID, version and creation, update and archive clocks remain intact. Source previews remain read-only and preserve the existing replay and completion proof.

The receipt verifier rechecks the original approval and its audit ancestry order, the exact plan, all five cleared fields, the original device content commitment and the retained header facts. The original content digest stays on the durable receipt and inside the audit commitment. The API returns only the verified operation, actor, device, approval, clocks, version and plan references. A retry with the same operation, approval, actor and plan returns the verified receipt. A conflicting intent, stale policy or dependency change is rejected. Receipt reads use the current tenant and administrator authority.

Portable format 15 adds exact device removal evidence. It binds the typed device receipt and audit to the retained header and scope at capture. Previous record formats retain their existing representation on intact histories. Erased evidence needs format 15 coverage. An older archive cannot satisfy a later removal proof.

## Verification

- The first owned PostgreSQL regression reached the approved archived device and observed HTTP 405 at the missing execution route.

- The final warning-strict API and storage run passed 13 cases in 110.27 seconds, including actual execution and receipt GET in the 113-operation browser wire matrix. The existing positive-evidence recovery and completed source preview remained valid. The final execution and recovery selection passed 111 cases in 81.42 seconds, including 16 PostgreSQL and 95 record and offline CLI cases. The PostgreSQL cases check explicit confirmation, CSRF, role and tenant, stale approvals, exact retry, competing writes, commit rollback, modified evidence, record downgrade and audit-only failure.
- The owned encrypted archive rehearsal passed in 29.06 seconds after explicitly loading the repository pytest options. A real removal POST separated two DPAPI-protected logical archives. Each of the 71 tables matched its corresponding restored clone exactly. The originals had 67 and 69 rows respectively. The restored API returned both original approval receipts, the exact removal receipt and unchanged device header clocks. Direct and portable format 15 agreed on one removal and one retained source fence. The pre-removal archive verified under its format 14 proof and was refused by the later removal proof. Tampered ciphertext was rejected, pg_amcheck passed and both UUID-owned clones were removed after OID verification.
- All 372 client tests and all six desktop and mobile preview and approval cases passed. The browser run completed in 1.3 minutes with owned cleanup. It verifies the existing preview and approval flow against the new capability flag. Dashboard removal confirmation remains the next UI increment.
- Ruff lint and formatting passed across 371 files and strict typing passed across 195 sources. Dashboard lint, formatting, generated contract parity and the production build passed. The pinned offline wheel and source archive contained byte-identical copies of all seven changed API modules. The staged scan found zero secret findings across 24 authored files.

## Next MG-066 and MG-067 increment

Connect separate explicit device removal confirmation, receipt reconciliation and retained history navigation to the dashboard. Revalidate device reads and the Baselines selector after removal. Keep shared promotion and enabling execution outside the owned test runtime behind release qualification. Continue the audit lifecycle and managed recovery.
