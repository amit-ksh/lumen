import os
import shutil
import stat
import subprocess
from pathlib import Path

MAX_BUNDLE_BYTES = 16_384


class PrivateFileError(Exception):
    pass


def _no_link(path: Path) -> os.stat_result:
    info = path.lstat()
    if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & getattr(
        stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0
    ):
        raise PrivateFileError("unsafe_path")
    return info


def _windows_acl(path: Path, action: str) -> None:
    executable = shutil.which("powershell.exe")
    if executable is None:
        raise PrivateFileError("permission_verifier_unavailable")
    result = subprocess.run(
        [
            executable,
            "-NoProfile",
            "-NonInteractive",
            "-File",
            str(Path(__file__).with_name("private_acl.ps1")),
            "-LiteralPath",
            str(path),
            "-Action",
            action,
        ],
        capture_output=True,
        check=False,
    )
    if result.returncode:
        raise PrivateFileError("unsafe_permissions")


def ensure_private_directory(path: Path) -> None:
    try:
        path.mkdir(mode=0o700)
    except FileExistsError:
        pass
    info = _no_link(path)
    if not stat.S_ISDIR(info.st_mode):
        raise PrivateFileError("unsafe_directory")
    if os.name == "nt":
        _windows_acl(path, "VerifyDirectory")
    elif info.st_uid != getattr(os, "getuid", lambda: -1)() or stat.S_IMODE(info.st_mode) != 0o700:
        raise PrivateFileError("unsafe_permissions")


def verify_private_file(path: Path) -> os.stat_result:
    ensure_private_directory(path.parent)
    info = _no_link(path)
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        raise PrivateFileError("unsafe_file")
    if os.name == "nt":
        _windows_acl(path, "VerifyFile")
    elif info.st_uid != getattr(os, "getuid", lambda: -1)() or stat.S_IMODE(info.st_mode) != 0o600:
        raise PrivateFileError("unsafe_permissions")
    return info


def write_private_once(path: Path, content: bytes, *, max_bytes: int = MAX_BUNDLE_BYTES) -> None:
    if not 1 <= max_bytes <= 2_097_152 or len(content) > max_bytes:
        raise PrivateFileError("bundle_too_large")
    ensure_private_directory(path.parent)
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0)
    descriptor = os.open(path, flags, 0o600)
    try:
        verify_private_file(path)
        with os.fdopen(descriptor, "wb", closefd=False) as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
    finally:
        os.close(descriptor)


def read_private(path: Path, *, durable: bool = False, max_bytes: int = MAX_BUNDLE_BYTES) -> bytes:
    info = verify_private_file(path)
    if not 1 <= max_bytes <= 2_097_152 or info.st_size > max_bytes:
        raise PrivateFileError("bundle_too_large")
    descriptor = os.open(
        path, (os.O_RDWR if durable else os.O_RDONLY) | getattr(os, "O_NOFOLLOW", 0)
    )
    try:
        actual = os.fstat(descriptor)
        if (actual.st_ino, actual.st_dev) != (info.st_ino, info.st_dev):
            raise PrivateFileError("file_changed")
        with os.fdopen(descriptor, "rb", closefd=False) as stream:
            content = stream.read(max_bytes + 1)
        if durable:
            os.fsync(descriptor)
    finally:
        os.close(descriptor)
    if len(content) > max_bytes:
        raise PrivateFileError("bundle_too_large")
    return content
