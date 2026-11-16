# Positive Evidence Integrity Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox syntax for tracking.

**Goal:** Reject positive investigative evidence inconsistent with its captured deterministic predicate while preserving valid historical reads.

**Architecture:** One shared typed fact guard and the existing bounded original-window query. Keep the modular monolith, authenticated scope, immutable stored revisions and API shape.

**Tech Stack:** Existing Python3.13, Pydantic, SQLAlchemy/PostgreSQL18.7, pytest and native Chromium; no new dependency.

**Spec:** [checkpoint103](../../103-positive-evidence-integrity.md), ADR-0009 and ADR-0025.

## Global Constraints

- Agentless, synthetic, metadata-only, human investigation boundaries remain.
- External AI/key use disabled; no new egress, control action or clinical advice.
- Preserve private files, original stash, schema0020, all pins and existing source data.
- Retain original evidence confidence, identity confidence, severity and source/server time.
- No current-policy lookup, extra query, schema, detector or public contract change.

## Review Focus

- Historical captured-active facts stay readable after later policy retirement.
- Wrong witness responder port cannot be shown as original qualifying evidence.
- Typed positive-fact failures return safe503 without input or SQL disclosure.
- Every original source/device/peer/time/TCP/state/count guard remains.
- Existing tenant, all-role/current-session, paging, timeout and human workflow behavior remains.

### Task1: Shared positive evidence read correction

**Files:** investigations/service.py; tests/integration/test_investigation_reads.py; checkpoint103/risk/backlog/state/traceability and generated inventory via existing helper.

- [x] Move the actual corruption regressions into tracked API tests and observe installed-source reds, including invalid identity projection.
- [x] Add the shared original-active/typed fact guard and exact witness port comparison, then verify all new cases and valid post-retirement readback.
- [x] Run affected read/window/snapshot/workflow regressions, lint/format/strict typing, unchanged contracts/client checks and actual analyst browser journeys.
- [x] Obtain one fresh whole-increment review, address important findings with observed tests, record actual risks and final source/private/stash/security checks.
- [x] Prepare the verified correction for its local checkpoint commit after final index/source/private/secret checks; continue the full retained evidence/AI work.

Final evidence:132 native/50 analyst browser/309 clients, exact API wheel,13 restored readiness checks. Both important review findings fixed after five actual reds; one minor assertion-breadth suggestion deferred. Known response-capture harness race corrected with existing helper,12 focused executions pass; original login/resource cause remains MG-099. No whole application/release completion.
