---
name: mediguard-ai
description: "Implement MediGuard optional evidence-grounded AI summaries and validate minimized egress, provider failure and unsupported claims."
---

# Mediguard Ai

Read [AGENTS.md](../../../AGENTS.md) first. Use the repository's existing product boundaries and [execution ledger](../../../docs/implementation-state.md). Inspect Git/user work before editing. Read only the linked documents relevant to this task. Preserve the full [feature ledger](../../../docs/28-implementation-roadmap.md); completion needs observed evidence. Record actual commands/results and next issue IDs; commit each completed checkpoint as requested by the user. Existing authorization covers routine implementation, not boundary changes or external publication.

Read [AI specification](../../../docs/13-ai-safety.md), privacy, ADR-0005/0008 and accepted provider decision if one exists. Keep AI off by default and in tests. Build a bounded backend evidence allowlist and stable citation IDs; treat observed strings and notes as data. Provider/model/region/retention review precedes enabling egress.

Validate schema and every factual entity/value against the bundle; label hypotheses and reject unsafe/unsupported output with deterministic fallback. AI receives no action tools or broad DB access and never changes severity/status/baselines/configuration. Test injection, fabricated facts, timeout/rate limit, oversized output, pseudonymization and AI-off independence. No payload/secrets/PHI or real hospital metadata is sent. Saving a draft requires human review through the ordinary authorized incident API.
