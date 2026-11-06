# Baseline approval workspace increment

Status: local increment acceptance passed, based on 5877808. MG-040/055/094;
FR-009/014/018/019/020, NFR-003/004/005/006/007/012. Uses accepted
[ADR-0016](adr/ADR-0016-immutable-scoped-baseline-publication.md),
ADR-0011/0017/0018 and the existing 64-operation contract. No new collection,
provider, schema, dependency or product-boundary change is proposed.

Inspected clean Git state, AGENTS/state/roadmap/backlog, scope/requirements,
product/design/UI/references, actual baseline schemas/routes/publication/history,
inventory/session/client/generated validators, browser fixture and migration
0017. Current environment/service doctor passes. Use project feature-plan,
implementation/UI/database-auth skills. Full feature commitments remain required.

User outcome: all roles browse device/segment effective and historical approved
policy from a dedicated Baselines screen or existing device detail. Current
administrators can draft and review a complete latest-publication snapshot,
including explicit peer inventory annotations, device-wide/peer-specific service
scope, transport/port/service labels, owner, rationale, UTC scheduling/expiry,
empty active policy and explicit empty retirement. Historical alerts retain
their original evidence and baseline references. No automatic learning/approval
or device action occurs.

Implementation order:

1. Typed bounded draft/validation and immutable review payload using existing
   generated request validators; preserve explicit port zero and protocol-only
   semantics, optional inventory annotations and service scopes.
2. Actual paginated device/owner selectors, latest-publication loader (which may
   differ from the currently effective revision), accessible editor and explicit
   review/approval. Server remains authoritative for current roles, tenant,
   owner, dates, duplicates, archival and concurrent versions.
3. Integrate dedicated Baselines navigation and existing device policy context,
   historical owner/reference display and real current-state reconciliation.
4. Verify real PostgreSQL/browser positive/empty/scheduled/retirement/history,
   conflict/post-commit-loss/no-retry, read errors, role/session, safe text,
   keyboard/Axe/mobile and historical evidence preservation; run relevant static,
   client/Python regression, build/security gates and commit the accepted slice.

Baseline publication has optimistic concurrency, not the human-workflow
operation receipt protocol. Once sent, an uncertain or conflicting publication
must not be retried automatically or offered as an identical idempotent retry.
Freeze the reviewed payload, prevent duplicate submits and require a new current
read before another draft. Failed reads never initialize an empty replacement.
The latest published revision supplies edits; a future version must not be
silently overwritten by copying an older currently effective snapshot. Removed
peers cannot silently widen their service scope to device-wide. Review makes
retirement/empty snapshots, scope, times and ownership explicit.

No backend change/migration is expected. If actual contracts cannot support a
required behavior, implement its dependency before exposing a misleading UI.
Preserve existing bytes/fixtures and all earlier browser journeys. Mapping,
sensor credentials/registration, users/audit/settings, native/scenario/capacity/
restore/release and all retained P1/P2 work remain after this increment.

The plan above was implemented in this checkpoint. Actual evidence below
supports this baseline UI increment, not full sprint or application completion.

## Observed implementation and diagnostic evidence

Typed `baseline-draft.ts`, `baseline-editor.tsx` and `baselines.tsx` now provide
the actual workflow. Existing device-detail policy reads/history remain and gain
owner/recorded time/peer annotation facts and administrator entry points.
Navigation includes a real Baselines screen for every browser role. The light
editor scrolls within its viewport and stacks rows at narrow widths.

All **108 client tests** pass, including 18 new draft/receipt cases: explicit
port 0/65535, protocol-only tuples, full immutable drafts without aliases,
peer-removal scope safety, empty active versus retirement, microsecond scheduling,
invalid calendar/IP/reference/label rejection through generated validators,
duplicates/bounds, canonical IP receipt comparison and wrong actor/tenant/parent/
version/owner/content rejection. Server-side canonical duplicate/owner/time and
authorization behavior remains authoritative. All **42 actual PG baseline API/
history/constraint cases pass in 80.23s**. Corrected frontend types/lint pass.

