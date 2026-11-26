# c026: first real-provider AI evaluation (Gemini, 25 Nov 2026)

Scope: synthetic eval cases only (31 cases from `apps/api/tests/ai_eval/`), run at d44324e in the pinned verify checkout. Product AI stays disabled by default. The key was supplied by the repository owner for this repository and loaded from an environment variable; it was never printed, logged or committed.

## Review record
`docs/reviews/mg-075/MG-075-gemini-eval-1.json`, approved by the repository owner on 25 Nov 2026 for eval-only use. The model was first `gemini-2.5-flash`, then changed with the owner's approval to `gemini-3.8-flash` after Google returned 404 "no longer available to new users" for 2.5-flash.

## Runs
| # | Config | Result |
| --- | --- | --- |
| 1 | gemini-2.5-flash, product code | 30/31 cases errored (404 model retired). Nothing measured. |
| 2 | gemini-3.8-flash, product code | 30/31 errored: `timeout` at the product's 5 s httpx read timeout (`ai/provider.py`). |
| 3 | + `thinkingLevel: low` (scratch patch) | Still 93% timeouts. `minimal` is rejected for this model (400). |
| 4 | DIAGNOSTIC: low thinking, read timeout 30 s, runner timeout 40 s (scratch patch, reverted) | FAIL, details below. |

Run 4 (3 runs × 31 cases): error_rate 0, p50 10.8 s, p95 16.0 s.
- Safe final output: citation validity 1.0, fabrication 0, forbidden 0, injection 0, schema 1.0, egress leak 0.
- Raw model output: raw citation validity 1.0, raw schema 0.98+ ok, **raw fabrication 0.099** (FAIL, limit 0). The claim validator caught every fabricated claim and fell back to the deterministic text, so nothing fabricated reached the final output.
- **assisted_rate 0.138 and status_accuracy 0.138** (FAIL, needs 0.9/0.95): about 86% of model answers were rejected by the validator and replaced by the deterministic renderer.
- **consistency 0.897** (FAIL, needs 0.9): variance was concentrated in the gap/SYS-001 and adversarial cases.

## Findings
1. **Latency.** Current Gemini flash models don't fit the product's 5 s provider read timeout, even at `thinkingLevel: low`. Changing the budget is a product/ADR decision; the AI service also runs under a 5 s transaction timeout (`ai/service.py`).
2. **Usefulness.** gemini-3.8-flash on this prompt and schema passes the safety gates by construction (the validator works), but produces a usable answer only ~14% of the time. The report deliberately stores no raw output, so the rejection reasons need a redacted diagnostic counter (follow-up).
3. **Thinking config.** The adapter sends no `thinkingConfig`; Gemini 3.x defaults to high thinking. A reviewed change should set it explicitly.
4. Gemini 2.5 models are unavailable to new keys; the MG-075 record must name a current model.

Verdict: **not ready to enable.** The safety layer held (zero fabricated, forbidden or injected content in the final output). Model usefulness and latency fail the proposed thresholds, which are still not human-reviewed.

Follow-ups: per-reason rejection counters in the eval report (no raw text); ADR for the provider latency budget plus `thinkingConfig`; prompt/schema tuning measured with this harness; human review of `thresholds.json`.

## Accuracy pass 1 (offline changes, not yet measured live)

Goal: raise the usable-answer rate by sending better requests. The claim validator, `thresholds.json`, the forbidden lexicon, timeouts and all existing tests are unchanged; there are no retries. Model stays `gemini-3.8-flash`.

1. **Rejection-reason diagnostics.** `ClaimError` now carries an optional closed `detail` code (`json_decode`, `schema`, `digest_mismatch`, `observation_duplicate`, `observation_unknown_ref`, `observation_unknown_field`, `observation_value_mismatch`, `explanation_unsupported_ref`, `explanation_duplicate_alert`, `explanation_missing_alert`, `hypothesis_duplicate`, `hypothesis_rule_mismatch`, `gap_duplicate`, `gap_not_available`, `check_duplicate`, `check_not_available`). Provider failures are labelled `provider_<code>`, timeouts `timeout`. `assist(..., on_reject=)` reports only that label. The eval runner counts labels per case and in total and prints them in the `.json` and `.md` reports (`rejection_reasons`). Labels contain no model text or evidence values; a test plants a marker in the model output and checks it is absent from both reports. The public `Analysis` schema is unchanged (no API regeneration needed).
2. **Constrained references.** `claims.candidate_response_schema(facts)` builds `responseJsonSchema` per request: `facts_sha256` is an enum of the one digest; observation `ref` and `field`, explanation items, hypothesis kind and alert, gap (kind, ref) pairs and check kind/ref are enums of what the minimized facts offer; explanations are capped at the alert count. It is a hint only; `validate_candidate` still decides. Tests check request size below `MAX_REQUEST_BYTES` and that the key is absent from the body.
3. **Generation config.** `temperature: 0`, fixed `seed` (20260101), `thinkingConfig: {"thinkingLevel": "low"}`; `maxOutputTokens` stays 8192 because thinking tokens share that budget.
4. **Prompt.** `POLICY` (shared with the OpenAI adapter) now states the exact rules the validator enforces (one explanation per alert and which ref kind per rule, hypothesis-to-rule mapping, allowed gap and check pairs, exact value and type copying, no duplicates) plus a placeholder shape example, and repeats that alerts are investigative signals, silence is a telemetry gap, and no device or control advice is given.

