# Codex Prompt 03 — Security and Release Readiness Review

Act as independent security/release reviewer. Read `AGENTS.md`, threat model, privacy, risk register, compliance matrix, requirements and release strategy.

Review auth/session/RBAC; tenant isolation/object authorization; sensor identity/token/replay; validation/rate limits/pagination/injection; logs/redaction/retention; Zeek capture scope/visibility; evidence lineage/alert semantics; audit hash-chain limits; AI egress/prompt injection; dependency/container/secret scans/SBOM; migration/backup/deployment; regulatory/standards claims.

Produce prioritized defects with file/line refs, exploit/failure path, severity, remediation and verification test. Do not certify compliance. Do not edit code during the first pass. Separate confirmed defects from assumptions and not-applicable controls.
