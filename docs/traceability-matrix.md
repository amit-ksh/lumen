# Traceability Matrix

Update as implementation lands.

| Requirement/risk | Implementation area | Verification | Documentation |
|---|---|---|---|
| FR-002, FR-004, TH-001 | Sensor auth/ingestion | Spoofed sensor ID, revoked token, body ID tampering | `06-data-contracts`, `08-sensor-zeek`, `10-security-threat-model` |
| FR-006, R-007 | Ingestion fingerprint | Duplicate batch/replay | `06-data-contracts`, `15-test-strategy` |
| FR-008, R-002 | Identity resolver | Static, unknown, ambiguous IP | `06-data-contracts`, `07-detection-and-correlation` |
| FR-010–FR-013 | Detection engine | SCN-001–SCN-005 + near misses | `07-detection-and-correlation`, `09-simulator-scenarios` |
| FR-016, FR-018, TH-006 | Incident/audit | Unauthorized status change; chain verification | `06-data-contracts`, `10-security-threat-model` |
| FR-019, TH-005 | Tenancy layer | Cross-tenant read/write | `04-architecture`, `10-security-threat-model` |
| NFR-003, R-003 | Data minimization | Schema/log and fixture review | `11-privacy-data-classification` |
| FR-017, R-001 | Sensor coverage UI | Stale/no traffic/limited capture | `08-sensor-zeek`, `18-ui-design` |
| FR-021, TH-009/010 | AI evidence service | Injection, hallucination, egress/fail-closed | `13-ai-safety` |
| NFR-001, R-012 | Dev environment | Clean clone setup | `05-environment-setup` |
| NFR-010, NFR-012 | CI/supply chain/audit | Lockfile, SBOM, scan and hash checks | `16-operations-observability`, `17-deployment-and-release` |