The first static attempt caught an unknown React child and mutation of passed
refs. A boolean error guard and parent-owned begin/finish callbacks fix those
without disabling lint rules. The first targeted browser run was 6 pass/6 fail
in 42.1s because new fixture tags used lowercase; fixed the test inputs to the
existing uppercase API contract. The next run was 10 pass/2 fail in 55.8s:
retirement correctly retains its selected immutable revision while reporting a
not-configured/retired gap. Corrected the assertion to check that exact revision
and gap instead of incorrectly expecting null. The full combined suite then
passed **46 cases in 2.7m**, with all prior 34 analyst/inventory cases retained.

Subsequent review added explicit fresh device/segment names and archive checks
before allowing the form, including the case where a device is archived after
selection. Failed required scope metadata must never produce an empty draft.
Review explicitly explains empty-active approvals and superseded scheduling;
approved history shows peer inventory annotations. The initial-creation response
also requires a fresh device/segment read to confirm its unknown parent ID before
displaying acknowledgement history. A schema-valid corrupted parent response is
classified uncertain after a real committed write, with no retry.


## Final acceptance and limitations

| Actual check | Observed evidence |
|---|---|
| `python -m scripts.app_e2e` | **48 passed in 2.8m**, zero retries, all prior 34 cases retained; owned resources cleaned |
| Final spacing-only confirmation: `python -m scripts.app_e2e baselines.spec.ts` | **14 passed in 1.3m**, including Axe/keyboard/mobile and scope/archive/uncertain-write paths |
| `pnpm test:client` | **108 passed**, including 18 new draft/receipt cases and application test types |
| `pytest tests/integration/test_baseline_api.py tests/integration/test_baseline_history.py tests/integration/test_baseline_constraints.py --require-postgres -q` | **42 passed in 80.23s** |
| Frontend types/lint/format and final `pnpm build` | Pass; generated contract drift check and prototype sync pass |
| Python lint/format/mypy | Pass, **200 files / 118 strict sources** |
| Locked Python and pnpm dependency audits | No known vulnerabilities; container image blocker remains distinct |
| Source secret scan | **459 text files / zero findings** |
| Exact preservation / inventory / links | **188 protected files** identical to 5877808; **465 entries / 81 valid targets** |
| Environment with services | All **13 doctor checks** pass; existing normal DB stays migration0017 |

The 48-case run covers the final publication logic. The only subsequent product
change was action-row spacing found during visual review; the final 14-case run
verifies the affected desktop/mobile UI after that fix. Scope, review and history
screens were visually reviewed, including the full mobile scope and independently
scrollable approval controls. Six explicit synthetic screenshots are preserved
in `artifacts/baseline-accepted-visuals`. This is finite Chromium/Axe/keyboard
coverage, not a claim about every assistive technology or deployed environment.

No backend, contract, fixture, migration, lock, transport or test-producer source
changed. The existing full 941 Python cases were not rerun in this UI-only
increment; current 42 PG baseline results and exact unchanged-source proof
supplement earlier full/non-PG/scenario evidence in state. Production-scale
capacity, full native source/lifecycle/scenarios, restore, independent assurance
and release acceptance remain required. Existing Zeek image/payload authorization,
optional-provider/key and production/retained-feature gates remain open.

Changed files: three new baseline modules, shared editor CSS, navigation and
existing device/policy detail, one browser suite and one typed client test module,
client test command, source inventory, UI/API/ADR/roadmap/backlog/traceability/risk
and state records. Original references and labelled prototype stay intact and
reuse unchanged tokens/icons/font. No provider credential, AI request,
real traffic, packet payload, clinical action, push or deployment was used.
Next IDs: MG-023/024/025/026/052/056/094, then MG-060-067/093/099 and all retained
P1/P2 issues. No risk, full sprint or application is marked complete here.
