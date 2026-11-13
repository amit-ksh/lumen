"""Repackage only the two qualified util-linux helpers, preserving the distro payload."""

import hashlib
import json
import os
import re
import shutil
import stat
from pathlib import Path

BASE_VERSION = "2.41.3-3ubuntu2.2"
LOCAL_VERSION = BASE_VERSION + "+mediguard2"
DOCUMENTS = {
    "staging-source-candidate-review.json": "mediguard-source-review.json",
    "util-linux-cloexec.patch": "util-linux-cloexec.patch",
    "util-linux-cgroup-close.patch": "util-linux-cgroup-close.patch",
}


def inventory(root: Path) -> dict[str, dict[str, str | int]]:
    result: dict[str, dict[str, str | int]] = {}
    for path in root.rglob("*"):
        relative = path.relative_to(root)
        if relative.parts[0] == "DEBIAN":
            continue
        if path.is_symlink():
            result[relative.as_posix()] = {"link": os.readlink(path)}
        elif path.is_dir():
            continue
        elif path.is_file():
            result[relative.as_posix()] = {
                "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                "mode": stat.S_IMODE(path.stat().st_mode),
            }
        else:
            raise ValueError("package_entry_type_invalid")
    return result


def repackage(root: Path, binaries: Path, documents: Path) -> dict[str, object]:
    control = root / "DEBIAN/control"
    text = control.read_text(encoding="utf-8")
    if text.count("Version: " + BASE_VERSION + "\n") != 1:
        raise ValueError("package_base_version_mismatch")
    if len(re.findall(r"^Maintainer: .+$", text, flags=re.M)) != 1:
        raise ValueError("package_maintainer_invalid")
    for name in ("nsenter", "unshare"):
        target, source = root / "usr/bin" / name, binaries / name
        if (
            not target.is_file()
            or target.is_symlink()
            or not source.is_file()
            or source.is_symlink()
        ):
            raise ValueError("package_binary_invalid")
        if stat.S_IMODE(target.stat().st_mode) & 0o7000:
            raise ValueError("package_binary_privileged")
    doc = root / "usr/share/doc/util-linux"
    if not doc.is_dir() or doc.is_symlink():
        raise ValueError("package_documentation_invalid")
    for source_name, target_name in DOCUMENTS.items():
        source = documents / source_name
        if not source.is_file() or source.is_symlink() or (doc / target_name).exists():
            raise ValueError("package_document_input_invalid")
    before = inventory(root)
    for name in ("nsenter", "unshare"):
        shutil.copyfile(binaries / name, root / "usr/bin" / name)
    for source_name, target_name in DOCUMENTS.items():
        target = doc / target_name
        shutil.copyfile(documents / source_name, target)
        target.chmod(0o644)
    after = inventory(root)
    changed = sorted(name for name in before if before[name] != after.get(name))
    added = sorted(set(after) - set(before))
    expected_added = {"usr/share/doc/util-linux/" + name for name in DOCUMENTS.values()}
    if changed != ["usr/bin/nsenter", "usr/bin/unshare"] or set(added) != expected_added:
        raise ValueError("package_payload_change_invalid")
    if not set(before) <= set(after) or any(
        before[name]["mode"] != after[name]["mode"] for name in changed
    ):
        raise ValueError("package_payload_mode_or_removal_invalid")
    text = text.replace("Version: " + BASE_VERSION + "\n", "Version: " + LOCAL_VERSION + "\n")
    text = re.sub(r"^Maintainer: .*?$", "Maintainer: MediGuard maintainers", text, flags=re.M)
    control.write_text(text, encoding="utf-8", newline="\n")
    sums = [
        hashlib.md5((root / name).read_bytes(), usedforsecurity=False).hexdigest() + "  " + name
        for name in sorted(after)
        if "sha256" in after[name]
    ]
    (root / "DEBIAN/md5sums").write_text("\n".join(sums) + "\n", encoding="utf-8", newline="\n")
    return {
        "changed_existing_payload_files": changed,
        "added_documentation_files": added,
        "original_payload_entries": len(before),
        "other_original_payload_bytes_unchanged": True,
        "changed_payload": {
            name: {"before": before[name], "after": after[name]} for name in changed
        },
        "package_version": LOCAL_VERSION,
        "mode_or_privilege_increase": False,
    }


if __name__ == "__main__":
    proof = repackage(Path("/packroot"), Path("/build/util-linux"), Path("/runtime-inputs"))
    Path("/package-rebuild-proof.json").write_text(
        json.dumps(proof, indent=2) + "\n", encoding="utf-8"
    )
