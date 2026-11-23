"""Explicit secret sources: env, file and the optional lab-only KV v2 client.

Resolved values are returned as SecretStr. Errors name only the scheme and a
fixed reason, never the reference target, file content or server response.
"""

import os
import re
import stat as stat_module
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path, PurePosixPath, PureWindowsPath
from typing import Literal
from urllib.parse import urlsplit

import httpx
from pydantic import SecretStr

MAX_SECRET_BYTES = 64 * 1024
MAX_REF_LENGTH = 1024
LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})
ENV_NAME = re.compile(r"[A-Z][A-Z0-9_]{0,63}")
KV_PATH = re.compile(
    r"[A-Za-z0-9_-][A-Za-z0-9._-]{0,63}(?:/[A-Za-z0-9_-][A-Za-z0-9._-]{0,63}){0,7}"
)
KV_FIELD = re.compile(r"[A-Za-z0-9_]{1,64}")
KV_MOUNT = re.compile(r"[A-Za-z0-9_-]{1,64}")

Scheme = Literal["env", "file", "lab-kv"]


class SecretError(ValueError):
    """A secret reference could not be resolved; the message is safe to log."""


@dataclass(frozen=True)
class SecretRef:
    scheme: Scheme
    target: str
    field: str | None = None

    def __repr__(self) -> str:
        return f"SecretRef(scheme={self.scheme!r})"


def parse_ref(ref: str) -> SecretRef:
    if not isinstance(ref, str) or not ref or len(ref) > MAX_REF_LENGTH or ref != ref.strip():
        raise SecretError("Secret reference is malformed")
    scheme, separator, rest = ref.partition(":")
    if not separator or not rest or "\x00" in ref:
        raise SecretError("Secret reference is malformed")
    if scheme == "env":
        if not ENV_NAME.fullmatch(rest):
            raise SecretError("Secret reference is malformed (env)")
        return SecretRef("env", rest)
    if scheme == "file":
        return SecretRef("file", _checked_path(rest))
    if scheme == "lab-kv":
        path, hash_mark, field = rest.partition("#")
        if not hash_mark or not KV_PATH.fullmatch(path) or not KV_FIELD.fullmatch(field):
            raise SecretError("Secret reference is malformed (lab-kv)")
        if any(part in {".", ".."} for part in path.split("/")):
            raise SecretError("Secret reference is malformed (lab-kv)")
        return SecretRef("lab-kv", path, field)
    raise SecretError("Secret reference scheme is not supported")


def _checked_path(raw: str) -> str:
    posix = PurePosixPath(raw)
    windows = PureWindowsPath(raw)
    if ".." in posix.parts or ".." in windows.parts:
        raise SecretError("Secret file reference refused (traversal)")
    if not (posix.is_absolute() or windows.is_absolute()):
        raise SecretError("Secret file reference refused (path must be absolute)")
    if raw.endswith(("/", "\\")):
        raise SecretError("Secret file reference is malformed (file)")
    return raw


@dataclass(frozen=True)
class LabKvConfig:
    """OpenBao/Vault-compatible KV v2 on loopback; the token comes from a ref."""

    address: str
    token_ref: str
    mount: str = "secret"

    def __post_init__(self) -> None:
        parts = urlsplit(self.address)
        if (
            parts.scheme not in {"http", "https"}
            or parts.hostname not in LOOPBACK_HOSTS
            or parts.username
            or parts.password
            or parts.query
            or parts.fragment
            or parts.path not in {"", "/"}
        ):
            raise SecretError("Lab KV address must be an exact loopback origin")
        if not KV_MOUNT.fullmatch(self.mount):
            raise SecretError("Lab KV mount is malformed")
        if parse_ref(self.token_ref).scheme == "lab-kv":
            raise SecretError("Lab KV token must come from an env or file reference")

    def __repr__(self) -> str:
        return "LabKvConfig(<redacted>)"


StatFn = Callable[[Path], os.stat_result]


class SecretResolver:
    def __init__(
        self,
        *,
        environ: Mapping[str, str] | None = None,
        lab_kv: LabKvConfig | None = None,
        lab_allowed: bool = False,
        stat: StatFn | None = None,
        platform: str | None = None,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self._environ = os.environ if environ is None else environ
        self._lab_kv = lab_kv
        self._lab_allowed = lab_allowed
        self._stat: StatFn = stat or (lambda path: path.lstat())
        self._platform = platform or os.name
        self._transport = transport

    def __repr__(self) -> str:
        return "SecretResolver(<redacted>)"

    def resolve(self, ref: str) -> SecretStr:
        parsed = parse_ref(ref)
        if parsed.scheme == "env":
            return self._env(parsed)
        if parsed.scheme == "file":
            return self._file(parsed)
        return self._lab_kv_value(parsed)

    def _env(self, ref: SecretRef) -> SecretStr:
        value = self._environ.get(ref.target)
        if value is None or not value.strip():
            raise SecretError("Secret is not available (env)")
        if len(value.encode("utf-8")) > MAX_SECRET_BYTES:
            raise SecretError("Secret is too large (env)")
        return SecretStr(value)

    def _file(self, ref: SecretRef) -> SecretStr:
        path = Path(ref.target)
        try:
            info = self._stat(path)
        except OSError:
            raise SecretError("Secret is not available (file)") from None
        if stat_module.S_ISLNK(info.st_mode) or not stat_module.S_ISREG(info.st_mode):
            raise SecretError("Secret file must be a regular file (file)")
        if info.st_size > MAX_SECRET_BYTES:
            raise SecretError("Secret is too large (file)")
        # Windows reports synthetic POSIX bits, so the permission check is only
        # meaningful (and only enforced) where os.name is "posix". ACL checks on
        # Windows are a documented limitation (ADR-0054).
        if self._platform == "posix" and info.st_mode & 0o007:
            raise SecretError("Secret file is accessible to other users (file)")
        try:
            with path.open("rb") as handle:
                data = handle.read(MAX_SECRET_BYTES + 1)
        except OSError:
            raise SecretError("Secret is not available (file)") from None
        if len(data) > MAX_SECRET_BYTES:
            raise SecretError("Secret is too large (file)")
        try:
            text = data.decode("utf-8")
        except UnicodeDecodeError:
            raise SecretError("Secret is not valid text (file)") from None
        text = text.removesuffix("\n").removesuffix("\r")
        if not text.strip():
            raise SecretError("Secret is not available (file)")
        return SecretStr(text)

    def _lab_kv_value(self, ref: SecretRef) -> SecretStr:
        if not self._lab_allowed or self._lab_kv is None:
            raise SecretError("Lab KV is not enabled in this environment")
        config = self._lab_kv
        token = self.resolve(config.token_ref).get_secret_value()
        url = f"{config.address.rstrip('/')}/v1/{config.mount}/data/{ref.target}"
        try:
            with httpx.Client(
                transport=self._transport, follow_redirects=False, timeout=3.0, trust_env=False
            ) as client:
                response = client.get(url, headers={"X-Vault-Token": token})
            if response.status_code != 200 or len(response.content) > MAX_SECRET_BYTES:
                raise SecretError("Secret is not available (lab-kv)")
            body = response.json()
            value = body["data"]["data"][ref.field]
        except SecretError:
            raise
        except (httpx.HTTPError, ValueError, KeyError, TypeError):
            raise SecretError("Secret is not available (lab-kv)") from None
        if not isinstance(value, str) or not value.strip():
            raise SecretError("Secret is not available (lab-kv)")
        if len(value.encode("utf-8")) > MAX_SECRET_BYTES:
            raise SecretError("Secret is too large (lab-kv)")
        return SecretStr(value)
