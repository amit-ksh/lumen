import ctypes
import os
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4

from mediguard_runtime.private_files import (
    PrivateFileError,
    ensure_private_directory,
    verify_private_file,
    write_private_once,
)


def replace_flushed(source: Path, destination: Path) -> None:
    parent = destination.parent.resolve()
    if source.parent.resolve() != parent or not source.resolve().is_relative_to(parent):
        raise PrivateFileError("unsafe_replace")
    verify_private_file(source)
    if destination.exists() or destination.is_symlink():
        verify_private_file(destination)
    if sys.platform == "win32":
        move = ctypes.WinDLL("kernel32", use_last_error=True).MoveFileExW
        move.argtypes = [ctypes.c_wchar_p, ctypes.c_wchar_p, ctypes.c_uint]
        move.restype = ctypes.c_int
        # Same-directory rename only: REPLACE_EXISTING | WRITE_THROUGH, no copy/delete.
        if not move(str(source.resolve()), str(destination.absolute()), 0x1 | 0x8):
            raise OSError(ctypes.get_last_error(), "state_replace_failed")
    else:
        os.replace(source, destination)
        descriptor = os.open(parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(descriptor)
        finally:
            os.close(descriptor)


def atomic_private(path: Path, content: bytes, *, max_bytes: int = 262_144) -> None:
    ensure_private_directory(path.parent)
    if not 1 <= max_bytes <= 2_097_152 or len(content) > max_bytes:
        raise PrivateFileError("state_too_large")
    temporary = path.with_name(".pending-" + uuid4().hex)
    owned = False
    try:
        descriptor = os.open(
            temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0), 0o600
        )
        owned = True
        try:
            verify_private_file(temporary)
            with os.fdopen(descriptor, "wb", closefd=False) as stream:
                stream.write(content)
                stream.flush()
                os.fsync(stream.fileno())
        finally:
            os.close(descriptor)
        replace_flushed(temporary, path)
    finally:
        # Only the exact exclusive temporary path generated above can be removed.
        if owned and temporary.exists():
            verify_private_file(temporary)
            temporary.unlink()


@contextmanager
def exclusive_state(directory: Path) -> Iterator[None]:
    ensure_private_directory(directory)
    path = directory / "owner.lock"
    try:
        write_private_once(path, b"\0")
    except FileExistsError:
        pass
    info = verify_private_file(path)
    descriptor = os.open(path, os.O_RDWR | getattr(os, "O_NOFOLLOW", 0))
    try:
        actual = os.fstat(descriptor)
        if (info.st_dev, info.st_ino) != (actual.st_dev, actual.st_ino) or actual.st_size != 1:
            raise PrivateFileError("unsafe_lock")
        try:
            if sys.platform == "win32":
                import msvcrt

                msvcrt.locking(descriptor, msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise PrivateFileError("state_busy") from None
        yield
    finally:
        os.close(descriptor)
