# Checkpoint 127 - Portable retention recovery record

MG-066, MG-067, NFR-009 and NFR-011. Base 49970bd on codex/mg066-retention.
[Restore procedure](63-local-backup-and-restore.md),
[Lifecycle plan](mg066-retention-plan.md), and
[ADR-0045](adr/ADR-0045-source-retention-state.md).

The offline checker can capture authority from a verified current database
before it becomes unavailable and check a restore later without connecting to
that reference. The record contains tenant IDs, audit prefix hashes, retention
fence counts and canonical binding digests. It contains no source record
contents, credentials or connection details. Capture uses the existing
read-only PostgreSQL snapshot, scope and audit checks. The established private
file helper checks permissions, synchronizes writes and refuses replacement.

Each check requires the exact SHA-256 from a separately trusted handoff.
The checker compares bytes before parsing then validates a closed canonical
format. It rejects invalid and duplicate fields, inconsistent bounds, tenant
scope differences, unrelated audit history, missing fences and altered
immutable bindings. An older candidate can qualify if its verified audit
history is a prefix and all the recorded fences still match. The record
supports at most 100 tenants, 10,000 audit entries per tenant and 30,000 audit
entries total within the 2 MiB private file limit.

[Checkpoint131](131-browser-session-receipt-recovery.md) describes the
current version 2 format for source fences and session receipts and the
conditions for using a version 1 file on schema0023.

## Evidence

The first 22 focused tests pass. The real archive rehearsal creates a private
record from a post-approval reference, refuses a recapture to that same file,
then removes the reference database. From the record alone, the command
rejects the pre-approval archive and a mismatched fingerprint. It accepts
the post-approval candidate and preserves the exact rows in both candidates.
The three owned PostgreSQL clones are removed.

The final native regression passes 30 cases in 70.16 seconds
with zero skips. The separate physical-archive test passes in
23.26 seconds. Python lint, formatting for 312 files, strict
typing for 168 sources, both generated contract checks and the offline API
wheel and sdist pass. The wheel contains both exact changed recovery modules.
The changed source and documentation scan reports zero findings.

## Next

The independent handoff must identify a current trusted capture. A record
cannot account for later approvals or reconstruct a missing approval. Continue
transaction-to-recovery continuity, reconciliation of missing approval
authority, managed off-host recovery, later retention classes and the
remaining full release gates.
