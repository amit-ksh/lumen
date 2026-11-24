# Checkpoint 215 - Record and recover an exact audit epoch seal

[MG-056/066/067](22-issue-backlog.md) | [FR-018/019 and NFR-009/011/012](02-requirements-and-acceptance.md) | [ADR-0034](adr/ADR-0034-bounded-local-audit-verification.md) | [Audit epoch preview](214-audit-epoch-preview.md)

The administrator preview returns a versioned plan fingerprint for an age-qualified prefix. The proof identifies the tenant, review age and verification bound, observed head, exact eligible prefix and linked membership. One bounded PostgreSQL statement derives counts and the dependency digest from the same rows. Direct members contribute stable primary keys and links to their audit events. Legacy categories contribute the matched audit sequences and entry hashes. The fingerprint changes when one linked identity replaces another at the same count. The proposal cutoff can advance between review and confirmation when the exact reviewed prefix and its membership still agree.

Test-profile POST `/api/v1/audit/epoch-seals` requires current administrator authority, CSRF, an operation ID, the reviewed plan and explicit confirmation. In the tenant writer transaction it checks the current plan, reserves room within the verified audit bound, and commits one seal per tenant together with its typed audit event. GET `/api/v1/audit/epoch-seals/{operation_id}` independently verifies the seal against its original head and cutoff. Retries with the same operation, actor and plan recover the original receipt after later appends within the verification bound. Current authority and the exact durable evidence govern receipt reads.

Schema 0044 is additive. Its rollback guard recognizes both seal rows and typed audit markers. The original audit encoding and policy projections remain compatible. Direct recovery and portable format 16 verify the seal and linked membership against the original anchor. Previous portable formats retain their canonical representation on unsealed history. A trusted sealed proof requires its exact seal row, audit and covered dependencies.

## Verification

- Eighteen native PostgreSQL cases passed with warnings treated as errors. The storage tests covered exact 0044 upgrade and empty rollback, preserved legacy policy facts, PostgreSQL clock and ownership constraints, and guarded downgrade. The API and recovery tests covered exact retry after an append, stale consent, current authority and CSRF, same-count linked identity substitution, orphaned audit, commit rollback and competing administrators. The all-operation wire test used an actual seal and receipt and checked the typed audit view.
- All 101 record and offline CLI tests passed, including portable format 16 and the exact previous format representations.
- The owned encrypted rehearsal passed in 36.80 seconds. A real preview and seal POST separated two DPAPI-protected archives. Each of the 72 tables matched exactly upon restore. The restored API returned the original seal and prior device removal receipts. Direct and portable format 16 agreed on one seal, two identity approvals, one device removal and one retained source replay fence. Both current proofs refused the pre-seal archive. Format 15 verified the pre-seal archive and rejected the sealed history. Both ciphertext modification probes were blocked, both pg_amcheck checks passed and both owned databases were removed.
- All 374 client tests and six isolated desktop and mobile Audit cases passed. Browser checks included explicit preview submission, role refusal, no retry, accessibility and late sign-out. The production build verified parity across all 116 browser operations. Ruff, strict Python type checks, web lint and formatting passed.

- The first full warning-strict API gate found three stale expectations for total operations, the existing configuration 410 responses and the sixth worker lane. The corrected assertions check the exact operation totals and 410 surface, plus a complete worker rotation through both retention lanes. All 834 API tests passed on the final run.
- The final authored-path secret scan found zero findings in 35 files. Generated files passed regeneration parity.

## Next MG-066 and MG-067 work

Connect explicit seal confirmation and verified receipt recovery in Audit history. Rehearse combined upgrade from the approved shared schema 0030 to the candidate and qualify the managed restore path independently. A separate decision covers shared promotion, release enablement, physical audit compaction and MG-088 independent anchoring.
