# Feature plan: F1–F13 (Opus planning pass, 23 Nov 2026)

Status lives in `docs/claude-program.md`. This file holds the design for each item.

## Baseline facts
- **Migration head:** `0041_identity_retention`. New revisions use `NNNN_snake`.
- **Next free ADR:** ADR-0047. ADR-0043 is reserved by doc 108, so don't use it. ADRs are reserved in F order (below).
- **Existing hooks:**
  - `CanonicalEvent.identity_method` already lists `dhcp_lease`/`arp_observation`.
  - `CaptureMode.PCAP_REPLAY` exists. `source_sessions` has CHECK constraints `fixture_only` and `synthetic_only`. `sources/service.py:48` rejects sensors that are not in fixture mode.
  - `scripts/synthetic_pcap.py` and `zeek_verify.py` produce header-only conn.log through `infra/zeek/strict.zeek`.
  - `ai/gemini.py` is a Gemini adapter. `Settings.ai_enabled` raises unconditionally.
  - `sensor_credentials.key_id` exists.
  - The audit chain is `audit/service.py verify_chain`. Retention uses `retention_policy_revisions` with nullable, default-disabled period columns.
- **Cross-cutting rule for every new tenant-owned table:**
  - `(tenant_id, id)` unique constraint and composite FKs
  - a nullable retention column in `retention_policy_revisions`
  - audit on every mutation
  - bounded pages
  - cross-tenant 404 tests
  - role-matrix and CSRF tests

  After API changes, run `mg api-generate` and `api-check`.

## F1: DNS enrichment and DNS-001 (MG-080; FR-022) · ADR-0047 · L
- **Boundary:**
  - Input is synthetic dns.log-shaped JSONL fixtures only. Zeek's DNS analyzer (L7) stays gated.
  - Off by default through the workspace setting `dns_enrichment_enabled=false`, plus a sensor-level opt-in.
  - Query names must end in reserved TLDs (`.test`, `.example`, `.invalid`, `.arpa` for PTR). Any other name is rejected.
- **Contract:** `ZeekDnsQuery` allowlist with:
  - `ts`, `uid`, `id.orig_h`, `id.resp_h`, `id.resp_p`, `proto`
  - `query` (normalized IDNA, at most 253 characters)
  - `qtype_name` in {A, AAAA, CNAME, PTR, SRV}
  - `rcode_name` from an enum
  - `answers`: IP literals only, at most 8

  `extra="forbid"`. Separate `dns_fingerprint_version=1`. The conn CanonicalEvent id and fingerprint stay unchanged.
- **Migration 0046_dns_observations:**
  - `dns_observations`, unique on (tenant_id, sensor_id, fingerprint)
  - workspace column `dns_enrichment_enabled`
  - baseline item kind `approved_domain` (suffix), through the immutable baseline publication (ADR-0016)
  - `dns_observation_days` retention column
- **API:**
  - `POST /api/v1/ingest/zeek/dns`: sensor bearer, idempotent, refuses when disabled
  - `GET /api/v1/events/dns` and `/{id}`: analyst or above
  - read-time `observed_names[]` on event detail, joined by tenant, segment, origin, answer IP and a bounded window
  - forwarder `dns` reader mode
- **Rule DNS-001 v1:** query suffix not in the active domain snapshot. Requires `unambiguous_high_static`. Severity low, evidence confidence high, grouping 300s, positive snapshots as for NET-003.
- **UI:** admin toggle, baseline domain entries, DNS facts on alert detail, literal escaping.
- **Tests:**
  - allowlist and extra-field rejection, non-reserved TLD rejection, IDNA/length, fingerprint stability
  - idempotent replay, disabled refusal, retention purge
  - cross-tenant reads, viewer denied raw names, body `sensor_id` ignored
  - detection positive (unapproved `.test`). Near misses: approved suffix, sibling-label trick, case variant, ambiguous identity, no baseline, replay.
  - browser: toggle, domain, facts, XSS-like name literal, axe
