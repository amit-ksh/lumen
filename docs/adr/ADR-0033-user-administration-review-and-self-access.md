# ADR-0033: Reviewed user administration and self-access transitions

- Status: Accepted; local verification recorded in checkpoint 57
- Date: 2026-11-09
- Issues: MG-020/021/057/094; extends ADR-0012/0018/0032

Use existing tenant-admin user APIs without introducing account deletion or a
password recovery flow. Initial passwords are explicitly supplied for the new
synthetic account and held only by the owning editor. Review shows scope/name/
role, never the password. Frozen requests cannot be replayed automatically after
response loss or conflict; current owned metadata must be reviewed first.

Creation acknowledgement must describe the requested tenant, username, display
name and role at active version1, then match a fresh owned detail. Access edits
bind the exact source identity/version and full selected role/active state.
Unchanged state can preserve the version; a real access change increments it and
revokes sessions under existing server semantics. Last-active-admin protection
is authoritative on the server, not guessed from a partial page.

The revoke-sessions API returns only `status: ok`. Display a scoped response
acknowledgement, not an invented count, per-session receipt or permanent login
ban. New authentication remains allowed when the user is active. For other users,
fresh owned detail confirms stable identity; it does not independently verify
every revoked session. Unknown responses require current-state review without
an automatic repeat revocation.

After a self-access change or self-revocation response, immediately revalidate
the current browser session. A revoked session becomes anonymous; failed
revalidation leaves the workspace hidden/unavailable. Do not demand an authorized
detail read using the intentionally revoked session or show stale admin data.
Existing session epochs clear drafts and prevent late acknowledgements restoring
information. This is user-access administration, never medical-device control.
