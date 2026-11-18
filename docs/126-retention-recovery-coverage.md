# Checkpoint 126 - Retention coverage after restoring an older backup

MG-066, MG-067, NFR-009 and NFR-011. Base 369409e on codex/mg066-retention.
[Restore procedure](63-local-backup-and-restore.md),
[Lifecycle plan](mg066-retention-plan.md) and
[ADR-0045](adr/ADR-0045-source-retention-state.md).

A database backup can be internally consistent and still predate an expiry
approval. Restoring it alone can make the expired source visible or allow
its original replay identity to register again. The offline recovery command
checks whether the candidate contains each original source fence from a
trusted current reference.

The checker opens distinct loopback databases in read-only repeatable-read
transactions. It requires the current schema and the same tenant set, verifies
each bounded audit chain and checks that each candidate chain is a prefix of
the current chain. Each approved run must have one matching user approval
event and the same immutable source, completion, policy, approver and expiry
facts. A missing source or approved fence blocks recovery. Run counters and
lease progress may differ across genuine backups of the same approved fence.
The checker reports a closed reason or aggregate counts.

The existing online audit verifier still shares the tenant head lock.
Offline verification uses a database-enforced read-only repeatable-read
snapshot. No SQL, credentials, record IDs or connection errors are emitted by
the command. A scope above 100 tenants or an audit chain above the existing
10,000-entry bound stops the check.

## Evidence

The first 18 selected tests passed. The final suite also verifies the schema
boundary and runs on the final checked source. In the actual archive rehearsal,
three independent databases were restored from in-memory PostgreSQL archives.
The pre-approval candidate blocked on missing_retention_fence, and the
post-approval candidate verified two tenants and one fence. Exact row
comparisons showed the command left all three databases unchanged.
The owned databases were removed.

The final native regression passes 48 tests in 171.22 seconds
with zero skips. The separate physical-archive test passes in 12.58
seconds. Ruff checks and formatting for 310 files, strict types for 167 source
files, both generated contract checks and the offline API wheel and sdist
build pass. The wheel matches the two changed API module files byte for byte.
Initial strict typing found that the audit hash may be absent and that the
database row cannot be unpacked into a typed named tuple. The final code checks
the optional hash and compares the selected immutable row tuples directly.
The source scan flagged a credential-shaped fixture URL. Its password is now
constructed in memory. All three CLI cases pass again with an explicit output
redaction assertion.

## Next

The operator must supply a current trusted reference and keep writers stopped
through verification and the cutover decision. Fence coverage does not itself
restore missing approval authority. Newer recovery material, independently
retained continuity evidence, older-copy reconciliation, managed trust and
key recovery, later MG-066 retention classes and release checks remain open.
The running developer app remains on the verified checkpoint125 deployment.