- **Acceptance:** with DNS off, nothing is stored. Conn IDs byte-identical. Privacy section in doc 11.
- **Gated:** Zeek DNS analyzer/SNI, live capture.

## F2: DHCP/ARP passive identity and ID rules (MG-081, MG-098 identity) · ADR-0048 · L
- **Contract:** `PassiveIdentityObservation` (dhcp_lease or arp_observation) from synthetic JSONL. Fields: ts, mac (locally administered `02:` prefix only), ip, lease_seconds (DHCP), segment. Hostname, client-id, vendor class and FQDN are excluded.
- **Migration 0048_passive_identity:**
  - `passive_identity_observations`
  - `device_hardware_bindings`: effective-dated, admin-approved, with revision history
  - `passive_identity_days` retention column
- **Resolver precedence:**
  - static mapping wins
  - bound MAC plus a lease current at event time gives `dhcp_lease`/medium
  - ARP only gives `arp_observation`/low
  - conflicting claims give `unresolved`, with ambiguity recorded

  NET-001 to NET-004 still require `unambiguous_high_static`; their versions don't change.
- **API:**
  - `POST /api/v1/ingest/zeek/identity`
  - `GET /api/v1/identity-observations`
  - admin CRUD for `/api/v1/device-bindings` plus `/revisions`
- **Rules:**
  - ID-001 v1: bound MAC at a new IP. Low; an identity change, not compromise.
  - ID-002 v1: an IP claimed by at least 2 MACs within 60s on the same segment. Medium, evidence medium.
- **UI:** bindings panel, identity-method badge, confidence copy.
- **Tests:**
  - MAC format and prefix, excluded fields
  - effective-dating, late observation, historical revision
  - cross-tenant and cross-segment binding rejected
  - positives for ID-001 and ID-002. Near misses: lease renewal at the same IP, the same MAC on another segment, 60s against 61s, unbound MAC, static override.
  - browser
- **Gated:** Zeek DHCP/ARP analyzers on real traffic, active probing.

## F3: Reviewed synthetic-PCAP source through header-only Zeek (MG-030/031/090; OD-003) · ADR-0049 · M
- **Catalog:** `packages/contracts/.../pcap-v1/catalog.json`, recording generator sha256, PCAP sha256, Zeek runtime digest and expected count. The generator asserts zero TCP/UDP payload.
- **Migration 0045_pcap_sources:**
  - CHECK `source_type IN ('fixture','zeek')`
  - CHECK `provenance IN ('hand_authored_synthetic','reviewed_synthetic_pcap')`
  - `pcap_sha256` and `zeek_runtime_digest`, required for zeek
  - clock basis `zeek_ts`
  - downgrade refuses if any zeek row exists
- **API:** source session `{input_kind:"reviewed_pcap", catalog_id}`, only for `PCAP_REPLAY` sensors. The server takes the digest from the catalog.
- **CLI:** `mg pcap-source <catalog_id>`: strict container, refuses any non-conn log, hands the result to the forwarder. No arbitrary path, interface or script argument.
- **UI:** provenance badge.
- **Tests:**
  - digest mismatch, zero-payload assertion
  - registration, replay, final watermark
  - mode negatives, unknown catalog entry
  - NET-003 positive from S0/REJ. Near miss: 4 failures.
  - extra log file refusal
  - browser badge
- **Gated:** live interface, external PCAP, payload-sentinel probe, MG-107 image findings.

## F4: External AI provider adapter (MG-071/072/073/075; FR-021) · ADR-0050 · M
- **Design:** an `AssistProvider` protocol. Gemini is refactored to implement it, and an OpenAI Responses adapter (strict JSON schema) is added. A mock provider runs as `httpx.MockTransport` and as a local process.
- **Settings:**
  - `ai_provider` none/gemini/openai
  - `ai_model`
  - `ai_key_ref` through F8, repo-local only
  - `ai_review_id`, which must match a committed MG-075 review record
  - fails closed otherwise
