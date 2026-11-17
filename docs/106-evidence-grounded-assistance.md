# Checkpoint106: Evidence-grounded optional assistance

Status: locally verified backend increment; final staged checkpoint commit follows. External enablement and full application acceptance remain open.
Base f1c754b. Retain the complete application goal and every original feature/gate.

## Scope and requirements

Implement the MG-071/072/073 backend increment under FR-021, NFR-003/004/010,
ADR-0005/0008/0040 and [ADR-0042](adr/ADR-0042-evidence-grounded-assistance.md).
Keep MG-074 real human-review API/UI and MG-075 provider enablement/governance
explicitly retained. No public route, settings key field, credential loader,
database schema, detection predicate, clinical action or external enablement.

The user's Gemini preference and no-questions instruction authorize ordinary
local design/implementation decisions. They do not approve provider/model/data/
region/retention terms, a live request or use of an existing key. No stored key
is read. All transport tests use generated fictional secrets and a mock HTTP
transport; existing AI_ENABLED=true rejection remains in every environment.

User outcomes retained: factual summaries, original deterministic-rule
explanations, explicitly labelled hypotheses, missing-evidence statements, safe
read-only checks and a draft for human editing. Models curate supported claims
and their order; the application validates every value/reference and renders
the final words. Arbitrary model prose is never treated as verified evidence.
The human can later review/edit a draft through the ordinary incident workflow.

## Inspected context and important constraints

Read AGENTS, state/roadmap/backlog, scope/requirements/privacy/AI specifications,
ADRs, actual BundleFacts graph/projections, existing synthetic evidence fixtures,
the pinned httpx0.28.1 transport already used by the forwarder, package manifests,
migration0020 and current services/tests. The existing authenticated evidence
transaction holds authority/head locks and has a5s timeout: it cannot enclose a
remote model wait. This increment is independent of that transaction. Later API
integration must finish prepare/auth, wait outside SQL, then reauthorize and
compare a newly prepared digest before delivery. Never manually commit a FastAPI
dependency or duplicate current session/tenant/CSRF logic.

Official provider sources inspected17November2026:

