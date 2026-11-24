"""Client-certificate configuration for the sensor mTLS lab (ADR-0053).

Three local files: the trust bundle for the lab proxy, the client certificate chain and its
private key. Paths are checked, never printed, and the key is not readable by other users where
the platform reports permissions. The forwarder still sends its bearer token: the certificate is
an additional proof, not a replacement.
"""

import os
import ssl
import stat
from dataclasses import dataclass
from pathlib import Path

import httpx

from mediguard_forwarder.errors import ForwarderError


@dataclass(frozen=True)
class TlsFiles:
    ca_bundle: Path
    client_chain: Path
    client_key: Path

    def __repr__(self) -> str:
        return "TlsFiles(<paths redacted>)"


def _regular(path: Path, *, private: bool) -> Path:
    try:
        info = path.stat()
    except OSError:
        raise ForwarderError("invalid_tls_files") from None
    if not stat.S_ISREG(info.st_mode) or info.st_size == 0 or info.st_size > 65_536:
        raise ForwarderError("invalid_tls_files")
    if private and os.name == "posix" and info.st_mode & 0o077:
        raise ForwarderError("invalid_tls_files")
    return path


def tls_files(ca: str | None, cert: str | None, key: str | None) -> TlsFiles | None:
    """All three or none; anything partial is refused rather than silently downgraded."""
    if ca is None and cert is None and key is None:
        return None
    if ca is None or cert is None or key is None:
        raise ForwarderError("invalid_tls_files")
    return TlsFiles(
        _regular(Path(ca), private=False),
        _regular(Path(cert), private=False),
        _regular(Path(key), private=True),
    )


def tls_client(files: TlsFiles) -> httpx.Client:
    try:
        context = ssl.create_default_context(ssl.Purpose.SERVER_AUTH, cafile=str(files.ca_bundle))
        context.minimum_version = ssl.TLSVersion.TLSv1_2
        context.load_cert_chain(str(files.client_chain), str(files.client_key))
    except (ssl.SSLError, OSError):
        raise ForwarderError("invalid_tls_files") from None
    return httpx.Client(
        timeout=httpx.Timeout(10), trust_env=False, follow_redirects=False, verify=context
    )
