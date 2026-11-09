# ADR-0032: Browser lifetime of one-time sensor credentials

- Status: Accepted; locally verified in checkpoint 56
- Date: 2026-11-07
- Issues: MG-024/025/026/052/094; extends ADR-0014/0018

The existing sensor create/rotation APIs issue a raw token once after commit;
only hashes persist. They have optimistic versions, not an operation receipt.
Expose their actual lifecycle without caching or replaying a secret response.

Keep raw delivery only in the owning modal's ephemeral state. Never put it in
TanStack query/mutation caches, browser storage, URL, a downloadable artifact,
analytics or logs. Initial display is masked. Explicit reveal/copy stays within
that one delivery; discard/hide or closing/session change removes the app view
and prevents revealing it again. Clipboard copy is an explicit user action;
the OS clipboard is outside application state and is not automatically cleared.
No claim of cryptographic browser-memory erasure is made.

Before delivery, validate exact requested name/stable capture binding, tenant,
sensor ID/creation/version/status and a fresh owned metadata read. An issuance
requires the current exact acknowledged version and active credential status;
a newer competing version makes the outcome uncertain and discards the token.
Do not send a browser heartbeat to validate it: that would fabricate contact.
Opaque token format checks are not cryptographic verification or machine authority.
Reads expose no raw credential. Name-only and revoke responses contain no secret.

Freeze reviewed requests and permit one submit. Conflicts and lost/mismatched
responses require current-state review, not a retry. Registration may have committed
without recoverable delivery; explicit rotation at the refreshed version issues
another token. Old credentials cannot be retrieved. An intentionally unchanged
name/repeated current revoke may preserve the version under existing API semantics.
Fresh current role/tenant/session boundaries and server authorization still apply.

All modes are declared metadata; registration starts no capture. Rotation/revoke
affect MediGuard machine authentication only, preserve identity/contact/evidence
history, and give no medical-device control. Current privacy, provider/key,
payload/live-image and deployed TLS/secret-management gates remain unchanged.
