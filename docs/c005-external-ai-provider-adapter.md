# c005 - External AI provider adapter (F4)

Decision: [ADR-0050](adr/ADR-0050-external-ai-provider-adapter.md). No migration, no route or OpenAPI change.

## Delivered

- `AssistProvider` protocol and shared bounded transport (`ai/provider.py`); Gemini refactored onto it.
- OpenAI Responses adapter with strict JSON-schema output (`ai/openai_responses.py`).
- Settings `ai_provider`, `ai_model`, `ai_key_ref`, `ai_review_id`; MG-075 review gate (`ai/review.py`); `build_provider` (`ai/enablement.py`); `app.state.assist_provider` (None by default).
- Mock provider: `apps/api/tests/mock_ai_provider.py` (MockTransport and loopback process, `python apps/api/tests/mock_ai_provider.py --port N --mode ok`).

## Tests

`test_ai_openai_responses.py` (request shape, strict schema, 429, timeout, oversize, invalid JSON, obeyed injection, fabricated reference, clinical and control text, stale digest, refusal, content filter, poisoned evidence, key redaction, loopback process) and `test_ai_provider_enablement.py` (defaults, fail-closed matrix, review matching, explicit-ref-only reads, no key in health/OpenAPI/logs/repr, no adapter import by default, provider-off assistance).

## Verification (actually run, Windows, repo .venv)

- AI-related tests: 68 passed (`test_assistance_workflow`, `test_ai_openai_responses`, `test_ai_provider_enablement`); existing Gemini, assistant and configuration tests unchanged and green.
- Full `pytest apps/api/tests`: 934 passed, 1 skipped, 4 failed: the two known prior failures (machine-expiry OpenAPI, worker_cli follow), `test_checked_schema_matches_current_factory...` (route count drift, already stale and aggravated by concurrent F3 source routes) and one assistance cancellation test that this change had broken; it was fixed and re-run green.
- `ruff check`/`format` on `ai/` and tests clean; `mypy` on `ai/`, settings and factory clean. `ruff check apps/api` reports an import-order issue in `ingestion/service.py` (F3 file, not touched).
- `mg.py api-check` reports drift caused by F3's uncommitted source routes; this change adds no routes. Generated files were not committed.

## Limits

No live request was made and no key was read. Real provider acceptance of the strict-mode schema subset is unverified until the user's key and review exist. The endpoint override exists only for the loopback mock.
