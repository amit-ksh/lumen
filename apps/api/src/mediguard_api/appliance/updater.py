"""Verify, apply and roll back a signed update (ADR-0058). Local lab; HA/fleet gated.

Side effects (backup, migration, health, database restore) are injected so the logic is tested
without a database. Order for apply: verify, backup, stage, migrate, switch, health; any failure
after the backup rolls back (previous release restored; database restored from the pre-update
backup when a migration ran). All outputs are fixed codes; no key, token or URL is recorded.
"""

import json
import os
import shutil
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from mediguard_api.appliance.manifest import (
    LABEL,
    Manifest,
    UpdateRefused,
    load_signed,
    parse_version,
    verify_bundle,
)

STATE_FILE = "state.json"
JOURNAL_FILE = "journal.jsonl"
MAX_MANIFEST = 1024 * 1024


@dataclass
class Ports:
    """Injected effects. `backup` returns an opaque backup id; `health` returns True when ready."""

    backup: Callable[[], str]
    migrate: Callable[[str], None]
    health: Callable[[], bool]
    restore_db: Callable[[str], str]
    sleep: Callable[[float], None] = time.sleep


@dataclass(frozen=True)
class Outcome:
    ok: bool
    code: str
    detail: dict[str, Any]


class Appliance:
    def __init__(self, root: Path, public: Ed25519PublicKey, ports: Ports) -> None:
        self.root = root
        self.public = public
        self.ports = ports

    # state ---------------------------------------------------------------------------------

    def _state_path(self) -> Path:
        return self.root / STATE_FILE

    def state(self) -> dict[str, Any]:
        try:
            data = json.loads(self._state_path().read_text(encoding="utf-8"))
            parse_version(data["current_version"])
            return data  # type: ignore[no-any-return]
        except (OSError, ValueError, KeyError, UpdateRefused):
            raise UpdateRefused("appliance_not_installed") from None

    def _write_state(self, data: dict[str, Any]) -> None:
        temp = self._state_path().with_suffix(".tmp")
        temp.write_text(json.dumps(data, sort_keys=True), encoding="utf-8")
        os.replace(temp, self._state_path())

    def init_state(self, version: str, migration_head: str) -> None:
        parse_version(version)
        (self.root / "releases").mkdir(parents=True, exist_ok=True)
        self._write_state(
            {
                "current_version": version,
                "previous_version": None,
                "migration_head": migration_head,
                "last_update": None,
                "label": LABEL,
            }
        )

    def _journal(self, event: str, **fields: object) -> None:
        line = {"at": datetime.now(UTC).isoformat(), "event": event, **fields}
        with (self.root / JOURNAL_FILE).open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(line, sort_keys=True) + "\n")

    # verify --------------------------------------------------------------------------------

    def verify(self, manifest_path: Path, bundle_dir: Path) -> Manifest:
        try:
            if manifest_path.stat().st_size > MAX_MANIFEST:
                raise UpdateRefused("manifest_too_large")
            raw = manifest_path.read_bytes()
        except OSError:
            raise UpdateRefused("manifest_unreadable") from None
        manifest = load_signed(raw, self.public)
        current = self.state()["current_version"]
        new, old = parse_version(manifest.version), parse_version(current)
        if new < old:
            raise UpdateRefused("downgrade_refused")
        if new == old:
            raise UpdateRefused("version_not_newer")
        if old < parse_version(manifest.min_previous_version):
            raise UpdateRefused("previous_version_too_old")
        verify_bundle(manifest, bundle_dir)
        return manifest

    # apply ---------------------------------------------------------------------------------

    def apply(
        self,
        manifest_path: Path,
        bundle_dir: Path,
        *,
        health_attempts: int = 3,
        health_delay: float = 2.0,
    ) -> Outcome:
        try:
            manifest = self.verify(manifest_path, bundle_dir)
        except UpdateRefused as error:
            self._safe_journal("apply_refused", code=error.code)
            return Outcome(False, error.code, {})
        state = self.state()
        previous = state["current_version"]
        try:
            backup_id = self.ports.backup()
        except Exception:
            self._safe_journal("apply_refused", code="backup_failed", to=manifest.version)
            return Outcome(False, "backup_failed", {})
        if not backup_id:
            return Outcome(False, "backup_failed", {})
        self._journal("backup_taken", backup_id=backup_id, to=manifest.version)
        migrated = False
        staged = False
        try:
            self._stage(manifest, manifest_path, bundle_dir)
            staged = True
            if manifest.migration_head != state["migration_head"]:
                migrated = True
                self.ports.migrate(manifest.migration_head)
            self._write_state(
                {
                    **state,
                    "current_version": manifest.version,
                    "previous_version": previous,
                    "migration_head": manifest.migration_head,
                    "last_update": {
                        "from": previous,
                        "to": manifest.version,
                        "backup_id": backup_id,
                        "migrated": migrated,
                        "previous_head": state["migration_head"],
                    },
                }
            )
            if not self._healthy(health_attempts, health_delay):
                raise UpdateRefused("health_check_failed")
        except UpdateRefused as error:
            failed = manifest.version if staged else None
            return self._roll_back_failed(error.code, previous, state, backup_id, migrated, failed)
        except Exception:
            failed = manifest.version if staged else None
            return self._roll_back_failed(
                "apply_failed", previous, state, backup_id, migrated, failed
            )
        self._journal("applied", from_version=previous, to=manifest.version)
        return Outcome(True, "applied", {"version": manifest.version, "backup_id": backup_id})

    def _safe_journal(self, event: str, **fields: object) -> None:
        try:
            self._journal(event, **fields)
        except OSError:
            pass

    def _healthy(self, attempts: int, delay: float) -> bool:
        for number in range(attempts):
            try:
                if self.ports.health():
                    return True
            except Exception:
                pass
            if number + 1 < attempts:
                self.ports.sleep(delay)
        return False

    def _stage(self, manifest: Manifest, manifest_path: Path, bundle_dir: Path) -> None:
        releases = self.root / "releases"
        final = releases / manifest.version
        staging = releases / f"{manifest.version}.staging"
        if final.exists():
            raise UpdateRefused("release_already_staged")
        shutil.rmtree(staging, ignore_errors=True)
        staging.mkdir(parents=True)
        try:
            for name in [a.file for a in manifest.artifacts] + [manifest.release_notes_file]:
                shutil.copyfile(bundle_dir / name, staging / name)
            shutil.copyfile(manifest_path, staging / "manifest.signed.json")
            verify_bundle(manifest, staging)  # re-check the copies, not the source
            os.replace(staging, final)
        except BaseException:
            shutil.rmtree(staging, ignore_errors=True)
            raise

    # rollback ------------------------------------------------------------------------------

    def _roll_back_failed(
        self,
        code: str,
        previous: str,
        before: dict[str, Any],
        backup_id: str,
        migrated: bool,
        failed_version: str | None,
    ) -> Outcome:
        """Failure after the backup: restore state, drop the staged release, restore the DB."""
        self._write_state(before)
        if failed_version:
            shutil.rmtree(self.root / "releases" / failed_version, ignore_errors=True)
        for leftover in (self.root / "releases").glob("*.staging"):
            shutil.rmtree(leftover, ignore_errors=True)
        db = "not_needed"
        if migrated:
            try:
                db = self.ports.restore_db(backup_id)
            except Exception:
                db = "restore_failed"
        self._safe_journal(
            "rolled_back",
            code=code,
            restored_version=previous,
            failed_version=failed_version,
            backup_id=backup_id,
            database=db,
        )
        ok = db != "restore_failed"
        return Outcome(
            False,
            code if ok else f"{code}_and_db_restore_failed",
            {"rolled_back_to": previous, "database": db, "backup_id": backup_id},
        )

    def rollback(self) -> Outcome:
        """Operator rollback to the previous release; restores the DB if the update migrated it."""
        try:
            state = self.state()
            previous, last = state.get("previous_version"), state.get("last_update")
            if not previous or not isinstance(last, dict):
                raise UpdateRefused("nothing_to_roll_back")
            self._check_release_intact(previous)
        except UpdateRefused as error:
            self._safe_journal("rollback_refused", code=error.code)
            return Outcome(False, error.code, {})
        db = "not_needed"
        if last.get("migrated"):
            try:
                db = self.ports.restore_db(str(last["backup_id"]))
            except Exception:
                self._safe_journal("rollback_refused", code="db_restore_failed")
                return Outcome(False, "db_restore_failed", {})
        self._write_state(
            {
                **state,
                "current_version": previous,
                "previous_version": None,
                "migration_head": last.get("previous_head", state["migration_head"]),
                "last_update": None,
            }
        )
        shutil.rmtree(self.root / "releases" / state["current_version"], ignore_errors=True)
        self._safe_journal(
            "rolled_back",
            code="operator_rollback",
            restored_version=previous,
            failed_version=state["current_version"],
            backup_id=last.get("backup_id"),
            database=db,
        )
        return Outcome(True, "rolled_back", {"version": previous, "database": db})

    def _check_release_intact(self, version: str) -> None:
        directory = self.root / "releases" / version
        signed = directory / "manifest.signed.json"
        if not signed.is_file():
            # The first installed release has no staged manifest in the lab; only a state record.
            if not directory.is_dir():
                return
            raise UpdateRefused("previous_release_unverifiable")
        manifest = load_signed(signed.read_bytes(), self.public)
        verify_bundle(manifest, directory)

    def status(self) -> dict[str, Any]:
        state = self.state()
        return {"current_version": state["current_version"], "label": LABEL}
