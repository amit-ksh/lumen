"""Narrow scanner filter for pnpm's parsed SHA-512 integrity field."""

import re
from pathlib import Path


def is_package_integrity(filename: str, line: str) -> bool:
    return Path(filename).name == "pnpm-lock.yaml" and bool(
        re.fullmatch(r'integrity: "sha512-[A-Za-z0-9+/]{86}=="', line)
    )
