# Checkpoint 210 - Preview exact identity removal scope

[MG-066](22-issue-backlog.md) | [FR-008/009/014/019 and NFR-011](02-requirements-and-acceptance.md) | [Retention decision](adr/ADR-0045-source-retention-state.md) | [Dashboard approval](209-identity-retention-approval-dashboard.md)

The administrator preview reads the verified approval receipt by its operation ID. The server recomputes the current owned scope and confirms the matching approval, exact review fingerprint, policy version, retention period and clocks. A changed policy or retained identity fact requires a new review. The versioned plan fingerprint binds the complete approval and the ordered field names. The response carries reference IDs and field names. It leaves the reviewed data, approval and audit history intact.

An archived device preview lists the asset tag, name, profile, description and archive rationale for possible removal. The device UUID, tenant, version and creation, update and archive clocks are preserved, along with the typed historical relationships. A source preview lists the complete existing source row for preservation and has an empty removal list. The ordinary expiry and positive-evidence proof both depend on the original replay lineage. The response contains no source field values beyond the plan's identity and approval references.

Devices and Settings expose the read-only preview beside the receipt for the current matching review. The browser validates tenant, identity, policy, review digest and exact field sets. The preview displays a plan fingerprint and indicates that a separate confirmation is required for removal. The route supports GET and exposes no execution capability.

## Verification

- The first native regression reached a valid archived-device approval and failed at the missing preview GET before implementation.

- Eleven warning-strict PostgreSQL tests passed across two focused runs. The six-case wire and approval run passed in 70.73 seconds and covered all 111 generated browser operations. The five preview and positive-erasure cases passed in 170.48 seconds. They confirm stale scope and policy refusal, role and tenant denial, unchanged domain rows, the ordinary source replay fence and the existing verified positive-erasure result.
- All 369 client tests passed. The new check rejects a preview with inconsistent ownership, receipt, policy, field scope or execution capability.
- Six real desktop and mobile browser cases passed in 4.1 minutes with owned cleanup. The archive and source journeys check the rendered exact plan digest, expected field sets, keyboard disclosure, Axe, viewport fit and absence of a preview write. The original source receipt still recovers after a lost response and reload.
- Ruff lint and formatting passed across 364 files, and strict typing passed across 193 sources. Dashboard lint and formatting, contract parity, production build, and both pinned offline API artifacts passed. The wheel and source archive contained byte-identical copies of the preview service and route.
- Exact staged inventory and link and whitespace checks passed. The staged authored-file scan reported zero findings.

## Next MG-066 increment

Freeze the original device fingerprint projection before adding a typed erased-header marker. Retain the device UUID and archive clock for deterministic historical resolution and foreign-key continuity. Keep full device data for the existing create, edit and archive responses. Add a closed erased header for inventory reads and verify Devices, Baselines, and editors can navigate historical references without redisplaying cleared labels from cached client state. Require the database to enforce complete intact content or all five fields cleared. Then bind the erased header, receipt and exact prior proof into recovery before enabling bounded removal. Preserve the existing complete source-row projection for positive-evidence recovery and keep removal of any additional source facts behind explicit proof of compatibility.

Audit lifecycle, managed recovery, full release qualification and protected shared promotion remain open.
