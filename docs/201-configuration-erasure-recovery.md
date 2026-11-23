# Checkpoint 201 - Verify recovery of erased configuration

[MG-066 and MG-067](22-issue-backlog.md) | [FR-008/009/014/018/019 and NFR-009/011](02-requirements-and-acceptance.md) | [Retention ADR](adr/ADR-0045-source-retention-state.md) | [Erasure transaction](200-configuration-erasure-transaction.md)

Direct comparison and portable format 13 verify the complete same-tenant configuration erasure and audit sets. Each receipt must match the sanitized baseline or mapping header and its original approval and audit. The verifier checks that no baseline leaves remain and binds the original content commitment to the surviving publication order, successor and historical policy. It re-derives the original replay interval under the approved publication head and refuses retained event or candidate references and active sources that would overlap it.

Only bounded tenant-level counts and digests enter the portable record. Snapshots before any configuration erasure retain their existing record formats, including format 12 for intact approvals. A trusted format 13 record rejects an older candidate that lacks an erasure even if that candidate has a valid earlier audit prefix. Format 12 refuses a candidate with erased history it cannot represent. The application writer operates in the isolated test environment while the administrator dashboard and protected release workflow are prepared.

## Verification

- The initial real PostgreSQL case reproduced rejection of erased history because the current recovery format could not cover it. The final warning-strict regression run passed 121 portable record and PostgreSQL cases in 241.88 seconds. It checked both erasure kinds, exact prior approvals, missing and unrepresented erasure history, altered header and content commitments, reinserted baseline leaves, changed successor or policy, and a newly overlapping source with intact audit lineage.
- The actual encrypted PostgreSQL rehearsal passed in 39.55 seconds. The driver completed in 36.79 seconds. Both DPAPI-protected archives restored into separate owned databases and matched all 69 tables exactly. The pre-erasure copy held 60 rows and verified in format 12. The erased copy held 64 rows and passed direct comparison, format 13 and pg_amcheck.
- The offline CLI captured the identical independent digest and accepted the matching candidate. Both verification modes refused the older candidate against erased history. The rehearsal rejected damaged ciphertext and a changed restored header. After correcting the deliberate test mutation, the restored API returned both exact approval and erasure receipts and refused replay overlapping the original mapping interval. Both disposable databases were removed after identity verification.
- Ruff lint and formatting passed across 386 files and strict typing passed across 188 sources. Both offline API distributions contain the three exact changed recovery modules. All 364 typed client tests, pinned formatting, lint, production build and the 107-operation contract parity check passed.

## Next MG-066 increment

Add the administrator dashboard erasure review, explicit confirmation and durable receipt recovery. Show retained headers alongside intact revision history and verify the connected desktop and mobile workflows before protected rollout. Inventory identity, source identity, audit lifecycle and managed recovery remain open. This checkpoint uses isolated schema 0040.
