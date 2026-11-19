# Checkpoint 157 - Audited investigation content removal

[MG-066 and MG-067](22-issue-backlog.md) · [FR-016, FR-018, NFR-009 and NFR-011](02-requirements-and-acceptance.md) · [ADR-0045](adr/ADR-0045-source-retention-state.md)

The retirement transaction requires an authenticated administrator and locks the tenant writer and typed case. It checks the active policy, investigation and hold versions and the exact reviewed age basis, then verifies the human closure and elapsed retention age. Network matching and sensor recovery can advance the case clock at the same human version. A changed clock requires fresh review. Explicit retries by the same administrator use the original operation and typed case. UTC-equivalent timestamps are the same intent.

| Data | Effect |
| --- | --- |
| Notes and manual alert attachments | Delete rows scoped to the approved tenant, type and case. Reset the manual case's derived attachment status. |
| Case title, summary, assignment and resolution explanation | Clear the assignment and replace stored free text with fixed retirement text where schema constraints require a value. |
| History and operation provenance | Keep structured history, original actor and audit references, versions and clocks. Replace names, free-text reasons and operation intent proofs with fixed values. Rebuild history and handle state from the retained disposition fields. |
| Original deterministic evidence and hold decisions | Keep automatic alert memberships, network groups, sensor episodes, hold revisions and original audit events. |
| Approval receipt | Store the typed scope, exact policy duration, versions, administrator and normalized approval clocks in the same transaction. The audit chain binds the receipt with SHA-256 over those minimized values. |

Schema0030 adds indexes for typed receipt removal and audit receipt lookup and refuses downgrade when a marker or matching audit record is present. The direct and portable restore verifier refuses both cases until exact validation lands. The audit list and detail recognize the new event and expose its binding hash. The digest covers receipt identity and facts. Recovery must separately verify that removed content stays absent.

The disposable test app exposes the transaction through a test-only route to exercise real sessions, authorization, CSRF, concurrency and PostgreSQL. The public approval endpoint remains gated by exact recovery. The shared demo runs schema0027. Backup, WAL, downloaded exports and receiver copies have separate retention lifecycles.

## Verification

- The first disposable run reached the test-only endpoint and failed because the transaction was absent. The first implemented run found a wrong audit URL in the test, which was corrected to the existing route. The initial six retirement and erasure cases then passed in 31.97 seconds.
- The final focused PostgreSQL run passed 12 cases in 93.52 seconds. It proves deletion of note and manual attachment rows, retained structural provenance, exact hold receipts and audit chain, same-UUID case isolation, stale clock rejection after either detector advances the basis, offset-equivalent exact retry, concurrent exact retry, role and tenant isolation, CSRF, input validation, complete rollback after an injected audit failure, and refusal of audit-only restore and downgrade. The PostgreSQL migration check found no model drift.
- The regional run passed 110 cases in 324.91 seconds and found one existing wire fixture failure. It omitted 18 maintained retention operations. The expanded fixture exercises real PostgreSQL-backed requests and responses for all 94 operations in the generated JavaScript validator, including the new audit list and detail response. The separate corrected wire run passed in 14.67 seconds.
- All 20 selected desktop and mobile audit cases passed in 2.1 minutes on isolated schema0030, and the runner cleaned its owned resources. They cover the existing audit and accessibility journeys. The erasure-specific audit response shape was verified through the disposable PostgreSQL API and client tests.
- Ruff lint and format, strict mypy across 176 sources, Prettier, web lint, the offline API distribution and wheel, the production Next.js build, and all 348 client cases passed. OpenAPI and browser artifacts are current with 94 operations on Node 24.22.2. Both the shared developer readiness and dashboard root returned HTTP 200.
- Secret scans found zero findings in 23 handwritten paths and the changed lines of three regenerated contracts. All 11 new local documentation targets resolve. The Git inventory covers 854 paths and the staged whitespace check passed.

## Next

In MG-066, extend direct and portable exact recovery to enumerate and authenticate each typed approval against the audit chain, recompute the bound receipt, and require the expected persisted redaction and absence of removed notes and manual attachments. Verify missing markers, altered approved facts, resurrected content, broken retained references, legacy records and same-kind and cross-kind isolation. Then expose the administrator approval and receipt paths, connect the UI, and rehearse protected promotion. MG-067/103 managed recovery and the broader release gates remain open.
