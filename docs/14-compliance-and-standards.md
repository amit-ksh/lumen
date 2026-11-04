# 14 — Compliance, Regulatory Applicability and Standards Alignment

> Engineering planning aid only. This is not legal advice, conformity assessment, certification or a declaration of compliance. Applicability depends on intended use, product claims, customer, deployment, jurisdiction, data and contractual role. Obtain qualified regulatory/privacy counsel before healthcare deployment.

## 1. Product boundary

The current MVP is a non-clinical cybersecurity monitoring/analytics prototype. It passively analyzes network metadata and supports analyst investigation. It does not diagnose, treat, monitor patient physiology, generate clinical alarms, make clinical decisions or control medical devices. Do not make a legally conclusive claim that MediGuard is/is not a medical device; determine classification based on actual intended use and claims with counsel in each market.

## 2. Applicability matrix

| Framework/law | Current status | Engineering action now | Gate before commercialization |
|---|---|---|---|
| FDA medical-device cybersecurity guidance (Feb 2026) | Conditional if product/integration is within US device/premarket obligations or used within regulated manufacturer processes | Maintain threat model, secure design, vulnerability handling, SBOM plan, traceability | Counsel determines device/cyber-device scope; if applicable, map current guidance and submission evidence |
| US QMSR / 21 CFR Part 820 / ISO 13485:2016 | Not automatically applicable merely because customers are hospitals; applies to covered manufacturers and activities | Keep change control, requirements, tests, defect traceability, supplier records proportionate | Determine manufacturer/product role; establish compliant QMS if in scope |
| IEC 62304:2006+A1:2015 | Conditional for software that is itself a medical device or embedded/integral in one | Use lifecycle artifacts as good practice; do not claim conformity | Determine software role/safety class and perform formal gap assessment if in scope |
| ISO 14971:2019 | Conditional medical-device risk management | Maintain risk register and unsafe-use hazards as engineering practice | Apply full process if product/legal role is in scope; confirm current edition |
| IEC 81001-5-1:2021 | Relevant reference for secure lifecycle of health software; exact applicability depends on intended use | Use secure lifecycle, vulnerability handling and risk records | Obtain licensed standard and do clause-level assessment if in scope |
| India DPDP Act 2023 / Rules 2025 | Conditional on digital personal data and role (Data Fiduciary/Processor); phased commencement | Synthetic-only demo; minimize identifiers; document access, retention and provider flows | Legal review of roles, notices, lawful basis, rights, processor contracts, incident and transfer duties before real data |
| CERT-In Directions (28 Apr 2022) | Conditional on entity categories and activities specified; not blanket for every product/customer | Synchronized time, secure logs, configurable retention and incident process | Determine scope; implement applicable reporting/log rules where required |
| EU MDR / NIS2 / EU AI Act | Market- and role-dependent; not assessed for MVP | No EU compliance claims; avoid clinical decision functionality | Separate jurisdictional assessment before EU sale/deployment or regulated-context AI |
| NIST CSF 2.0 | Voluntary risk-management framework, not certification | Map governance, identify, protect, detect, respond, recover | Agree profile/target outcomes; do not claim “NIST certified” |
| NIST SP 800-82 Rev. 3 | OT security guidance; informative reference for segmented/embedded networks | Use passive monitoring, segmentation, availability, change control and capture-boundary considerations | Recheck publication status; NIST listing showed Rev. 4 as draft in Sep 2026; do not treat draft as final |
| OWASP ASVS 5.0.0 | Voluntary application security verification baseline | Select requirements; test auth, access, validation, sessions, logging, data protection | Complete scoped verification; no OWASP certification implied |
| OWASP API Security Top 10 (2023) | Informative API threat checklist | Test object/function authorization, auth, resource limits, SSRF, configuration and inventory | Use with threat model; not certification |
| SPDX / CycloneDX SBOM | Good-practice supply-chain artifacts | Generate SBOM per release; scan dependencies/images; retain provenance | Agree customer/regulatory delivery format and cadence |
| MITRE ATT&CK / EMB3D | Threat taxonomies, not law/certification | Optional later mapping; do not force mapping without evidence | Verify current framework version and relevance when adopted |

## 3. US FDA/QMSR facts

