# ADR-0064 - Product rename: MediGuard to Lumen

- Status - Accepted. Requested by the product owner on 2026-11-30 ("use Lumen product name", full rename).
- Date - 2026-11-30.

## Context

The product needs a distinct name for the QNX Global Hackathon 2026 submission. "MediGuard" is used by several other products. "Guard" also implies protection, which the honest-claims rules forbid (the product produces investigative signals; it does not protect, block or secure anything). The owner chose **Lumen**, which says the product brings visibility and does not intervene.

## Decision

1. **Full rename.** Visible brand, Python distributions and modules (`lumen_api`, `lumen_contracts`, `lumen_runtime`, `lumen_forwarder`), Node packages (`@lumen/*`), environment variables (`LUMEN_*`), Compose project and volume names, database and role names (`lumen_dev`, `lumen_test`, `lumen`), cookie names (`lumen_session`, `__Host-lumen_session`), HTTP headers (`x-lumen-client*`), export filenames, systemd units, skills and active documentation. The rename was done by a reviewed script with the exclusion list below.
2. **Frozen identifiers (deliberately unchanged).** These are protocol or evidence identifiers. Changing them would invalidate existing data or reviewed evidence, so they keep their original spelling:
   - Cryptographic domain-separation labels: `mediguard-key-id`, `mediguard-backup-v1`, and `mediguard-mfa-*` (sealed MFA secrets and off-host backup encryption).
   - Signed artifact kinds: `mediguard.audit-anchor` (WORM anchors already locked in the lab bucket) and `mediguard.appliance-update` (signed manifests).
   - Reviewed Zeek image tags `mediguard-zeek*:<tag>` and everything under `infra/zeek/` (digest-pinned review records). Also every Zeek build input pinned by `infra/zeek/source.lock.json`: the `tests/*regression*` sources, the `+mediguard2` repackaged Debian version, and the `mediguard:` SBOM property names emitted by `scripts/generate_zeek_sbom.py`. Python imports in those scripts use the new module names.
   - Historical evidence: `docs/claude-test-findings/`, `docs/parallel/` and checkpoint records `docs/cNNN-*.md`. They record commands as they actually ran.
   - The user-supplied reference `references/mediguard-dashboard.html` and the repository's filesystem path.
3. **Data.** Database, role and volume names changed, so the renamed lab starts on a fresh Compose volume and is re-seeded with `seed-demo` and `seed-demo-scenario`. The old volume is kept, never deleted. Sessions issued under the old cookie name are not carried over. A new audit-anchor bucket name is used because the old WORM bucket holds anchors from the earlier chain.

## Consequences

- A label version bump (for example `lumen-backup-v2`, with read support for v1) can retire the frozen labels later. Nothing requires it now.
- Older records still say MediGuard. `docs/README.md` notes the former name.
- No product boundary changes. Agentless metadata monitoring, no payloads, synthetic data only, no control actions.
