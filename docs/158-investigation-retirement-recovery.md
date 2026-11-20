# Checkpoint 158 - Exact investigation retirement recovery

[MG-066 and MG-067](22-issue-backlog.md) · [FR-016, FR-018, NFR-009 and NFR-011](02-requirements-and-acceptance.md) · [ADR-0045](adr/ADR-0045-source-retention-state.md)

Direct comparison validates both read-only PostgreSQL snapshots. It authenticates each typed retirement against its exact approval in a verified tenant audit chain and the immutable policy period. It checks the reviewed case and hold versions and the original human closure. Manual content and old intent proofs must be minimized, note rows and manual alert links must stay absent, and the typed workflow receipts, minimized states and original audit references must agree.

Network cases preserve source group identity, the complete set of linked alerts, their rule identity and the positive match counts. Sensor cases preserve the bound alert and episode, including original basis and optional recovery heartbeat references. A legitimate new detector observation may change those facts. Compare a restored candidate with a contemporaneous trusted capture to prove the restored point includes the same evidence.

The portable format 7 record stores the count and a digest of those retirement facts for every tenant. It carries audit hashes and minimized digests, so a restore record does not carry note bodies, titles, rationale, alert payloads or investigation history text. Versions 1 through 6 can qualify only when their audit lineage is complete and they cover a state with zero retirements. An earlier backup that would bring back a retired case fails even when its audit chain is a genuine prefix.

Schema0030 already contains the required indexes and relations. The same offline CLI supports direct comparison, record capture and record comparison. It reports the verified retirement count alongside earlier retention classes. The public approval endpoint and receipt route are the next MG-066 increment. The developer demo runs schema0027. [Retention recovery command](126-retention-recovery-coverage.md)

## Verification

- The first disposable PostgreSQL run stopped at the earlier blanket refusal for any retirement marker. The replacement checks distinguish missing approval, changed receipt facts, restored human content, damaged workflow history and changed detector references.
- The final regression run passed all 137 cases in 449.10 seconds with zero skips. It includes all eight new investigation recovery cases, the real browser wire contract, earlier retention lifecycles and portable record and CLI compatibility.
- Two physical PostgreSQL dumps from the same three synthetic investigations were restored into separate empty test databases. Both verification methods accepted the newer restore with all three typed retirements and rejected the older restore. The physical rehearsal passed in 14.50 seconds and left zero rehearsal databases.
- Ruff passed and checked formatting on 343 files. Repository-wide mypy passed on 177 sources. OpenAPI and the generated browser contracts for 94 operations were current under Node 24.22.2. The API wheel and source archive built offline.
- The existing developer and test containers were found stopped and restarted with their original bindings. The developer database reported schema 0027. The dashboard returned HTTP 200 after its first compile, the worker reported idle, and all 13 service checks passed.
- Six live desktop and mobile browser sessions signed in and out on schema 0027. They inspected 18 typed investigations, verified six administrator reviews and 12 access denials, and recorded zero Axe violations and zero business mutations.
- The inventory covers 857 tracked paths. The scan of all 22 changed paths returned zero secret findings. Staged whitespace and changed local documentation links passed verification.

## Next

For MG-066, expose the typed administrator approval and durable receipt lookup guarded by the existing authorization and transaction. Verify explicit approval, stale clocks and versions, role and tenant isolation, exact response-loss reconciliation and blocked restore paths. Then connect the administrator UI and rehearse protected promotion. MG-067/103 managed recovery and broader release acceptance remain open.
