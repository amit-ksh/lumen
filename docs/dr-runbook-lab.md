# Disaster recovery runbook, local lab (F10; ADR-0056)

**Local lab only; not an agreed RPO/RTO.** This runbook covers MediGuard's own PostgreSQL data in the synthetic lab. Managed custody, named owners, a support and vulnerability policy and an agreed RPO/RTO are gated and not covered here. Nothing in this runbook concerns a medical device, and no step advises changing the state of one.

## What is protected

The application schema, records, credential hashes, sessions, evidence, workflow and audit data of one database (logical `pg_dump`). Not protected: cluster roles, the `.env`, the private seed delivery, external files, the signing and backup keys themselves (they must be recoverable from their own custody, which is gated), and the object-lock bucket's own durability.

## Prerequisites

- Docker, with the PostgreSQL container publishing the source port (55441-55449) and the lab object-lock store (profile `lab-worm`, see [c019](c019-worm-audit-anchoring-lab.md)) on loopback.
- Environment, each as an F8 reference (`env:NAME` or `file:/absolute/path`), never a literal:
  `MEDIGUARD_BACKUP_ENDPOINT`, `MEDIGUARD_BACKUP_BUCKET` (default `mediguard-offhost-backups`; must differ from the audit anchor bucket), `MEDIGUARD_BACKUP_ACCESS_KEY_REF`, `MEDIGUARD_BACKUP_SECRET_KEY_REF`, `MEDIGUARD_BACKUP_KEY_REF` (at least 16 characters), `MEDIGUARD_BACKUP_SOURCE_URL_REF`, optional `MEDIGUARD_BACKUP_RETENTION_DAYS`. The drill server URL is `TEST_DATABASE_URL` from `.env.test` or `MEDIGUARD_DRILL_DATABASE_URL_REF`. For the anchor check, the existing `AUDIT_ANCHOR_*` settings.
- Start the store only for the run: `LAB_WORM_ROOT_USER=... LAB_WORM_ROOT_PASSWORD=... docker compose -f infra/compose/lab-worm.yaml --profile lab-worm up -d` (values from your private environment), and remove the container afterwards.

## Backup

`python scripts/mg.py backup-offhost [--init-bucket-backup]`

1. Refuses unless the bucket has versioning and COMPLIANCE object lock (`--init-bucket-backup` creates it with those settings).
2. Exports one snapshot; records exact counts, indexes and the retention recovery record; dumps in that snapshot; seals; writes the archive, then the manifest (the commit marker). Prints the backup id, sizes, counts and seconds. Never prints a secret.
3. A backup without a manifest is incomplete and is ignored by the drill.

## Restore drill (the verification that a backup works)

`python scripts/mg.py restore-drill [--runs N] [--backup-id ID] [--report-file PATH]`

Each run: reads the newest manifest and archive, checks the digest, decrypts, creates `mgdrill_<hex>` on the test server, restores, compares exact row counts, indexes and revision, runs the retention recovery verifier, verifies each tenant's audit chain and the F9 anchors against the restored chain, records the timings, and drops the owned database. Exit 0 only if every run passed. Output is fixed codes and numbers; `--report-file` writes the summary JSON to a new file (use an ignored path).

## Restoring for real (outside the drill)

The drill never replaces a live database. A real recovery is an operator decision under change control: take the application offline, restore the verified archive into a new empty database with the same options the drill uses, run the drill's verifications against it, then repoint the application. After any recovery: access review, session invalidation and credential rotation (a snapshot restores authority as of capture), and a fresh anchor run. These steps and their owners are gated.

## Reading the result

| Output | Meaning | Action |
| --- | --- | --- |
| `ok=true`, `anchor=verified` | Restore exact, chain and anchors agree | none |
| `anchor=backup_older_than_newest_anchor` (warning) | The backup predates the newest anchor; events after the backup are lost from that copy | measure the gap (RPO), take a newer backup |
| `archive_digest_mismatch` | The stored archive differs from its manifest | preserve the bucket, investigate storage and access; use an earlier backup id |
| `decryption_refused` | Wrong key, or the archive and manifest were rewritten together | check the key reference; if the key is right, preserve evidence and investigate storage and access |
| `object_missing`, `no_backup_found` | Archive or manifest absent | investigate the bucket and its retention; use another backup id |
| `backup_store_unavailable` | Store unreachable | start the lab store; no database was created |
| `row_counts_differ`, `indexes_differ`, `schema_revision_differs` | Restore not exact | do not use this archive; take a new backup and re-drill |
| `audit_or_anchor:*` | Chain or anchor failure on the restored data | preserve evidence and investigate MediGuard audit storage and access; this does not establish anything about a medical device |
| `restore_failed`, `drill_failed` | Restore or verification aborted | the owned database is still dropped (`cleanup=dropped_after_failure`); re-run, then inspect the tool versions |
| `drill_server_refused`, `backup_source_refused` | Target is not on 55441-55449 loopback | fix the configuration; the dev and main-checkout databases are never used |
| `cleanup=drop_failed` | The owned database may remain | list `mgdrill_*` databases on the test server and drop only those |

## Failure modes covered by tests

Tampered archive, consistently rewritten manifest, wrong key, missing archive, missing manifest, store outage, overwrite attempt (reported; the locked original is used), tampered anchor, anchors without a configured store, restore failure and unexpected error (database dropped), refusal of non-lab ports, and secrets absent from output.

## Measured local RPO/RTO

See [c020](c020-offhost-backup-dr-lab.md) for the numbers, the machine and the dataset. They are local lab measurements and not an agreed objective.

## Still gated

Managed backup custody; named owners and an on-call; key custody, rotation and escrow; retention and legal-hold policy; a support and vulnerability policy; an agreed RPO/RTO and its periodic evidence; a second site; streaming dumps for large data; an access review and rotation procedure with owners after recovery.
