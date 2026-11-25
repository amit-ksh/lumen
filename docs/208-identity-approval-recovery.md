# Checkpoint 208 - Verify identity approval recovery

[MG-066 and MG-067](22-issue-backlog.md) | [Retention ADR](adr/ADR-0045-source-retention-state.md) | [Exact identity review](206-identity-retention-review-binding.md)

Direct comparison and portable format 14 verify the complete tenant-scoped identity approval and audit sets. The verifier checks the receipt and audit binding, original policy row, authoritative device archive or source finalization time, and bounded current identity graph. A restored source must still have its original linked completion and a replay fence. The independent record contains counts and digests for each tenant. Its record-wide digest binds the exact canonical bytes. Receipt IDs, identity IDs, review fingerprints and row details stay out of the portable record.

Matching pre-approval snapshots retain their existing format. A legacy format refuses approval rows or approval audit entries it cannot represent. A format 14 record refuses a pre-approval snapshot even if its audit chain is a valid prefix. The retained graph commitment compares the facts at backup time. The original approval fingerprint remains in the receipt, so any later cleanup must re-evaluate the current scope before execution.

## Verification

- The original portable parser rejected the valid format 14 test. The final warning-strict run passed 126 format and real PostgreSQL cases in 282.66 seconds. It exercised actual archived device and completed source approvals, the nine ordinary cleanup phases, exact receipt and replay lineage, valid older audit prefixes, an altered receipt, an orphan approval audit, and changed retained mapping, original policy or source completion. Configuration and ordinary source recovery remained covered.
- Six offline CLI argument and boundary cases passed in 2.15 seconds. Ruff lint and formatting passed across the five changed Python files. Strict typing passed across the three runtime modules. The staged secret scan reported zero findings.

- The encrypted rehearsal passed in 42.00 seconds on the final approval guard overlay. The driver ran in 34.37 seconds. Two DPAPI-protected logical archives restored into separate owned databases. All 70 tables matched exactly, with 60 rows before approval and 67 rows after approval. Direct comparison and format 14 agreed on two receipts and one preserved source replay fence. The restored API returned both exact receipts. The older archive matched its original format and failed both newer verification modes. The older portable record refused the approved copy. Damaged ciphertext was rejected, pg_amcheck passed, and both clone OIDs matched before removal.

## Next MG-066 increment

Expose administrator confirmation and durable receipt readback in the dashboard. A physical removal still requires separate verified execution authority. Managed recovery and shared release acceptance remain open.
