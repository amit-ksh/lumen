import hashlib
import os
import stat
from dataclasses import dataclass
from pathlib import Path

from mediguard_contracts.fixture_catalog import MAX_FIXTURE_BYTES
from mediguard_contracts.network import MAX_LINE_BYTES

from mediguard_forwarder.errors import ForwarderError


@dataclass(frozen=True)
class FileIdentity:
    device: int
    inode: int


@dataclass(frozen=True)
class Line:
    start: int
    end: int
    digest: str
    raw: bytes | None


def identity(path: Path) -> FileIdentity:
    info = path.lstat()
    if (
        not stat.S_ISREG(info.st_mode)
        or info.st_nlink != 1
        or getattr(info, "st_file_attributes", 0) & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0)
    ):
        raise ForwarderError("unsafe_input")
    if info.st_size > MAX_FIXTURE_BYTES:
        raise ForwarderError("input_too_large")
    return FileIdentity(info.st_dev, info.st_ino)


def read_lines(
    path: Path, start: int, *, limit: int = 500, byte_budget: int = 524_288
) -> tuple[FileIdentity, tuple[Line, ...]]:
    if (
        not 0 <= start <= MAX_FIXTURE_BYTES
        or not 1 <= limit <= 500
        or not 1 <= byte_budget <= 1_048_576
    ):
        raise ForwarderError("invalid_reader_bound")
    expected = identity(path)
    descriptor = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
    try:
        info = os.fstat(descriptor)
        if FileIdentity(info.st_dev, info.st_ino) != expected:
            raise ForwarderError("input_changed")
        if start > info.st_size:
            raise ForwarderError("input_truncated")
        with os.fdopen(descriptor, "rb", closefd=False) as stream:
            stream.seek(start)
            rows: list[Line] = []
            while len(rows) < limit and stream.tell() - start < byte_budget:
                begin = stream.tell()
                data = stream.readline(MAX_LINE_BYTES + 1)
                if not data:
                    break
                digest = hashlib.sha256(data)
                oversized = len(data) > MAX_LINE_BYTES
                scanned = len(data)
                while not data.endswith(b"\n") and len(data) == MAX_LINE_BYTES + 1:
                    data = stream.readline(MAX_LINE_BYTES + 1)
                    digest.update(data)
                    scanned += len(data)
                    if scanned > MAX_FIXTURE_BYTES:
                        raise ForwarderError("input_too_large")
                if not data.endswith(b"\n"):
                    break  # Do not decode/checkpoint an incomplete UTF-8 or JSON record.
                end = stream.tell()
                rows.append(Line(begin, end, digest.hexdigest(), None if oversized else data))
            return expected, tuple(rows)
    finally:
        os.close(descriptor)
