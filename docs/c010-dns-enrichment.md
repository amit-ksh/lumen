# c007 - Synthetic DNS enrichment and rule DNS-001 (F1; MG-080; FR-022; ADR-0047)

Scope: allowlisted `dns.log`-shaped synthetic fixture rows, off by default, with the approved-domain baseline item and DNS-001 v1 as an investigative signal. Zeek's DNS analyzer, SNI, live capture, real DNS and any payload remain gated or forbidden. See [ADR-0047](adr/ADR-0047-synthetic-dns-enrichment.md) and the privacy section in [doc 11](11-privacy-data-classification.md).

Authorization: the user approved this on 2026-11-23 for synthetic fixtures only, off by default, with a new ADR, an explicit field allowlist, privacy and retention rules, and no payload.

## Built

- Contracts (`packages/contracts/src/mediguard_contracts/dns.py`, `dns_catalog.py`): strict `ZeekDnsQuery` allowlist, reserved-label guard, IDNA and length bounds, `dns_fingerprint_version=1`, label-bounded suffix helper, `DnsIngestRequest` and receipt models, packaged digest-pinned fixtures `dns-v1-positive` (3 rows) and `dns-v1-near-misses` (4 rows). `network.py` is unchanged; a regression test pins the conn `CanonicalEvent` fingerprint and record digest.
- Migration `0046_dns_observations` (head was `0045_pcap_sources`; `codex/mg098-volume` carries its own `0042_identity_retention_approval`, so a rebase there needs a renumber): `workspace_settings.dns_enrichment_enabled`, `sensors.dns_enrichment_opt_in`, `retention_policy_revisions.dns_observation_days`, `baseline_revisions.domain_count` with `baseline_domains`, `dns_observations`, `dns_alerts`, `dns_alert_matches`. Database CHECKs repeat the reserved-name, enum, identity and decision-shape rules. Downgrade refuses while any DNS data, enabled switch, opt-in, retention period or approved domain exists.
- API: `POST /api/v1/ingest/zeek/dns` (sensor bearer, idempotent, 409 while either switch is off, nothing stored or audited on refusal); analyst and administrator reads `GET /api/v1/events/dns`, `/events/dns/{id}`, `/dns/alerts`, `/dns/alerts/{id}`; read-time `observed_names` on event detail; administrator `GET`/`PATCH /api/v1/dns/settings` and `PATCH /api/v1/dns/sensors/{id}`. OpenAPI and the browser client were regenerated (115 operations).
- Baselines: optional `approved_domains` in a publication (omitted means carried forward, explicit list replaces, retirement clears); snapshots return `approved_domains`; configuration-retention erasure removes the rows and zeroes the count.
- Rule: `DNS_SPEC` and `evaluate_dns` in `detection/rules.py`. It is outside the frozen `SPECS` connection catalog and is evaluated in the ingest transaction. One low-severity `dns_alerts` row per device and 300-second bucket with per-observation evidence links; the alert detail shows the rule digest, the approved snapshot and each observation's facts.
- Retention: `dns_observation_days` is in the policy model, view, patch and audit field list (disabled by default). Identity-retention review gains the `dns_evidence` dependency and the commitment includes DNS rows and approved domains.
- Forwarder: `--dns-fixture <id>` (fixture id only, deterministic batch ids, no source session) and `Transport.ingest_dns`.
- Web: administrator panel in Settings (workspace switch and sensor opt-in), DNS-001 alerts and facts panel under Network events, `observed_names` on event detail, approved-domain textarea and review in the baseline editor, domain list in snapshots. All names are rendered as React text inside `<bdi>`; none is parsed as HTML.

## Checks run

- `pytest packages/contracts/tests/test_dns.py`: 33 passed (allowlist, extra-field and non-reserved-TLD rejection, IDNA and length bounds, fingerprint stability, conn id/fingerprint regression pinned to pre-change values, label-boundary suffix matching).
- `pytest apps/api/tests apps/forwarder/tests packages -rf`: 1101 passed, 1 skipped, 3 failed. The 3 are the known base failures in `docs/claude-test-findings/baseline.md` (two `test_openapi_contract` tests, `test_worker_cli`).
- `pytest tests/integration/test_dns_enrichment.py --require-postgres` (test DB 55441): 44 passed. Covers off-by-default refusal storing nothing (also no audit row), sensor opt-in, live sensor refusal, positive fixture and one explainable low alert, near misses (case, trailing dot), sibling-label trick, ambiguous identity, no baseline, no domains, medium identity, replay without duplicates, record conflict, hostile and body-identity rows, viewer 403, unauthenticated 401, analyst/admin reads, CSRF and origin on settings, cross-tenant 404, paging and cursor binding, `observed_names`, settings versioning and audit chain, approved-domain immutability and carry-forward, DB CHECKs, policy-level retention period, migration round trip and downgrade refusal.
- `tests/integration/test_browser_wire_contracts.py` now exercises all 7 new browser operations and validates them in JavaScript: passed.
- `pnpm test:client` 369 passed (new baseline domain tests); `pnpm typecheck`, `pnpm lint`, `pnpm format:check`, `pnpm api:check` current; `ruff check`, `ruff format --check` and `mypy` (210 files) clean.
- `python -m scripts.app_e2e tests/app/dns.spec.ts`: 4 passed (desktop and mobile; viewer denial, default off, enable and opt-in, alert facts rendered literally including a punycode and an underscore name, axe clean, switch turned off again).
- Legacy-schema helpers updated for the new columns: `tests/integration/window_support.py` (excludes `domain_count`), `test_foundation` expected table set (also adds the two retention configuration tables it was already missing), `test_baseline_constraints` (strips `domain_count`), retention/client fixtures (`dns_observation_days`, `observed_names`). `Sensor.dns_enrichment_opt_in` is a deferred server-default column so loads and inserts on older schemas stay valid.
- Failing before and after this change (verified by running the unmodified base commit): `test_event_snapshots` (6), `test_baseline_constraints` (2 upgrade tests), `test_foundation` MG011 table-set and the two MG015 upgrade tests (MG011 now passes after the table-set fix). These are legacy-migration or guard-count drift from the base, not DNS.
- Not run: the full suite (memory pressure; scoped files only), `test_database_recovery`, `test_process_recovery`, `test_postgres_runtime` (spawn their own containers), `pnpm build` (shared `.next` with the UI revamp work), dependency and secret scans.

## Open follow-ups

- Executing a DNS-observation purge (run table, receipts, recovery, restore coverage) is not built. The policy period is stored and audited but nothing consumes it yet.
- DNS-001 alerts are not in the unified alert and incident lists or the incident workflow, and are not AI evidence claims. They have their own read endpoints and a panel.
- Zeek DNS analyzer or SNI on real traffic, live capture and payload inspection stay gated.
- `network_events.source_type` and the retention replay catalogue still do not cover DNS or PCAP rows.