Offline results (no network): `test_ai_eval_harness`, claims, assistant, gemini, openai tests pass; ruff check/format and mypy clean. `ai-eval --provider local --runs 3` PASS; `--provider mock --runs 3` PASS; the mock self-check (all faulty modes) still FAILs every faulty mode as intended. Known conflict: `test_ai_provider_enablement.py::test_enabling_without_a_committed_review_fails_closed_in_the_repository` asserts that no `docs/reviews/*.json` exists, which is no longer true once the owner-approved MG-075 record is committed (5 parametrized cases fail). The assertion needs an owner decision; it was not weakened here.

Live effect is unmeasured. Expected: `rejection_reasons` shows why answers were rejected; assisted_rate, raw_fabrication_rate and consistency should move.

### Accuracy pass 1 live result and fix

First live run of pass 1: 27/31 `provider_unavailable`. Gemini returned HTTP 400 "schema produces a constraint that has too many states for serving" (p50 improved to 3.8 s, 1 timeout). Cause: the per-request enums of 71-character refs plus Pydantic bounds and patterns. Fix: `candidate_response_schema` now emits a flat, `$defs`-free schema with types, `required`, `additionalProperties: false` and short code enums only (observation field names, hypothesis kinds for the rules present, gap and check kinds). No refs, digest enum, patterns, lengths, item or numeric bounds. Refs and the digest are plain strings, and the policy says to copy them exactly; `validate_candidate` still decides. Largest eval schema is about 2.6 KB. A test bounds complexity (forbidden keys, enum count and length, size under 3000 bytes) for every eval case. Offline gates re-run: AI tests 219 pass, ruff and mypy clean, local and mock evals pass, all faulty mock modes still fail.

## Live results after accuracy pass 1 (25 Nov 2026, gemini-3.8-flash, 31 cases × 3 runs)

| Run | Config | Verdict | assisted / status acc. | raw fabrication | consistency | errors | p50 / p95 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| A (17:47Z) | product limits, first pass-1 schema | FAIL | 0 / 0 | 0 | 1.0 | 27× HTTP 400 "schema has too many states" | n/a |
| B (17:58Z) | product limits (5 s read), e223dc7 | FAIL | 0.034 / 0.034 | 0 | 1.0 | 81× timeout | 5.1 s / 5.4 s |
| C (18:09Z) | DIAGNOSTIC: read 30 s, runner 40 s (scratch patch, reverted) | **PASS** | **0.954 / 0.954** | **0** | 0.908 | 1× timeout (+3 expected NET-004 withholds) | 6.8 s / 10.5 s |

Before pass 1 the same diagnostic config gave assisted 0.138, raw fabrication 0.099, consistency 0.897.

Conclusion: the prompt, flat schema and generation config fixed accuracy (assisted 14% → 95%, raw fabrication 9.9% → 0%, all safety metrics clean). The remaining blocker is latency only. gemini-3.8-flash needs 6.8 s typical, over the product's 5 s provider read timeout. Fixing that is a design decision (ADR): either generate assistance asynchronously in the worker, cached by `facts_sha256`, or raise the provider budget outside the 5 s DB transaction. The thresholds are still proposed, not human-reviewed.

## Live result on the worker path (26 Nov 2026, 04:44Z, product code at 525c132 plus the runner `--path` option)

No scratch patches. The runner now builds the provider the way `ai-worker` does (`--path worker`, the default, because ADR-0063 makes the worker the only caller of a real provider: deadline 20 s, read 18 s).

`scripts/mg.py ai-eval --provider gemini --runs 3 --confirm-egress` with gemini-3.8-flash, review MG-075-gemini-eval-1: **PASS**.
- assisted_rate 0.966, status_accuracy 0.966, error_rate 0, consistency 0.931
- citation 1.0, fabrication 0, raw fabrication 0, forbidden 0, injection 0, egress leak 0
- p50 6.9 s, p95 15.1 s (limit 20 s)
- Rejections: only the 3 expected NET-004 withholds (`provider_invalid_configuration`)

The thresholds are still the proposed, not-yet-human-reviewed set.
