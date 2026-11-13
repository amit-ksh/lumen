"""Apply reviewed distribution patches only to the selected util-linux compiler inputs."""

import hashlib
import json
import subprocess
from pathlib import Path, PurePosixPath


def local(root: Path, name: str) -> Path:
    path = PurePosixPath(name)
    if (
        path.is_absolute()
        or ".." in path.parts
        or "\\" in name
        or any(ord(c) < 32 for c in name)
        or not root.joinpath(name).resolve().is_relative_to(root.resolve())
    ):
        raise ValueError("distribution_patch_path_invalid")
    return root / name


def apply(root: Path) -> list[dict[str, object]]:
    patches = root / "debian/patches"
    results: list[dict[str, object]] = []
    for line in (patches / "series").read_text(encoding="utf-8").splitlines():
        name = line.strip()
        if not name or name.startswith("#"):
            continue
        patch = local(patches, name)
        rows = subprocess.check_output(
            ["git", "apply", "--numstat", str(patch)], cwd=root, text=True
        ).splitlines()
        includes: list[str] = []
        for row in rows:
            added, removed, filename = row.split("\t")
            if not added.isdigit() or not removed.isdigit():
                raise ValueError("distribution_binary_patch")
            candidate = local(root, filename)
            if candidate.is_file() and not filename.startswith("tests/"):
                includes.append("--include=" + filename)
        if includes:
            subprocess.run(["git", "apply", "--check", *includes, str(patch)], cwd=root, check=True)
            subprocess.run(["git", "apply", *includes, str(patch)], cwd=root, check=True)
        results.append(
            {
                "patch": name,
                "applied_paths": [name.removeprefix("--include=") for name in includes],
                "sha256": "sha256:" + hashlib.sha256(patch.read_bytes()).hexdigest(),
            }
        )
    return results


def main() -> int:
    results = apply(Path("/src/util-linux"))
    Path("/build/distribution-patches.json").write_text(
        json.dumps(results, indent=2) + "\n", encoding="utf-8"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
