# c006 - Reviewed synthetic-PCAP source (F3; MG-030/031/090; OD-003; ADR-0049)

Scope: a catalogued synthetic PCAP can become a registered source session for `pcap_replay` sensors, with server-derived digests, header-only Zeek evidence and a provenance badge. Live capture, external PCAPs and payload inspection remain forbidden or gated. See [ADR-0049](adr/ADR-0049-reviewed-synthetic-pcap-source.md).

## Built

- `scripts/synthetic_pcap_failures.py`: S0/REJ failure captures and `assert_zero_payload`. `scripts/synthetic_pcap.py` is untouched, so the reviewed Zeek manifest digest is unchanged.
- `scripts/pcap_catalog_build.py` (`--check` for drift) writes `packages/contracts/.../fixtures/pcap-v1/catalog.json` and copies the native Zeek 9.0.1 conn logs for `header` and `matrix` (digests verified against `data/fixtures/zeek-9.0.1/manifest.json`).
- `mediguard_contracts/pcap_catalog.py`: strict catalog contracts, digest and header-only checks, `reviewed_pcap_input`, `approved_pcaps`.
- Migration `0045_pcap_sources` (head was `0041_identity_retention`, no other 0042 existed): `pcap_sha256`, `zeek_runtime_digest`, widened source-type/provenance/clock CHECKs, provenance binding CHECK. Downgrade refuses while a zeek source or `zeek_ts` completion exists.
- API: `POST /api/v1/sensor/source-sessions` accepts `PcapSourceRegister` (`input_kind`, `catalog_id`); `GET /sensor/source-inputs` lists `pcap_inputs` only to `pcap_replay` sensors; `SensorView.source_provenance`. Ingestion verifies rows against the catalog; completion writes `clock_basis=zeek_ts`.
- Forwarder: `--pcap-catalog <id>` and `Forwarder(reviewed_pcap=True)`; the registration body carries no digest.
- `scripts/mg.py pcap-source <catalog_id>` / `scripts/pcap_source.py`: id-only; rebuilds and checks the PCAP, runs the pinned strict container, refuses any non-conn log, then hands off.
- Web: provenance badge in the sensor list card and detail.

## Checks run

- `pytest packages/contracts/tests/test_pcap_catalog.py tests/test_pcap_source_cli.py`: passed (22).
- `pytest tests/integration/test_pcap_sources.py --require-postgres` (test DB 55441): 19 passed. Covers registration, replay, idempotent receipt, final watermark and `zeek_ts`, catalog digest drift, sensor-mode negatives (fixture, live), unknown, unreviewed and malformed catalog ids, forged-digest bodies, provenance CHECKs, migration preservation and downgrade refusal, sensor provenance view, cross-sensor 404, NET-003 positive (6 failures, 2 matches, 1 alert) and near miss (4 failures, 0 matches).
- Gates: `ruff check`/`format --check`, `mypy` (202 files) clean; `pnpm api:generate`, `pnpm api:check` current; `pnpm typecheck`, `pnpm test:client` passed.
- Broader pytest: apps, packages, local-task tests 750 passed; one failure `test_openapi_contract.py::test_checked_schema_matches_current_factory_and_all_operations_classified` (counts 117 vs 105 operations; this change adds no operation, so it is the same pre-existing drift as the known openapi failure). Known pre-existing: `test_machine_expiry_is_documented_only_on_source_bound_operations`, `test_worker_cli follow_rotates`.

## Not executed natively (gated)

- The pinned `zeek/zeek:9.0.1` image is not present on this machine, so `mg pcap-source` was exercised only to its refusal (`pinned_image_required`). No Zeek run was made here. The existing native `header`/`matrix` conn logs (produced earlier by the real generator through the pinned image) back the catalog; the generator output digests still equal their recorded input digests.
- `failures` and `failure-near-miss` captures are catalogued without Zeek output and are not registrable. NET-003 tests use a temporary catalog wrapping hand-authored conn.log content (labelled as a test double), not Zeek output.
- Payload-sentinel probe, live capture, external PCAPs, MG-107 image findings: not run, still gated.
- Browser/app spec for the badge was not run (the `tests/app` stack was not started).

## Limits and follow-ups

- Events still carry `source_type=fixture` / `registered_fixture`; provenance is on the source session.
- Retention replay catalogue does not yet include PCAP entries.
- Run `mg zeek-verify` and `mg pcap-source` natively once the image is available, then add native outputs for the failure captures.
