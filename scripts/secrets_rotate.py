"""Rotate the session secret and sensor-token pepper in a local env file (ADR-0054).

Standalone and stdlib-only. Values are never printed. Entries managed through a
*_REF are reported and skipped: rotate those in the provider, then set the
*_PREVIOUS_REF and *_PREVIOUS_UNTIL entries by hand.
"""

import argparse
import os
import secrets
import sys
import tempfile
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
KEYS = ("SESSION_SECRET", "SENSOR_TOKEN_PEPPER")
MAX_GRACE_HOURS = 31 * 24
PLACEHOLDERS = ("replace-with", "change-me")


@dataclass
class Plan:
    text: str
    actions: list[str] = field(default_factory=list)
    refusals: list[str] = field(default_factory=list)


def _entries(lines: list[str]) -> dict[str, int]:
    found: dict[str, int] = {}
    for index, line in enumerate(lines):
        name, separator, _ = line.partition("=")
        if separator and not line.lstrip().startswith("#"):
            found[name.strip().upper()] = index
    return found


def _value(lines: list[str], entries: dict[str, int], name: str) -> str | None:
    if name not in entries:
        return None
    raw = lines[entries[name]].partition("=")[2].strip()
    return raw or None


def build_plan(text: str, now: datetime, grace: timedelta, *, retire: bool) -> Plan:
    lines = text.splitlines()
    plan = Plan(text)
    for key in KEYS:
        entries = _entries(lines)
        previous, until = f"{key}_PREVIOUS", f"{key}_PREVIOUS_UNTIL"
        if _value(lines, entries, f"{key}_REF"):
            plan.refusals.append(f"{key}: managed by a reference; rotate it in the provider")
            continue
        if retire:
            if previous in entries or until in entries:
                drop = {entries[name] for name in (previous, until) if name in entries}
                lines = [line for index, line in enumerate(lines) if index not in drop]
                plan.actions.append(f"{key}: retire previous key (old credentials stop verifying)")
            else:
                plan.actions.append(f"{key}: no previous key to retire")
            continue
        current = _value(lines, entries, key)
        if current is None:
            plan.refusals.append(f"{key}: no current value in the file")
        elif any(marker in current.lower() for marker in PLACEHOLDERS):
            plan.refusals.append(f"{key}: placeholder value; generate it first")
        elif _value(lines, entries, previous) or _value(lines, entries, until):
            plan.refusals.append(f"{key}: a previous key is still configured; retire it first")
        else:
            lines[entries[key]] = f"{key}={secrets.token_hex(32)}"
            lines.extend(
                [f"{previous}={current}", f"{until}={(now + grace).isoformat(timespec='seconds')}"]
            )
            plan.actions.append(
                f"{key}: new key generated; previous key valid until "
                f"{(now + grace).isoformat(timespec='seconds')}"
            )
    plan.text = "\n".join(lines) + "\n"
    return plan


def apply_plan(path: Path, text: str) -> None:
    descriptor, temporary = tempfile.mkstemp(dir=path.parent, prefix=".env-rotate-")
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
        os.replace(temporary, path)
    except BaseException:
        Path(temporary).unlink(missing_ok=True)
        raise


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Rotate local session and sensor keys.")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--dry-run", action="store_true", help="show the plan; write nothing")
    mode.add_argument("--apply", action="store_true", help="write the env file")
    parser.add_argument("--retire", action="store_true", help="drop previous keys instead")
    parser.add_argument("--grace-hours", type=int, default=24)
    parser.add_argument("--env-file", type=Path, default=ROOT / ".env")
    args = parser.parse_args(argv)
    if not 1 <= args.grace_hours <= MAX_GRACE_HOURS:
        print("error: grace_hours_out_of_range")
        return 2
    try:
        text = args.env_file.read_text(encoding="utf-8")
    except OSError:
        print("error: env_file_unreadable")
        return 1
    plan = build_plan(
        text, datetime.now(UTC), timedelta(hours=args.grace_hours), retire=args.retire
    )
    for line in plan.actions:
        print(("would: " if args.dry_run else "done: ") + line)
    for line in plan.refusals:
        print("refused: " + line)
    if plan.refusals and not plan.actions:
        return 1
    if args.apply and plan.actions:
        try:
            apply_plan(args.env_file, plan.text)
        except OSError:
            print("error: env_file_write_failed")
            return 1
    if args.dry_run:
        print("dry run: no changes written")
    elif not args.retire:
        print("note: restart the API; re-issue sensor credentials before the deadline")
    return 0


if __name__ == "__main__":
    sys.exit(main())
