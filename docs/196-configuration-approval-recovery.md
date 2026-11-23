# Checkpoint 196 - Verify restored configuration approval history

[MG-066 and MG-067](22-issue-backlog.md) | [FR-008/009/014/018 and NFR-009/011](02-requirements-and-acceptance.md) | [Retention ADR](adr/ADR-0045-source-retention-state.md) | [Approval API](195-configuration-retention-approval.md)

Direct comparison and portable format 12 verify every configuration approval against its original audit entry and the trusted snapshot's retained facts. The evidence covers the owned baseline or mapping publication, the baseline's peer and service entries, its parent device and segment, the original policy revision, and the effective successor within the recorded publication head. A complete history through that head must exist with the original age basis. Later eligible approvals remain distinct even when they concern the same older revision.

The comparison reads bounded receipt and audit sets in a read-only PostgreSQL snapshot. An orphan audit, an altered receipt, a different publication, or a different policy or successor blocks verification. Only a tenant-level count and digest are added to the portable record. The original review fingerprint remains bound to the receipt and audit. Restoring an approval does not recreate the fixture catalogue from the original review. Any future cleanup must re-evaluate that catalogue and the current dependencies.

Recovery records without configuration approvals still use the previous formats. A pre-approval record can verify its matching historical snapshot. A newer trusted record rejects an older copy that lacks an approval, even when the older audit prefix is valid. An older format refuses any candidate containing approval history it cannot represent. Schema 0039 remains the recovery target.

## Verification

- The initial PostgreSQL test reproduced refusal of a valid approval history. All 125 final warning-strict configuration, retained-evidence, format and CLI regression cases passed in 296.57 seconds. They cover altered or missing receipts, changes to baseline and mapping contents, a changed peer, inconsistent successor and policy, and earlier format compatibility. A final separate 6.99-second test verified recovery of two approvals for distinct reviews of the same revision.
- The encrypted PostgreSQL rehearsal passed in 43.38 seconds. The driver restored two DPAPI-protected archives in 39.05 seconds into separate disposable databases. All 68 tables matched exactly, with 52 rows before approval and 57 rows after. The approved copy passed direct comparison, portable format 12 and pg_amcheck. The offline CLI independently captured the same portable digest and rejected the older copy against the approved record. The matching pre-approval record still verified its own copy.
- The rehearsal rejected damaged ciphertext and a changed mapping with an otherwise intact audit chain. The test made the mapping change before login because login itself appends an audit event. After restoring the original fact, the approved copy returned both original receipts through the authenticated application. Both owned databases were removed after verifying their identities.
- Ruff lint and formatting passed across 379 files, and strict mypy passed across 186 sources. Both offline API distributions matched all five changed runtime modules. The pinned production build passed and OpenAPI and all 104 browser operations are current. The staged scan found zero secrets across 18 paths and verified all 17 local links and staged whitespace.

## Next MG-066 increment

Connect exact administrator confirmation and receipt recovery in the dashboard. Then verify a bounded cleanup design that keeps publication order and historical selection, original protected evidence and the recovery lineage. Inventory identity, source identity, audit lifecycle, managed recovery and protected promotion remain open.
