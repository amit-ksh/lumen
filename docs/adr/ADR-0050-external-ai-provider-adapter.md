# ADR-0050 - External AI provider adapter (disabled, fail closed)

- Status - Accepted for MG-071/072/073/075 local implementation against a mock ([checkpoint c005](../c005-external-ai-provider-adapter.md)). External egress remains gated.
- Date - 2026-11-23.
- Requirements - FR-021; [AI safety](../13-ai-safety.md); ADR-0008 (egress off by default), ADR-0042 (evidence-grounded assistance), ADR-0044 (authorization phases), ADR-0054 (secret refs).

## Decision

1. `ai/provider.py` defines the `AssistProvider` protocol (`async generate(BundleFacts) -> Reply`), `ProviderError`, the shared policy text and one bounded POST helper (no redirects, no env proxies, 20 s total deadline, 64 KiB response cap, error bodies never read). The existing Gemini adapter now implements it with no behavior change. `ai/openai_responses.py` adds an OpenAI Responses adapter: strict JSON-schema output derived from `Candidate`, `store: false`, no tools, fixed endpoint, reply must be a single `output_text` message (refusal or content filter becomes `blocked`).
2. Provider output is untrusted. It still passes `claims.validate_candidate` (closed schema, digest freshness, cited references and exact scalar values, supported hypothesis/gap/check codes only). Any other field, fabricated reference, stale digest or free text (clinical, device-control or otherwise) is rejected and the deterministic explanation is returned. The model cannot change severity, status or confidence, and has no action tools.
3. Settings: `ai_provider` (`none` default, `gemini`, `openai`), `ai_model`, `ai_key_ref`, `ai_review_id`, plus the existing `ai_enabled`. Settings validation refuses any enabling combination unless a committed MG-075 review record exists. `build_provider` returns `None` for `none` without resolving secrets or constructing any client; adapters are imported lazily, so default and test builds load no provider module.
4. The only credential source is `ai_key_ref`, resolved by the ADR-0054 secret store. No other environment variable, global profile, credential store or other repository is read (enforced by tests, including a source scan of `ai/`).
5. The API app stores the provider on `app.state.assist_provider` (`None` by default); routes and OpenAPI are unchanged and no setting or key is exposed in health or OpenAPI.

## MG-075 review record

`docs/reviews/mg-075/<ai_review_id>.json` (id pattern `MG-075-[A-Za-z0-9-]+`), strict fields: `review_id`, `provider`, `model`, `status: "approved"`, `egress_reviewed`, `minimization_reviewed`, `retention_reviewed`, `region_reviewed` (all `true`), `reviewed_by`, `reviewed_on`. Provider and model must equal the settings. No record is committed; enabling therefore fails closed everywhere today. NET-004 (volume) evidence is never sent externally pending its own disclosure review.

## How the user enables it later (not done now)

1. Review the provider, model, region and retention, and commit the review record above.
2. Put the repository-specific key in this repository's untracked `.env` only, through a `file:/absolute/path` or `env:NAME` ref, for example `AI_ENABLED=true`, `AI_PROVIDER=openai`, `AI_MODEL=<model>`, `AI_KEY_REF=file:/secure/path`, `AI_REVIEW_ID=MG-075-<id>`. Never reuse keys from other repositories or profiles.
3. Keep tests and CI with `AI_PROVIDER=none`.

## Consequences

Live egress, the user's key and the review record remain gated. The mock (`apps/api/tests/mock_ai_provider.py`) exercises the adapter through `httpx.MockTransport` and a loopback process; a loopback endpoint override exists only as a constructor argument, never as a setting.
