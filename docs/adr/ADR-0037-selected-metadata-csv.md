# ADR-0037: Bounded selected metadata CSV preparation

- Status: Accepted; server verification in checkpoint95 and browser/application acceptance in checkpoint96
- Issues: FR-023, MG-082; extends ADR-0007/0012/0034

Develop the retained CSV feature against existing stable P0 application APIs.
CP9 release and CP10 acceptance stay open; no scanner/capture/review gate is waived.
Analyst/admin sessions may POST /api/v1/exports with 1-100 unique (kind,id) keys.
Support events and all three incident kinds, reject mixed resources and foreign/
missing selections with no partial output, and reuse current Origin/CSRF/session/
tenant checks. Cap bodies at 16 KiB and prepared CSV at 128 KiB; never truncate.
Use dedicated 10/user and 100/tenant per-minute limits and a three-second SQL limit.
One event query or one incident UNION statement captures selected summary rows.

Return a typed JSON file receipt through the existing generated browser client:
fixed filename/media type, export UUID/server time, column version, exact selected
keys, row/byte counts, CSV content and SHA256. Every receipt and CSV row explicitly labels synthetic_lab.
No stored file/job, external
recipient or new service. Quote all cells, double embedded quotes, prefix every
recorded value with an apostrophe, and emit UTF8 BOM/CRLF. Empty values remain
empty fields. This human-viewing CSV has explicit text markers; no universal
spreadsheet editing/reopening safety is claimed. See OWASP guidance:
https://community.owasp.org/attacks/CSV_Injection.

Commit export.prepared under metadata_export before returning content, recording
only resource/count/column version and selection/content hashes. Never audit CSV,
addresses, titles or selected IDs. Preserve raw old audit metadata and hashes;
read projections add a distinct required export fact only to export records.
Historical audit replies keep their exact original three fields. No DB migration
is needed.
Preparation does not claim file delivery; explicit retries can add another audit.

Browser selection/download controls are verified in checkpoint96 with session-
change/unmount cancellation, current page/filter scope, accessibility and light
Hugeicons design. Backend/contract completion alone does not complete FR-023 or
MG-082. Test roles/tenant/object bounds, CSRF/Origin/bearer, duplicates/size/rates,
escaping/order, all incident kinds, minimized audit, rollback and contract drift.
