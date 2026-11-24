# Checkpoint 213 - Confirm device removal and recover its receipt in Devices

[MG-066 and MG-067](22-issue-backlog.md) | [FR-008/009/014/019 and NFR-009/011](02-requirements-and-acceptance.md) | [Device removal and recovery](212-device-erasure-and-recovery.md)

An administrator can open the current device removal preview and separately confirm clearing its five archived display fields. The confirmation shows the device reference, unique removal operation and exact plan fingerprint. It requires an explicit checkbox. The client rejects a stale plan or authority change before dispatch. The proof and capability originate from the approved server preview. Source previews remain read-only.

The dashboard remembers the operation in the current authenticated session. A delivered reply or an unknown outcome starts an independent receipt read and a fresh device detail read. The display checks the exact approval, operation, actor, version, digest and clocks. It presents success after the matching retained header and durable receipt agree. During an unresolved outcome it hides the previous display fields. A pending attempt is never automatically resubmitted. After reload the administrator can rediscover the verified receipt from the retained device header. A viewer receives the role-masked header and historical navigation.

Scoped invalidation refreshes device detail, inventory pages and the device identity review. Baselines reads the same retained identity and cannot republish or redisplay a cleared selected label after refreshing. The normal screen retains mappings, baseline history, the original device reference and clocks.

## Verification

- All 374 client tests passed. The two new cases check closed confirmation, exact authority and plan binding, independent receipt validation and preservation of all original retained clocks.
- All 12 focused PostgreSQL integration tests passed with warnings treated as errors. The production build regenerated the contract and verified all 113 browser operations.
- Two connected Playwright cases passed on desktop Chromium and mobile Chromium. Both verified exact confirmation, role-masked retained history, one removal write, same-receipt discovery after reload and Axe accessibility. Mobile lost the committed POST response, received one receipt 404, then preserved the original confirmation when the fresh retained header referenced that operation. It recovered the matching receipt without another write.
- Lint, formatting, the final targeted dashboard lint and Playwright TypeScript checks passed. The isolated run used synthetic fixtures and the existing schema 0043. The shared checkout remains at commit 73d00b4 on schema 0030.

## Next MG-066 increment

Proceed with a bounded, administrator-only audit epoch preview over the contiguous verified event sequence. The preview must expose dependent history and use only a prefix whose every entry qualifies at its recorded clock. Keep current audit and retention policy row projections and the oldest portable proof compatible. An additive epoch seal, verified direct and portable recovery, and any later compaction need separate evidence. External anchoring remains MG-088. Rehearse the protected candidate upgrade and continue managed recovery independently of shared promotion. The device removal write remains available in the owned test runtime pending release qualification.
