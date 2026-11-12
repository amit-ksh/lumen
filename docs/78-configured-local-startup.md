# Configured local startup and trustworthy health checks

Status: implementation and scoped acceptance after 0f3beef. MG-002/099, NFR-003/
005, [ADR-0011](adr/ADR-0011-development-and-session-topology.md) and the full
[roadmap](28-implementation-roadmap.md) remain authoritative. No feature is removed.

## Reproduced problem and change

The API/worker were stopped and port3000 served an existing page without a
MediGuard title. Preserve that process. The local .env had no WEB_ORIGIN entry,
so the API used its default3000. An initial exact-entry guard fails before any
write; confirm the missing entry, then append WEB_ORIGIN=http://127.0.0.1:3001,
preserving every original configuration byte, including credentials/Gemini.
The existing database identity, schema0018 and 51 public tables are checked.
Only missing API/worker services are started, hidden, with no reset/migration/
reseed. The stopped disposable test database is left untouched.

The old doctor actually exits0 and prints ready while configured port3001 has
no web server: it probes hardcoded3000 and accepts the other application's
HTTP200. This end-user reproduction is retained in checkpoint78-doctor-false-ready.
The web task also ignores WEB_ORIGIN, permitting Next's automatic port fallback
to disagree with the API's CSRF origin. Twenty new tests first fail against the
missing behavior, then pass after implementation.

Use the existing Settings authority for both tools. A typed local file loader
inherits its validation/redaction/AI-off rules; local web tasks require an HTTP
loopback origin on port1024..65535. Deployed HTTPS settings are unchanged. The
web task passes the configured port explicitly through the existing pnpm dev
path, preserving prototype synchronization and failing rather than selecting
another port on conflict. No new setting, dependency, migration or API exists.
An actual second web start on occupied3001 exits nonzero with EADDRINUSE;
only the attempted duplicate is cleaned up and the working listener remains.

Doctor --services reads that same origin. Loopback requests bypass proxies;
expected schema-health JSON and branded HTML are checked within a 256 KiB body
bound, rejecting wrong status/type/body, redirects and other pages. The initial
default/no-proxy transport probes both return200; no proxy fault is inferred.
Foundation checks remain usable without importing API settings. No credentials,
provider keys, response bodies or private configuration values are printed.

## Actual verification

Focused original gate:64 pass48.91s. Strict typing then catches an Any health
return and unsupported static _env_file constructor signatures in two tools.
Use an object-typed health document and the existing Pydantic configuration-
inheritance pattern rather than ignores or a custom dotenv parser. Add inherited
AI-off/secret-redaction cases. Final configuration/auth/health/AI gate:66 pass
39.44s, including22 new local-task/wire cases. Earlier red gate:20 fail1.97s.
Two final redirect/remote-probe negatives extend the local gate to24 cases;
all24 pass1.89s. Collection is1182 functional plus4 separately required resource
cases, not a complete execution. Python lint/format passes226 files.
Strict workspace typing, including shared process support, passes127 sources.

The actual web task binds3001 and serves the MediGuard page. Existing API/worker
and the developer database remain running. Corrected doctor passes all13 checks.
Real Chromium with the existing private synthetic admin account verifies sign-in,
overview, actual inventory and sign-out through the web reverse proxy. Invalid
empty device bodies receive422 with the configured origin and403 with3000;
no successful inventory/case mutation is requested. Authentication sessions/audit
are ordinary writes; this is not a claim of zero database activity. The private
credential bundle remains byte-identical. No provider call is made.

Both initial and final desktop1440x1000/mobile390x844 Axe checks report zero
WCAG2A/AA/2.1A/AA violations. Actual screenshots retain the light theme and large
Hugeicons. The first visual review finds the Next development badge covering a
mobile control; devIndicators=false removes only that development overlay. The
second real browser journey passes and the final screenshot confirms removal.
No design tokens, page features or production interaction are changed.

Web lint/types, current OpenAPI/browser contracts and Next formatting pass.
The first result printer encounters Windows CP1252 after both lint/type commands
exit0; retain their logs and finish the remaining checks with UTF-8 output.
Pnpm's own CLI reports an embedded Node22 engine warning; actual pnpm child Node
is verified24.22.2 through the existing Volta executables, with no global tool
replacement. Dependency locks remain unchanged.

Production build exits0 and prerenders both routes. To avoid a shared .next cache
conflict, stop only the identity-verified web launcher created in this checkpoint.
Windows taskkill reports already-exited wrapper races; confirm the launcher and
port3001 are stopped without additional termination. API8000, developer DB5432
and existing port3000 retain their processes. Restore the owned web after build.
This does not establish remote CI, fresh-machine or complete application acceptance.

Durable evidence uses checkpoint78-* in ignored artifacts. It includes red/green/
final tests, corrected typing, live browser proofs/screenshots, original/restored
web launch metadata, false-ready and configured doctor logs, web checks and the
production build. Final source and handoff results follow after execution.
Full source scan passes562 text files with zero findings. Final handoff verifies
314 local document links,568 inventory paths, eight unchanged active runtime/
profile/CI/fixture/lock files and three prior Zeek patch hashes. Seventeen final
changed files scan with zero findings. Five reviewed source hashes are recorded
after verification and match current files; the earlier drivers do not provide
an additional before/after execution attestation. Current API schema-health and
configured branded web checks pass, while the existing3000 page is rejected.

## Local use and remaining work

This workstation uses http://127.0.0.1:3001; API remains http://127.0.0.1:8000.
Fresh configuration still defaults to3000. Choose a free loopback port in
WEB_ORIGIN before starting API/worker/web. Use scripts/mg.py web so its port
matches that setting; restart owned services after a deliberate origin change.
Never stop another project's listener or automatically move the browser origin.

The full backend/browser/resource/release suites are separate gates; collection
does not replace execution. Start the existing disposable test DB normally when
the next PostgreSQL integration gate requires it. Remaining MG-107/064/065 image/
source/embedded/build work, MG-099 resilience/native/live, independent/managed
recovery, remote CI and all retained P1/P2 commitments remain open. Gemini stays
disabled; adding a repository key does not approve provider egress.
