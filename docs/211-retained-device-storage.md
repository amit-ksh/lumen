# Checkpoint 211 - Retain archived identity after device content erasure

[MG-066](22-issue-backlog.md) | [FR-008/009/014/019 and NFR-011](02-requirements-and-acceptance.md) | [Retention decision](adr/ADR-0045-source-retention-state.md) | [Removal preview](210-identity-erasure-preview.md)

Migration 0043 adds an erased-device marker and a typed receipt linked to the same tenant, device, approval and audit entry. The receipt and header reference each other. A deferred reference lets one transaction write both and rejects an unpaired receipt at commit. The shape constraint requires complete intact inventory content or an archived header with all five display fields cleared. The device UUID and original clocks remain available to historical joins and the resolver. An erased asset tag is released from the tenant uniqueness constraint.

The v1 device review commits to an explicit list of the original columns. Adding the marker leaves existing intact fingerprints, verified receipts, removal previews and portable format 14 evidence stable. Completed sources retain their original projection and replay proofs. Recovery refuses erased device history until an exact device receipt and retained-header proof can be captured and verified. Downgrade refuses any marker, receipt or associated audit history.

Inventory GET responses carry either the existing full device or a closed erased header. The header identifies the retained device and original clocks. Only administrators see its erasure operation ID. Device writes preserve the existing response shape and archived-root protections. The read-only erased identity review exposes historical approval references and cannot authorize another review or removal preview.

Devices and Baselines support the retained header. Baseline selection stores the UUID and uses a fresh owned device read for the selected label. Editing remains restricted to intact eligible inventory. The audit schema and browser require the typed device-erasure action, resource and digest to agree.

## Verification

- The first round-trip retained the legacy fingerprint and exposed SQLAlchemy metadata table ordering for the reciprocal foreign keys. The final ORM model marks the emitted-later reference with use_alter. The database still enforces both references.

- The final warning-strict PostgreSQL run passed 24 cases in 137.04 seconds. It covers original full-row and frozen fingerprint equality across 0042 and 0043, format 14 compatibility for intact rows, all 111 generated browser operations including real mixed inventory and typed audit payloads, same-device approval constraints, preserved historical resolution, role masking, and refused erased-state recovery and downgrade.
- The older rollback regression exposed an incomplete 0020 test projection. Adding the later tables and marker columns to the projection exclusion restored the original assertion. All three warning-strict rollback and downgrade checks passed in 13.01 seconds, with 26 deselected.
- All 372 client tests passed. Ruff lint and formatting passed across 366 files, and strict Python typing passed across 193 sources. Full dashboard lint and formatting, generated contract parity and the pinned production build passed after restarting only when the earlier process handle and live process were gone. The offline API distributions contained the exact 11 changed runtime modules. The source archive included the exact migration.
- The exact 44-file staged inventory passed the whitespace and Markdown link checks. The 41 authored paths reported zero secret findings.

- The final sequential browser run passed all six desktop and mobile cases in 29.3 seconds with owned cleanup. It exercises the viewer and paginated baseline journeys and a synthetic full-to-erased response transition. It checks historical navigation, editor guards, the fresh Baselines label, keyboard access, Axe and viewport fit. The PostgreSQL wire run separately checks the actual erased server payload. The first browser attempt exposed fixture response framing, which was corrected. An overlapping production build cleared the nested browser build directory on the next attempt. Running after the production build finished resolved that collision.

## Next MG-066 increment

Implement the exact device removal execution receipt and recovery format. Recompute the approved preview under the tenant writer lock, check current dependencies and operator authority, and verify the original field digest, retained header and audit together. Keep the current application free of a device removal write route until the proof can be recovered. Qualification of protected shared promotion, managed recovery and audit lifecycle remains open.