- FDA published **Cybersecurity in Medical Devices: Quality Management System Considerations and Content of Premarket Submissions** in February 2026; FDA states it supersedes the June 27, 2025 final guidance.
- QMSR became effective **2 February 2026**, incorporating ISO 13485:2016 by reference into the amended 21 CFR Part 820 framework.
- These facts do not by themselves make MediGuard subject to FDA requirements; applicability depends on actual regulated product/manufacturer role and intended use.

## 4. India privacy and cyber incident considerations

- MeitY published DPDP Rules, 2025 in November 2025 with phased commencement. The Act commencement notification also phases provisions. Do not assume all substantive provisions commenced on publication; check Gazette dates and relevant clauses at deployment time.
- CERT-In Directions dated 28 April 2022 include specified incident reporting and secure retention of ICT logs for a rolling 180-day period within India for entities covered by those Directions. Applicability depends on the actual entity/service role.
- For MVP, use synthetic data and configurable retention. Do not label a selected retention duration legally compliant without review.

## 5. Implementation plan

### Immediate engineering baseline

- Requirement IDs, acceptance criteria, architecture, ADRs and traceability.
- Threat model and risk register.
- Secure code/review checklist.
- Access control and tenant isolation tests.
- Input validation, audit and dependency management.
- SBOM, vulnerability scan and release evidence.
- Incident/defect/change traceability.

### Before a real healthcare pilot

- Determine intended use/classification by jurisdiction.
- Review whether metadata is personal data, PHI or otherwise regulated.
- Conduct privacy/DPIA assessment where required.
- Define controller/processor/vendor roles and contracts.
- Independent security testing and remediation.
- Vulnerability disclosure, patch/support and incident-response process.
- Validate capture point, customer network approvals, retention, backup and disaster recovery.
- Formal standards gap analysis using full licensed standards and qualified assessors.

## 6. No-claim rules

Until independently assessed, do not state “FDA compliant/approved”, “IEC 62304 compliant”, “ISO 14971 certified”, “DPDP compliant”, “CERT-In compliant”, “HIPAA compliant”, “NIST certified” or “zero PHI risk”. Describe implemented controls and test evidence precisely.

## 7. Primary references (reviewed 4 November 2026)

- FDA — February 2026 cybersecurity guidance: https://www.fda.gov/regulatory-information/search-fda-guidance-documents/cybersecurity-medical-devices-quality-management-system-considerations-and-content-premarket
- FDA — QMSR overview/effective date: https://www.fda.gov/medical-devices/postmarket-requirements-devices/quality-management-system-regulation-qmsr
- IEC 62304:2006+A1:2015: https://webstore.iec.ch/en/publication/22794
- ISO 14971:2019 status: https://www.iso.org/standard/72704.html
- IEC 81001-5-1:2021: https://webstore.iec.ch/en/publication/63293
- MeitY — DPDP Rules, 2025: https://www.meity.gov.in/documents/act-and-policies/digital-personal-data-protection-rules-2025-gDOxUjMtQWa
- Gazette — DPDP Rules, 2025: https://www.meity.gov.in/static/uploads/2025/11/53450e6e5dc0bfa85ebd78686cadad39.pdf
- Gazette — DPDP Act commencement G.S.R. 843(E): https://www.meity.gov.in/static/uploads/2025/11/c56ceae6c383460ca69577428d36828b.pdf
- CERT-In — Directions 28 April 2022: https://cert-in.org.in/PDF/CERT-In_Directions_70B_28.04.2022.pdf
- CERT-In — FAQ press release: https://www.pib.gov.in/Pressreleaseshare.aspx?PRID=1826388&lang=2&reg=48
- NIST — CSF 2.0: https://www.nist.gov/publications/nist-cybersecurity-framework-csf-20
- NIST — OT publications (check Rev. 4 draft/final status): https://csrc.nist.gov/projects/operational-technology-security/publications
- OWASP — ASVS 5.0: https://asvs.owasp.org/
- OWASP — API Security Top 10: https://owasp.org/www-project-api-security/
- Zeek — `conn.log`: https://docs.zeek.org/en/current/reference/logs/conn.html

Review this document when market, intended use, data types, architecture or law changes.
