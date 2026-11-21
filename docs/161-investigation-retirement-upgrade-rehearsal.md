# Checkpoint 161 - Protected investigation retirement upgrade rehearsal

[MG-066 and MG-067](22-issue-backlog.md) · [NFR-009 and NFR-011](02-requirements-and-acceptance.md) · [ADR-0045](adr/ADR-0045-source-retention-state.md)

## Upgrade and rollback

A read-only repeatable-read transaction verified the seed identity, tenant and audit chain of the synthetic schema 0027 developer database on PostgreSQL 18.7. Its exported snapshot supplied the 327,697-byte logical archive. Windows CurrentUser DPAPI protection round-tripped the archive exactly and rejected a modified ciphertext. A single-transaction restore into a new database on the loopback test service reproduced all 61 tables, 620 rows, 215 indexes, sequences and extensions. [Backup procedure](63-local-backup-and-restore.md)

The clone upgraded through revisions 0028, 0029 and 0030. The new investigation retirement table was empty. Every historical policy had a null closed-investigation period. Projecting out that one new column reproduced the previous policy data exactly. Other historical rows and index definitions matched the source. An empty downgrade reproduced the original snapshot. The second upgrade passed the same checks. Candidate API readiness returned HTTP 503, 200, 503 and 200 across the transitions. The worker refused the old revision and processed its bounded run on schema 0030 with zero failures.

After a policy decision, a downgrade transaction refused removal of the new policy history and preserved the entire snapshot. The initial populated rollback probe encountered the open recovery reader. The final run exercised both refusal conditions independently. With the reader open, the exclusive lock timed out with PostgreSQL SQLSTATE `55P03`. After the reader closed, the migration explicitly rejected an existing retirement approval. All committed data and the schema still matched.

## Independent recovery after approval

The administrator reviewed network and sensor cases with the new policy disabled, then created, annotated and resolved a fictional manual case on the clone. Enabling a one-day period left that case ineligible until the controlled lab clock advanced. Analyst and viewer case reads succeeded. Their retirement reads, receipt lookups and writes returned HTTP 403. Approval without CSRF also returned 403. After the administrator approved retirement, normal case lookup returned 404, exact retry and receipt lookup returned the original decision, and conflicting or wrong-kind requests were rejected.

A second DPAPI-protected logical archive of 338,886 bytes restored to another independent database. All 62 tables, 653 rows and 220 indexes matched the post-approval snapshot, including sequences and extensions. Both direct recovery comparison and the checksummed portable version 7 record verified one retirement and rejected the earlier snapshot because it lacked the approval. The audit chain and the restored public receipt verified. The restored application still returned 404 for the retired case. Alembic reported no model drift.

The final rehearsal took 35.99 seconds. It verified database identity before removing each of its two disposable databases. The pre-upgrade and post-approval encrypted archives and aggregate evidence are held locally in ignored artifacts. [Dashboard workflow](160-investigation-retirement-dashboard.md) · [Recovery semantics](158-investigation-retirement-recovery.md)

## Next

MG-066 proceeds to a coordinated developer promotion with a fresh quiesced backup and same-origin admin, analyst and viewer acceptance. Keep the policy disabled on promotion. Later entity policies, managed off-host recovery and RPO/RTO (MG-067/103), and broader release acceptance remain open.