- **No migration.** The UI shows "provider: disabled, local".
- **Tests (mock):**
  - timeout, 429, oversize, invalid JSON, injection, fabricated ref, clinical/control text, stale digest
  - no key in health, OpenAPI or logs
  - no environment, global or other-repository reads
  - assistance API with the provider off
- **Gated:** the user's key, MG-075 review, live egress.

## F5: Multi-tenant onboarding (MG-089/094; OD-010) · ADR-0051 · M
- **Design:** an operator CLI only: `mg tenant-onboard` and `mg tenant-suspend`. Onboarding issues a one-time admin bundle (ADR-0015).
- **Migration 0051_tenant_lifecycle:** `tenants.lifecycle_state` and append-only `tenant_lifecycle_events`.
- **Enforcement:** suspension refuses login, ingest and heartbeat, and revokes sessions.
- **API:** `GET /api/v1/tenant`. Admins get `PATCH` on the display name.
- **UI:** tenant profile, suspended screen.
- **Tests:**
  - a cross-tenant sweep over every router endpoint
  - slug collision
  - suspended token and session refused
  - CLI refusal outside the lab
- **Gated:** commercial tenancy and billing.

## F6: Local MFA (TOTP) and OIDC lab (MG-086; NFR-005) · ADR-0052 · L
- **Migration 0052_mfa_oidc:**
  - `user_mfa_factors` (secret encrypted through F8, last step)
  - `mfa_recovery_codes` (hashed)
  - `login_challenges`
  - `tenant_oidc_providers`
  - `user_external_identities`
- **API:**
  - `mfa_required` login challenge and `/auth/mfa/verify`
  - TOTP enroll and confirm
  - factor delete with re-authentication
  - OIDC start and callback (PKCE, state, nonce)
  - admin provider CRUD
  - MFA-required policy
- **Lab:** in-repo mock OIDC issuer, optional pinned Compose IdP.
- **UI:** enrollment (QR, recovery codes), challenge step, OIDC button, providers panel.
- **Tests:**
  - TOTP drift ±1, step replay, brute-force bucket
  - OIDC: issuer, audience or nonce wrong; expired; state mismatch; unmapped role; cross-tenant subject
  - challenge reuse, no session before MFA, CSRF
  - browser
- **Gated:** customer IdP and SAML.

## F7: Sensor mTLS with local CA (MG-087; FR-004) · ADR-0053 · L
- **Lab:** `mg lab-ca` (cryptography) writes keys to the ignored `data/lab-pki`. A pinned loopback TLS proxy verifies client certificates and forwards the fingerprint in an HMAC-signed header.
- **Migration 0053_sensor_certificates:** fingerprint, serial, validity, state, revoked_at. Tenant and sensor come from the row, not the CN.
- **API:**
  - CSR issue (bounded, key-type allowlist)
  - revoke and list
  - a mode requiring both certificate and bearer
- **Forwarder:** client certificate configuration.
- **UI:** certificate list, expiry, revoke.
- **Tests:**
  - expired, not-yet-valid, revoked, foreign-CA, other-tenant
  - forged header from a non-proxy peer, certificate-bearer mismatch
  - rotation overlap, weak or oversize CSR
- **Gated:** customer PKI, HSM, OCSP/CRL.

## F8: Secrets provider (MG-102) · ADR-0054 · M
- **Design:**
  - `SecretSource`: env, file (permission and size checks) and lab-kv (optional pinned OpenBao)
  - `*_ref` URIs
  - key rings via `key_id` for pepper and session-secret rotation with a grace period
- **No migration.**
- **CLI:** `mg secrets-rotate --dry-run/--apply`.
- **Tests:**
  - ref parsing, traversal, world-readable refusal
  - no secret in repr, logs or errors
  - token verifies across rotation; retirement refuses
- **Gated:** managed vault.

