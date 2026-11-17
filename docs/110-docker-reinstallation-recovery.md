# Checkpoint110: Docker reinstallation recovery

The user explicitly requested recreation after reinstalling Docker. The new
engine29.9.3 contains no MediGuard container or named volume. An unrelated MongoDB
container/volume is preserved. C has about89GB free at inspection. No old corrupt
VHD repair, Docker reset, unrelated cleanup or competing daemon is performed.

## Restored environment

The existing Compose files recreate only developer PostgreSQL5432 and isolated
test PostgreSQL55432, both loopback-only, using the unchanged PostgreSQL18.7 image
digest2ea8630df176ad090ec92136dee850397c5af8781e4bcf2e4162593691c61bbc.
Developer uses the new mediguard_mediguard_pgdata named volume; tests use tmpfs.
Both containers report healthy. Existing private configuration is unchanged.

Instead of reseeding, restore the verified checkpoint102 same-user DPAPI archive
into the confirmed empty developer database using atomic pg_restore without clean
or overwrite flags. Decryption stays in memory; no plaintext archive is written.
Archive SHA256 d6de26ace712947a642360d004f761ad1f3794925532b4594da2767baadc04a5
matches the saved receipt. All52 tables/520 rows and recorded indexes/sequences
match exactly before services start. Schema0020_note_formats, audit verification
and Alembic no-drift checks pass. This is point-in-time backup recovery; later
unbacked changes are not proven recovered. Cluster OIDs/roles/physical volume
identity are new and are not claimed to match the lost cluster.

API8000, worker-follow and configured web3001 start through existing mg tasks
with AI disabled. The first doctor check encounters the web's initial compilation;
after an actual successful page request, all13 checks pass. Real admin, analyst
and viewer sign-in/current-role/dashboard/logout checks pass. Admin/analyst event
reads return200, viewer raw-event access403. Real local analyst assistance returns
200, deterministic mode,25353 bytes; no note is saved. Existing private synthetic
credentials are reused in memory, not printed or rewritten. No provider key is
used and no model request is made.

## Implementation resumed

Checkpoint108's51-case native API/bundle/wire run executes:50 pass; the wire journey
fails because its old inventory still expects180 samples after adding a new
request/response pair. Actual complete operation coverage is reached. First update
misses a second exact180 output assertion; the next run validates182 samples with
JavaScript but fails that remaining assertion. Both expectations now correctly
require182; final real wire confirmation passes in23.70s driver. Combined evidence
is50 native passes from the first run plus the corrected wire case, not a claimed
single51-pass run. No validator, role,
concurrency, budget, timeout or operation-coverage assertion is relaxed.

Checkpoint109's23 draft-binding tests and all337 client cases pass. The actual
panel reuses the note dialog, including explicit source review for assisted plain
text and Markdown. Full web typing passes after applying the API's existing
plain-text default to the optional format field; lint passes. Real UI/browser,
keyboard/mobile/Axe, production-build and final checkpoint acceptance remain.

Actual receipts: artifacts/docker-reinstall-compose.json, docker-reinstall-restore.json,
docker-reinstall-services.json, docker-reinstall-live.json and
docker-reinstall-doctor-confirmed.log. Preserve the original failures and source
work. This environment recovery does not close retained image vulnerability,
Zeek, SIEM, provider, capacity, independent or full application release gates.