- [generateContent REST endpoint](https://aistudio.google.com/api-reference/generate-content/generate-content).
- [Generation fields and response](https://aistudio.google.com/api-reference/generate-content).
- [Structured output limits](https://aistudio.google.com/docs/structured-output).
- [Explicit key and header guidance](https://aistudio.google.com/docs/api-key).
- [Current provider terms](https://aistudio.google.com/docs/terms).

The API documents a fixed HTTPS generateContent path and JSON output options.
Structured decoding is not semantic verification; some constraints are ignored
by the provider. Existing httpx is reused, without an SDK or ambient credential
discovery. The exact model is an explicit future reviewed input, with no guessed
default or availability claim. Response model identity must equal that pin.

Provider review remains material: current terms restrict clinical/medical-
regulatory uses, and unpaid-service inputs/outputs may be used for improvement
and human review. A synthetic nonclinical security lab does not establish terms
acceptance for a hospital deployment. Record actual intended-use applicability,
account tier, model/version, location, retention/abuse handling, disclosure scope
and explicit repository credential source before any enablement. This is not
legal, provider or release approval.

## Chosen design and alternatives

Use the existing Pydantic models, explicit curated facts, standard asyncio
deadline and pinned httpx. Do not add a provider SDK with automatic ambient key
discovery. Open-ended model prose followed by a keyword/number filter cannot
establish factual or clinical safety. Instead, accept structured cited claims,
validate them against the exact digest/graph and render source facts and vetted
hypothesis/check phrases. This retains all assistance outcomes while making
unsupported words and actions unrepresentable in accepted output. These are the
agent's engineering decisions under the user's routine-choice authorization.

New files: ai/claims.py, ai/assistant.py and ai/gemini.py, with three corresponding
unit suites. Declare the already-pinned httpx0.28.1 as an API runtime dependency
through the maintained uv generator; no new workspace package/version is needed.
Do not change the existing evidence schemas or broaden their private data class.

### Input and candidate contract

Accept exact BundleFacts only, revalidate copied/nested models, reject extra
fields/untyped input and bound canonical bytes before transport. Never accept
EvidenceBundle, local UUID navigation, raw addresses, notes, names, credentials,
ORM models or the OCSF/ECS retained projection as model evidence.

Candidate v1 carries the exact facts digest, at most20 scalar observations
(reference/field/exact value),5 original rule-explanation references,5 supported
hypotheses,5 missing-evidence selections and5 read-only checks. Reject duplicate
JSON keys, nonfinite numbers, invalid UTF-8, malformed/oversized documents,
unknown fields/refs, cross-case digests, type coercion, invented values, unsafe
free text/actions and unsupported code/reference combinations. All represented
alerts require one original explanation; multiple explanations cannot hide or
duplicate an alert. NET-003 explanations cite the actual original window;
SYS-001 cites the recorded contact-gap episode, never device compromise.

The renderer always includes all selected alert rule/severity/identity/evidence
categories and truthful sampling/gap context, independent of model prioritization.
Hypotheses remain unverified with reasons and citations, without probabilities.
Suggested checks are a closed read-only set. Summary/draft text is generated from
these verified facts/phrases, not copied from model prose. AI-assisted and local
deterministic modes have distinct labels; the entire result is byte bounded.

### Optional transport and fallback

Gemini accepts an explicit SecretStr and exact model identifier, never environment
or credential-store discovery. Construct an owned client with trust_env=false,
redirects disabled, no cookies/tools/files/cache/history, HTTPS verification and
one connection. Send the key only in x-goog-api-key, never the URL/body. Only
minimized facts/digest and a fixed policy/schema enter a bounded JSON request.

Bound request512KiB, raw response64KiB, candidate32KiB and total network wait20s.
Use identity encoding and raw streaming; reject compressed, malformed, incomplete,
blocked, tool/nontext, multiple-candidate, wrong-version and invalid responses.
No automatic retry. Redact exceptions and never log request/response bodies,
credentials or raw provider errors. Enforce deadline during headers and body
streaming; close owned resources after errors/cancellation.

No provider configured means immediate deterministic explanation with zero
transport work. Provider timeout,429, outage, oversized/unsafe/unsupported/stale
output produce the same current-evidence explanation with a safe reason code.
Never return a partial rejected candidate or change a domain record. Invalid
evidence itself fails closed; it cannot become a plausible fallback.

## Implementation and acceptance plan

1. Record clean source/private/stash/services. Add meaningful missing-feature
   tests and observe their actual RED before installing the new modules.
2. Implement strict candidate/fact validation with original match/window/episode
   semantics. Cover all rules, empty/mixed/sampled bundles, exact scalar types,
   foreign/stale refs and invalid copied models.
3. Implement deterministic rendering and asynchronous optional assistance, then
   the actual Gemini request/response adapter using injected synthetic transport.
   Test complete mock-HTTP request through validation/rendering, plus all failure
   and cancellation paths. Prove no keys/private map/human text enter evidence.
4. Add adversarial injection/hallucination/control/clinical strings and verify
   rejection/fallback with no echo, model action or domain mutation. Test hard
   timeout across delayed headers/dribbling body and actual byte boundaries.
5. Run broad non-PostgreSQL functional, static/types, configuration/no-ambient-key,
   unchanged OpenAPI/client, dependency/secret and production package gates.
   Verify installed module/package identity and original source/private/stash.
6. One fresh-context whole-feature review, one meaningful fix pass for important
   findings, then final scoped confirmation. Record deferred minors/limits and
   update risk/AI/governance/traceability/roadmap/state/inventory before committing.

No observed result is inferred here. UI/auth split, local credential resolution,
live model conformance and provider governance remain future explicit evidence.
Release image/Zeek/load, customer/independent and every retained feature gate stay.


## Actual progress before whole-feature review

Initial two missing-feature tests fail before module installation: real unsupported-
claim validation and complete synthetic HTTP-to-rendering journey,2 failures1.70s.
Initial2 then68 targeted cases pass. The expanded synthetic protocol run records
91 passes/one oversize-category failure before its correction: a provider text
character limit classified oversize as malformed before the actual candidate byte
check. The wire-size envelope stays64KiB and explicit candidate UTF-8 cap32KiB;
text validation is bounded by the envelope so the explicit byte check supplies
its correct too_large reason. Full109 then114 assistance cases pass after added
boundary/redaction checks. An empty-case test's unconditional nonempty assertion
was also corrected; it was a test mistake, not a production defect.

Latest targeted evidence:123 assistance cases plus28 original AI configuration/
no-ambient-key cases pass151/151 in45.28s, no skips. This includes otherwise-valid
JSON duplicate keys, exact byte/count boundaries, strict scalar values, all four
original rule explanations, empty/mixed/sampled facts, invalid copied models,
clinical/control/injection rejection, supported labelled hypotheses, wrong model,
error-body nonreads, stream cleanup, bounded header/dribble timeout, caller cancel,
explicit fictional-key use and synthetic ambient proxy/credential isolation.

The six new files are formatted/lint-clean and three modules strictly typecheck.
An initial mypy local-loop variable type reuse was fixed without casts/ignores;
long strings were wrapped without changing accepted checks. The maintained uv
command declares existing httpx0.28.1 in API runtime metadata. All86 package
identities/versions and85 other records are unchanged; zero new packages. No
settings/key loader/SDK/default model/public API is introduced. Normal locked
offline sync succeeds; its cross-drive hardlink fallback warning does not change
installed identities or justify a global tool/environment modification.

Review candidate freezes525 source inputs. Whole functional/static/API/client/
package/audit/fresh-review evidence remains pending. Do not infer acceptance from
151 scoped cases or count a synthetic transport as a live provider request.

## Review, final correction and current verification

One fresh-context read-only whole-feature reviewer inspected the six new source/
test files, dependency wiring, contracts and design. It returned zero Critical,
Important or Minor findings requiring a change. Its attempted runtime probe was
denied by the sandbox before execution; review is independent source inspection,
not independent test execution. No second reviewer or review cycle was requested.

The executor explicitly rules on the eight considered review concerns:

| Concern | Ruling and cost if wrong |
|---|---|
| Future endpoint authentication, CSRF, tenant and post-wait authorization | Retain MG-074. There is no new route now. An incorrect future implementation could disclose stale or unauthorized case facts. |
| Waiting while SQL/authority locks are held | Retain MG-074 prepare/wait/revalidate split. This module has no database access or production caller. A wrong integration could exhaust locks or publish stale results. |
| Human review/edit/save and accessible browser flow | Retain MG-074. Backend drafts do not satisfy UI acceptance. A wrong completion claim could bypass the human decision or strand keyboard users. |
| Real model availability, schema acceptance and returned identity | Retain reviewed live conformance under MG-071/075. Mock transport is protocol evidence only. A wrong assumption could make the configured provider unusable. |
| Credential source, intended use, tier, location, retention and audited egress | Retain MG-075 and current disabled configuration. A wrong approval assumption could disclose sensitive metadata or violate provider conditions. |
| Nonsynthetic, clinical, control or device-internal scope | Existing prohibitions and conditional approval gates remain. A wrong interpretation could introduce unsafe or unauthorized product behavior. |
| Digest as provenance or authorization | Digest proves agreement with the supplied bounded facts, not independent authority. Trusted backend facts remain a caller contract. Confusing these could accept privileged tampering or foreign input. |
| Native/browser/load/images/Zeek/fresh-machine/independent release | Retain applicable full release gates, including MG-099/107/109. Unit/package results cannot replace them. A wrong waiver could release unqualified behavior or vulnerable images. |

A later executor inspection found a credential-placement edge case: an explicit
opaque key could also be a substring of the model URL or JSON schema/body. Two
synthetic end-to-end cases first failed because their request reached the mock
transport. The adapter now rejects that configuration before constructing the
client. The full153 assistance/configuration cases then pass with zero skips;
the retained JUnit reports38.485s. No real key or provider request was involved.
The final525-source snapshot differs from the review snapshot only in the
adapter and its two additional regression cases.

The initial package command was rejected before execution by automatic approval
review because of a usage limit. A later clock reading after the stated reset
allowed the ordinary approval path to run successfully; no bypass was used.

Final corrected-source broad regression:978 passed,895 PostgreSQL/capacity cases
explicitly deselected, zero failures/errors/skips and warnings treated as errors.
Pytest reports130.43s, driver135.24s; all525 frozen source inputs match. Earlier
976-case evidence is retained for its earlier source and is not final-source
proof. Whole Python lint/format280 files and strict154-source typing pass.
OpenAPI remains77 paths/68 browser operations. One mistyped Python client-script
command failed before checking anything; the corrected pinned-Node generation
check passes22.35s. Neither source nor assertions were changed for that command.

All three Python packages build offline. The hashed full-workspace export audits
79 public package versions with zero findings/skips in7.36s. The lock comparison
preserves all86 package identities/versions and85 other package records; only
the API's existing httpx runtime declaration changes. API-only production and
fresh installed-wheel/source-archive acceptance are recorded below when complete.

## Parallel ownership, schedules and retained release target

The separate Sol High chat owns MG-084 on its isolated branch from f1c754b;
this primary checkout owns AI and application-wide qualification. No concurrent
MG-084 implementation or shared service changes occur here. Its trusted relay
records the user's local synthetic-lab demo target. This does not remove retained
P1/P2 features or waive applicable security, image, recovery, capacity, native,
browser, accessibility, provenance or independent acceptance gates.

Both previously absent daily schedules were restored through the app automation
tool and their actual saved records verified ACTIVE: resume-mediguard-implementation
targets the primary chat; resume-mediguard-adapters targets the isolated SIEM chat.
Both run05:00 Asia/Calcutta, resume only unfinished idle work, respect later stops
and avoid duplicating active work. The side prompt reflects MG-084 rather than
reopening accepted MG-083. Scheduling cannot reset limits or guarantee availability.

## Installed package acceptance

The API wheel has125 members and122 source modules, every module byte identical
to the final source, with a clean archive CRC and explicit httpx0.28.1 runtime
metadata. Its SHA256 is
c8bc49c497a18e0362a9f60be07527ec4688d91066509f8a12e6df48c8545b12.
All three wheels install offline into a new owned hash-synced development venv.
All153 assistance/configuration cases pass from the extracted API source archive
with Python-I and repository root conftest excluded:52.72s pytest/60.48s driver,
zero failures/errors/skips. Installed adapter path and bytes match the wheel.

A second new venv syncs only the API's hash-pinned production closure and three
workspace wheels. Neither pytest nor jsonschema is present. In a subprocess with
only the required Windows system path and synthetic input, installed imports,
immediate no-transport deterministic output and complete mixed-rule mock HTTP
assistance pass12.07s. The complete packaging verification takes87.81s. These are
local wheel-isolation checks, not a fresh-machine or live-provider qualification.
Source525 remains unchanged. Artifacts checkpoint106-package-acceptance.json,
checkpoint106-wheel-tests.xml and checkpoint106-api-production-proof.log retain
actual evidence. Original private files and earlier environment proofs are kept.

## Environment readiness and recovery

The first final doctor result has12/13 passes: live200/web ready, schema503.
Inspection identifies the exact developer and test PostgreSQL18.7 containers as
exited0 at06:03UTC, with no OOM/error reported. No stop initiator is inferred.
Before restoration, the developer container's full ID, name, original named
volume, pinned image and loopback5432 binding are asserted. Only that same
container is started. Existing API schema readiness recovers2.19s without an API
restart, migration or reseed. The test/tmpfs container and unrelated containers
are untouched; new native tests must restore/qualify their own test environment.
All13 doctor checks then pass2.54s. Preserve both failed and recovered receipts.
This resolves the observed readiness failure, not MG-109 vulnerability findings.

The user subsequently chose the side chat's proposed Elastic/Elasticsearch ECS
HTTPS local receiver at https://127.0.0.1:9200 with API-key authentication. Side
owns verified isolated provisioning and actual readback; no existing receiver,
secret value or completed delivery is inferred here. No external SIEM is selected.

## Final preservation, security disposition and rollback

The maintained inventory driver generates719 paths and checks527 local links.
Seven protected configuration/fixture/JavaScript-lock inputs and three original
Zeek patch hashes match; the Python lock's separate all86-identity/85-record
comparison covers its intentional API metadata change. All525 final tested source
inputs, three private files and original stash match. No private contents are
printed, rewritten or staged. CONTENTS is generated, not hand maintained.

The standard changed-text secret scan examines19 files in3.82s. It reports three
Secret Keyword findings, all exact hard-coded fictional child-process values at
test_ai_gemini.py lines373/374/375. Inspection verifies those known synthetic
ambient Gemini/Google/OpenAI inputs and the tested explicit-key/proxy isolation
path; zero actual credentials are present. Preserve the raw three findings and
checkpoint106-secret-disposition.json. No detector/filter is disabled, no broad
allowlist added and no source changed to manufacture a zero-finding result.
Final documentation-only confirmation and normalized staged bytes precede commit.

Current native PostgreSQL, browser/accessibility, capacity, production web build,
remote CI, fresh-machine, real provider and independent release checks are not
rerun for this unused backend module. Their original gates remain open; earlier
evidence applies only to its source and scope. In particular, stopped test/tmpfs
PostgreSQL needs deliberate qualification before future native tests. Local
runtime restoration does not remediate retained image findings MG-107/109.

Rollback has no schema/data conversion. If still unused, remove the three modules
and their suites; reverse the runtime httpx declaration through the maintained
lock generator while preserving old package identities. Keep all checkpoint103/
104 evidence-integrity and authenticated bundle fixes. No provider key, setting,
model or external service is enabled to undo. Next: MG-074 real human workflow,
MG-075 provider review, root MG-099/107/109 and separate-chat MG-084. All original
features remain committed; no sprint/full-app/release completion is inferred.

## CI-fixture correction after fe97ca8

The earlier three-findings disposition accurately identifies fictional inputs,
but is insufficient for scripts/check_secrets.py: that existing CI command exits
nonzero on any finding. The executor initially missed that acceptance detail.
The fixture now follows the existing configuration-suite pattern, generating
three token_urlsafe(24) ambient values for the isolated child process. No stored
key is read, no detector/filter/allowlist changes and no production source changes.
All524 other tested source inputs remain identical to the earlier978-case run.

Changed-file lint/format pass. The first source archive build exits2 because C
has no space to create uv's temporary environment. After side-chat cleanup of
only its regenerable owned scratch, measured C capacity rises from zero to about
45MB; the ordinary offline build then succeeds3.70s. The API wheel's SHA256 is
identical to the accepted production wheel above. The rebuilt source archive
contains the exact corrected fixture. All77 Gemini/configuration tests pass
against installed wheels with Python-I and root conftest excluded:45.91s JUnit/
49.06s driver, zero failures/errors/skips. Whole correction verification53.79s.
This is affected-test confirmation, not a second full978-case run.

The host incident remains open: C had only23,748,608 free bytes on first successful
measurement and about45MB later; D has about40.7GB. Docker Desktop reports unable
to start following the image pull. No receiver/container/volume was created.
The parent measures uv's regenerable cache and tries standard offline pruning
without force. It waits on actual running uv cache holders; only the parent's
verified waiting prune process is stopped. No cache is forced/pruned, no unrelated
process is stopped and no Docker/WSL restart or data deletion is performed. API
readiness's earlier13-pass result predates this incident and cannot prove current
runtime availability. Host capacity recovery remains necessary for real release
and new native/browser qualification. Source work can continue independently.