## F9: WORM audit anchoring (MG-088; NFR-012) · ADR-0055 · M
- **Lab:** pinned MinIO with object-lock COMPLIANCE mode.
- **Migration 0054_audit_anchors:** append-only.
- **CLI/worker:** `mg audit-anchor` writes signed head JSON and refuses on an invalid chain.
- **API:** `GET /api/v1/audit/anchors`. Verify gains `anchor_status`.
- **UI:** audit anchor status.
- **Tests:**
  - object lock refuses overwrite and delete
  - rewritten or truncated chain detected
  - cross-tenant read
  - outage degrades without blocking ingestion
- **Gated:** independent custody, TSA.

## F10: Off-host backup, DR runbook, measured RPO/RTO (MG-067/103) · ADR-0056 · M
- **No migration.** `mg backup-offhost` and `mg restore-drill` write to a separate lab MinIO bucket.
- **Output:** DR runbook and a measured local RPO/RTO record (p50/p95), labeled local lab only.
- **Tests:** restore into a fresh owned DB with exact comparison and chain check; tampered archive, wrong key and anchor check.
- **Gated:** managed custody, owners, policy, agreed RPO/RTO.

## F11: CMMS/NAC/LLDP synthetic import (MG-085/100) · ADR-0057 · M
- **Inputs:** versioned CSV/JSON file imports only, with no outbound connection and no patient data.
- **Migration 0050_external_imports:**
  - `import_batches`
  - `external_asset_attributes`, effective-dated
  - retention column

  NAC MACs feed F2 binding suggestions, which need admin approval.
- **API:** `POST /api/v1/imports` (dry-run diff), list and detail, `/{id}/apply`.
- **UI:** import wizard.
- **Tests:**
  - CSV injection, oversize
  - duplicate digest idempotent
  - cross-tenant apply, viewer denied
  - a suggestion never changes the resolver without approval
- **Gated:** vendor APIs and contracts.

## F12: Linux appliance packaging and signed update lab (MG-101) · ADR-0058 · M
- **No migration.** OCI bundle with systemd units, signed update manifest (lab key via F8), verify before apply, rollback.
- **Tests:** bad signature, downgrade, tampered artifact, post-update health.
- **Gated:** HA and fleet, capture approval, failover proof.

## F13: Regulatory and QMS docs (MG-104) · ADR-0059 · S
- **Deliverables:** intended-use draft, impact questionnaire, traceability refresh, list of conditional device-side gates.
- Every page says "not assessed; external gate open".

## Execution order
| Step | Item | Migration |
|---|---|---|
| 0, parallel | F13, F4 (key-ref after F8) | none |
| 1 | F8 | none |
| 2 | F3 | 0042 |
| 3 | F1 | 0043 |
| 3b | F1b unified signal alerts (docs/claude-plans/signal-alerts.md) | 0044 |
| 4 | F2 | 0045 |
| 4b | F1c signal-evidence retention | 0046 |
| 5 | F11 | 0047 |
| 6 | F5 | 0048 |
| 7 | F6 | 0049 |
| 8 | F7 | 0050 |
| 9 | F9 | 0051 |
| 10 | F10 | none |
| 11 | F12 | none |

Keep steps 2–9 strictly sequential. Regenerate OpenAPI and the client once per item, in the same commit.

## Risks
1. Codex migration collision: check the `codex/*` heads before each migration; renumber or rebase as needed.
2. DNS/DHCP approval covers synthetic fixture fields only; no Zeek L7 analyzer.
3. Reserved-TLD and local-MAC guards keep real data out.
4. mTLS header forgery: loopback plus HMAC, with negative tests.
5. New pinned images need scan/SBOM; MG-107/111 may block release.
6. Each new retention column needs restore coverage.
7. Defects found by the F5 sweep go to T2; never weaken tests.
8. Keep the AI adapter generic; use a repository-specific key only.


## Revision (24 Nov 2026)
F1b (ADR-0060, migration 0047_signal_alerts) is inserted before F2, and every later migration shifts by one. F2 MUST follow docs/claude-plans/signal-alerts.md "Rules F2 must follow".

Revision 2: F1c takes 0049_signal_evidence_retention, and later migrations shift by one.

F11 shipped as 0050_external_imports (ADR-0057, checkpoint c015); F5 onward keep 0048 and later.
