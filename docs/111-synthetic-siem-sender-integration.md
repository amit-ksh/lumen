# Checkpoint111: Integrate the local synthetic SIEM sender

Status: local code integration and regression verified; no live receiver acceptance.
Base2ecf854; independent implementation1a8b174. Use the repository implementation
skill and preserve the complete feature ledger. User approved only local
Elasticsearch/ECS HTTPS127.0.0.1:9200 and private API-key authentication. Do not
read/use external AI credentials or send application/customer data.

## Scope and inspected dependencies

Read AGENTS, current state, roadmap/backlog, independent sender/tests/mapping,
MG-084 local runbook, canonical fixture/normalization/adapter interfaces and
existing private-file/transport conventions. The shortest integration copies the
four new files exactly and merges documentation semantically, preserving current
108/109/recovery evidence. No API, database, migration, application UI, dependency
version, tenant-selection path or runtime setting changes.

The operator sender discloses exactly one packaged reviewed synthetic fixture.
It uses deterministic canonical source identity, existing ECS9.2.0 encoding,
fixed verified HTTPS with no proxy/redirect, create-only ID and exact bounded
readback for201/409. Private durable intent precedes I/O and result follows it.
The key and CA come from the explicit private directory outside Git. This is not
general authenticated application-data SIEM export or tenant audit acceptance.

## Plan and qualification gates

1. Verify clean primary checkpoint and exact imported bytes from1a8b174.
2. Run sender plus adapter regressions and all existing non-PostgreSQL cases.
3. Run complete Python lint/format/exact CI types, API/client drift, secret delta
   and unchanged private/stash/source checks. Review integration against actual
   code, preserving remote errors/credentials and disclosure boundaries.
4. Record actual results, current recovery and retained live TLS/key/index/image
   qualification. Generate inventory/links and commit the completed code integration.

The independent chat is currently inactive. Its last Docker/disk blocker is now
historical after user reinstallation and checkpoint110; this is not evidence of
an actual receiver, credentials, delivery or scan. Receiver provisioning/delivery
is separate authorized lab work. MG-084 general application export, MG-075,
MG-099/107/109 and complete/independent release requirements remain open.

## Actual integration evidence and review

All132 sender/adapter cases pass22.99s pytest/24.91s driver. Whole non-PostgreSQL
regressions pass1014 cases, zero failures/errors/skips,910 native/capacity cases
explicitly deselected,135.86s pytest/138.69s driver. Ruff passes0.19s, formatting
0.16s and exact CI strict typing156 sources1.43s. These exercise the current
primary code with the imported sender; simulated HTTP is not a real receiver.
No new native API gate or application browser/build is needed for unchanged API/
frontend code; checkpoint108/109 evidence remains applicable to identical source.
The final contract, secret, links, private/stash and source checks must pass before
commit; their exact receipts are checkpoint111-final.json and checkpoint111-handoff.json.

Executor source review finds no additional integration defect. Explicit rulings:

| Concern | Ruling and wrong-call cost |
|---|---|
| Fixture versus application tenant authority | Keep fixture-only operator CLI and accept no event/database/tenant/destination input. Mistaking it for application export could disclose unauthorized data. |
| Redirect/proxy/TLS/key handling | Preserve fixed loopback, dedicated CA, no environment trust/redirect and explicit private key file. A wrong assumption could disclose metadata or credentials. |
| Remote create ambiguity | Require exact bounded source readback for201/409 with stable ID, no overwrite. Otherwise retries could duplicate or falsely claim delivery. |
| Local disclosure receipts | Preserve durable private intent before I/O and result afterward; neither includes body/key. Failure remains unverified, not a tenant audit or tamper-proof anchor. |
| Packaging and dependencies | This operator command runs in the existing locked repository dev environment, not an invented production entrypoint. No dependency or package source changes. |
| Receiver readiness and least privilege | Unit source inspection cannot establish TLS401, key scope, real mapping/readback, pinned image or security acceptance. Keep every live gate open. |
| Host recovery and parallel ownership | Docker recovery is observed; the independent chat is inactive. Preserve its code/provenance and do not infer an already provisioned receiver from status. |

Next: actual approved local receiver provisioning and limited-key TLS/readback
qualification, general MG-084 application export, then all retained requirements.
Primary API/UI and developer database remain preserved. No external disclosure,
credential provisioning, Docker reset/prune or live AI request occurs here.
