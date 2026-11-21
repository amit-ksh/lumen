# Checkpoint 165 - Exact connection volume publication

[MG-098](22-issue-backlog.md) · [FR-014/018/019 and NFR-003/006](02-requirements-and-acceptance.md) · [ADR-0046](adr/ADR-0046-approved-connection-volume.md)

## Publication contract

The schema 0031 branch accepts `connection_byte_limit` in the existing administrator baseline publication. Send a positive canonical decimal string from `"1"` through `"9223372036854775807"`, or null to disable. The field uses the existing exact counter text convention. Integer JSON values, signs, leading zeroes, exponents, fractional strings, whitespace and out-of-range values are rejected with the fixed validation envelope.

For an active revision, an omitted field inherits the limit of the expected current revision. The tenant writer lock and existing expected-version check protect that inheritance from concurrent publications. A new baseline starts with null. A retired revision has null and rejects an explicit non-null limit. Each old revision retains its approved value after later edits or disabling.

Current, history and detail reads return the limit as exact decimal text. Both the value above JavaScript's safe integer range and the signed 64-bit maximum round-trip through the normal API and PostgreSQL. Generated browser contracts describe the field. [Schemas](../apps/api/src/mediguard_api/baselines/schemas.py) · [Publication service](../apps/api/src/mediguard_api/baselines/service.py)

## Test through the ordinary API

Use an owned synthetic schema 0031 lab and its authenticated administrator session. Publish at `POST /api/v1/devices/{device_id}/baseline/revisions?capture_segment_id={segment_id}`, using the normal Origin and CSRF proof. Supply the expected version, rationale and complete peer/service arrays. Add `"connection_byte_limit":"1000000"`. Expect HTTP 201 and that exact string in the revision.

Read the current baseline and the original revision. Publish a new active revision omitting the field and verify that it still contains `"1000000"`. Publish another revision with `"connection_byte_limit":null` and verify that the original two revisions retain their earlier limits. A stale expected version returns HTTP 409. Analyst and viewer publication returns 403. Foreign-tenant publication and original-revision lookup return 404.

The complete deterministic rule, task dispatch, evidence, dashboard field and scenario acceptance continue under the [volume plan](mg098-connection-volume-plan.md). The shared developer demo runs the separately verified schema 0030 retirement implementation.

## Verification

Before implementation, the new normal publication failed with the safe `invalid_request` response. All five new PostgreSQL API cases passed in 14.99 seconds after implementation. They cover exact decimal values, inherited limits, explicit disabling, immutable history, stale publication, invalid inputs and current role/tenant denial.

All 351 client tests passed after the official API generators updated the checked schema, TypeScript and wire validators. OpenAPI and all 96 browser operations matched. All five OpenAPI classification tests passed in 34.47 seconds. The API wheel and source archive built with the pinned offline backend.

Both existing connected desktop/mobile baseline journeys passed in 1.6 minutes. They verified publication, retirement, reactivation, history, keyboard operation, safe labels and accessibility through the regenerated wire validators. Visual inspection confirmed the approval scope and facts in the captured desktop and mobile views. The optimized production web build passed with Node 24.22.2 and pnpm 10.33.4. Ruff passed on the Python sources and reported 592 formatted files. Strict mypy passed on 177 sources.

The complete affected PostgreSQL regression passed all 69 cases in 257.58 seconds, including baseline publication, history, constraints and both historical source upgrades.

The staged whitespace check passed, all 13 changed local Markdown links resolved and the local secret scan found zero findings across the 13 complete checkpoint paths, including the generated wire validators.

## Next

Implement NET-004 task selection from the original event's immutable baseline revision, with historical source completeness preserved. Complete the original counter evidence, dashboard review field, regression scenarios and recovery acceptance before the volume feature's final acceptance. Later MG-066 lifecycles, managed recovery under MG-067/103 and all release gates remain open.
