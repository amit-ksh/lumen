# ADR-0023: Reviewed fixture forwarder and durable prefix

- Status: Accepted; finite fixture runtime verified in checkpoint 44
- Date: 2026-11-05
- Extends: ADR-0009, ADR-0010, ADR-0019, ADR-0021, ADR-0022

Ship a separate Python forwarder package using the same typed machine contracts
as the API. Extract the existing private-file verifier into a small shared runtime
package; preserve API imports and behavior. The forwarder has no API/SQLAlchemy/
database dependency and reads no OpenAI credentials. HTTP trusts neither proxies
nor redirects; credentials remain in memory and private repository-local files.

The default CLI replays a fixed packaged reviewed synthetic fixture through a
private working copy, not an arbitrary caller path, interface, capture or uploaded
manifest. It registers immutable source pins, sends bounded validated metadata,
and completes only when the API confirms the full reviewed source. Native/live
source acceptance remains gated. The core reader handles complete LF records,
partial UTF-8, oversized rows and full-file fixture rename/truncate/replay epochs.
Unrecoverable pending input halts rather than guessing a lost prefix or source.

Private state binds API origin, fixture pins, source and file identity/generation.
Persist a stable pending batch identity and bounded row hashes/ranges before send;
never spool original rows. Recover unknown outcomes using the same input and key.
Advance only the contiguous prefix of verified committed outcomes or durably
quarantined permanent errors. Quarantine contains file identity, range, length,
hash and fixed reason, never original text. Bound state, quarantine and input work;
quota/disk/flush/replace failure halts without claiming advancement. Retrying an
already written quarantine entry is idempotent. One process owns a state directory.

Validate receipt IDs, exact indices, counts, outcome shapes and bounded JSON before
checkpointing. Handle 413 by deterministic splitting, 429 with Retry-After and
bounded jittered backoff, transient/unknown transport outcomes with safe retries,
and 401/403 with an immediate halt retaining position. Permanent envelope/conflict
or contract drift halts for reconciliation. No auth/error/header/raw row is logged.

After all reviewed keys are durably accounted for, completion uses its persisted
stable key. Quarantine is not successful acceptance: incomplete input remains
incomplete and cannot silently acquire a final watermark. A fresh full replay
retains source identity and server deduplication. Reported backlog/collector state
does not establish capture coverage. Heartbeat/timer/rule/release acceptance and
all retained feature commitments remain required.
