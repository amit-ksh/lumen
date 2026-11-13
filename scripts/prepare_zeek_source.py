"""Prepare only the locked compiler-text inputs for the offline Zeek source build."""

import gzip
import hashlib
import io
import json
import os
import posixpath
import re
import shutil
import stat
import tarfile
import tempfile
import zipfile
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any
from urllib.parse import quote

import httpx

ROOT = Path(__file__).resolve().parents[1]
POLICY = ROOT / "infra/zeek"
MAX_FILE = 16 * 1024 * 1024
MAX_TOTAL = 128 * 1024 * 1024
LOCAL_FILES = (
    "infra/zeek/Dockerfile.source",
    "infra/zeek/Broker.CMakeLists.txt",
    "infra/zeek/builder.lock.json",
    "infra/zeek/builder-packages.tsv",
    "infra/zeek/libpcap-build.patch",
    "infra/zeek/cares-typed-key.patch",
    "infra/zeek/caf-complete-value.patch",
    "infra/zeek/caf-redundant-move.patch",
    "infra/zeek/binpac-string-bounds.patch",
    "infra/zeek/util-linux-cloexec.patch",
    "infra/zeek/util-linux-cgroup-close.patch",
    "infra/zeek/minimal-source-patches/testing-install-guard.patch",
    "infra/zeek/minimal-source-patches/disabled-spicy-metadata.patch",
    "infra/zeek/minimal-source-patches/disabled-spicy-igmp.patch",
    "scripts/apply_util_linux_patches.py",
    "tests/libpcap_regression.c",
    "tests/cares_regression.c",
    "tests/sqlite_regression.c",
    "tests/nsenter_fd_regression.c",
    "tests/sqlite_regression.zeek",
    "tests/caf_config_regression.cpp",
    "tests/binpac_string_regression.cpp",
)


def field(value: object, pattern: str) -> str:
    if not isinstance(value, str) or re.fullmatch(pattern, value) is None:
        raise ValueError("source_lock_field_invalid")
    return value


def relative(value: object) -> str:
    if not isinstance(value, str) or not value or "\\" in value or ":" in value:
        raise ValueError("source_path_invalid")
    path = PurePosixPath(value)
    if (
        path.is_absolute()
        or not path.parts
        or ".." in path.parts
        or str(path) != value
        or any(ord(c) < 32 for c in value)
        or path.suffix.lower() in {".pcap", ".pcapng", ".cap"}
    ):
        raise ValueError("source_path_invalid")
    return value


@dataclass(frozen=True)
class SourceFile:
    path: str
    component: str
    source_path: str
    size: int
    sha256: str
    mode: int
    git_blob: str | None
    link_target: str | None


def parse(lock: dict[str, Any]) -> tuple[dict[str, Any], list[SourceFile]]:
    if type(lock.get("schema_version")) is not int or lock["schema_version"] != 1:
        raise ValueError("source_lock_version")
    components, entries = lock.get("components"), lock.get("files")
    if (
        not isinstance(components, dict)
        or not 1 <= len(components) <= 32
        or not isinstance(entries, list)
        or not 1 <= len(entries) <= 8192
    ):
        raise ValueError("source_lock_bound")
    if set(lock.get("local_files", {})) != set(LOCAL_FILES):
        raise ValueError("source_local_allowlist")
    for digest in lock["local_files"].values():
        field(digest, r"sha256:[a-f0-9]{64}")
    for component in components.values():
        if not isinstance(component, dict):
            raise ValueError("source_component_invalid")
        kind = component.get("kind")
        if kind == "git":
            field(component.get("repository"), r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+")
            field(component.get("commit"), r"git-sha1:[a-f0-9]{40}")
        elif kind in {"tar", "zip"}:
            field(
                component.get("url"),
                r"https://(?:sqlite\.org/2026/sqlite-amalgamation-[0-9]+\.zip"
                r"|snapshot\.ubuntu\.com/ubuntu/[0-9]{8}T[0-9]{6}Z/pool/main/u/"
                r"util-linux/[A-Za-z0-9_.+%-]+\.tar\.xz)",
            )
            field(component.get("sha256"), r"sha256:[a-f0-9]{64}")
            if type(component.get("bytes")) is not int or not 0 < component["bytes"] <= MAX_FILE:
                raise ValueError("source_archive_bound")
            if component.get("prefix"):
                relative(component["prefix"])
            if kind == "zip":
                field(component.get("sha3_256"), r"sha3-256:[a-f0-9]{64}")
                if not isinstance(component.get("entries"), list) or len(component["entries"]) != 5:
                    raise ValueError("source_zip_entries")
        else:
            raise ValueError("source_component_kind")
    files: list[SourceFile] = []
    for entry in entries:
        if not isinstance(entry, dict):
            raise ValueError("source_file_invalid")
        path = relative(entry["path"])
        if not path.startswith(("zeek/", "pcap/", "cares/", "util-linux/")):
            raise ValueError("source_destination_root")
        component = entry["component"]
        if component not in components:
            raise ValueError("source_component_missing")
        size, mode = entry["bytes"], entry["mode"]
        if (
            type(size) is not int
            or not 0 <= size <= MAX_FILE
            or type(mode) is not int
            or mode not in {0o644, 0o755}
        ):
            raise ValueError("source_file_bound_or_mode")
        blob = entry.get("git_blob")
        if blob is not None or components[component]["kind"] == "git":
            blob = field(blob, r"git-sha1:[a-f0-9]{40}").removeprefix("git-sha1:")
        link = entry.get("link_target")
        if link is not None:
            relative(link)
            if components[component]["kind"] != "git":
                raise ValueError("source_link_component")
            checked(link.encode("utf-8"), size, entry["sha256"].removeprefix("sha256:"))
        files.append(
            SourceFile(
                path,
                component,
                relative(entry["source_path"]),
                size,
                field(entry["sha256"], r"sha256:[a-f0-9]{64}").removeprefix("sha256:"),
                mode,
                blob,
                link,
            )
        )
    by_path = {entry.path: entry for entry in files}
    if len(by_path) != len(files) or sum(entry.size for entry in files) > MAX_TOTAL:
        raise ValueError("source_duplicate_or_total_bound")
    for entry in files:
        for parent in PurePosixPath(entry.path).parents:
            if str(parent) in by_path:
                raise ValueError("source_path_overlap")
        seen: set[str] = set()
        current = entry
        while current.link_target is not None:
            if current.path in seen:
                raise ValueError("source_link_cycle")
            seen.add(current.path)
            target = posixpath.normpath(
                posixpath.join(str(PurePosixPath(current.path).parent), current.link_target)
            )
            if target not in by_path:
                raise ValueError("source_link_target_missing")
            current = by_path[target]
    return components, sorted(files, key=lambda entry: entry.path)


def checked(data: bytes, size: int, digest: str, *, text: bool = False) -> bytes:
    if len(data) != size or hashlib.sha256(data).hexdigest() != digest:
        raise ValueError("source_integrity_failed")
    if text:
        if b"\0" in data:
            raise ValueError("source_text_nul")
        data.decode("utf-8")
    return data


def cache_path(cache: Path, digest: str) -> Path:
    path = cache / digest
    if path.resolve().parent != cache.resolve() or path.is_symlink():
        raise ValueError("source_cache_path")
    return path


def publish(cache: Path, data: bytes, digest: str) -> bytes:
    path = cache_path(cache, digest)
    if path.exists():
        if path.stat().st_size != len(data):
            raise ValueError("source_integrity_failed")
        return checked(path.read_bytes(), len(data), digest)
    temporary: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(dir=cache, delete=False) as output:
            temporary = Path(output.name)
            output.write(data)
            output.flush()
            os.fsync(output.fileno())
        if path.exists():
            if path.stat().st_size != len(data):
                raise ValueError("source_integrity_failed")
            return checked(path.read_bytes(), len(data), digest)
        os.replace(temporary, path)
        return data
    finally:
        if temporary is not None and temporary.exists():
            temporary.unlink()


def fetch(client: httpx.Client, cache: Path, url: str, size: int, digest: str) -> bytes:
    path = cache_path(cache, digest)
    if path.exists():
        if path.stat().st_size != size:
            raise ValueError("source_integrity_failed")
        return checked(path.read_bytes(), size, digest)
    data = bytearray()
    with client.stream("GET", url) as response:
        response.raise_for_status()
        for chunk in response.iter_bytes(65536):
            data.extend(chunk)
            if len(data) > size:
                raise ValueError("source_download_bound")
    return publish(cache, checked(bytes(data), size, digest), digest)


def source_bytes(entry: SourceFile, data: bytes) -> bytes:
    checked(data, entry.size, entry.sha256, text=True)
    if entry.git_blob is not None:
        blob = hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()
        if blob != entry.git_blob:
            raise ValueError("source_git_identity_failed")
    return data


def acquire(lock: dict[str, Any], cache: Path) -> dict[str, bytes]:
    components, files = parse(lock)
    cache.mkdir(parents=True, exist_ok=True)
    result: dict[str, bytes] = {}
    with httpx.Client(
        trust_env=False, follow_redirects=False, timeout=60, limits=httpx.Limits(max_connections=8)
    ) as client:
        for name, component in components.items():
            if component["kind"] == "git":
                continue
            digest = component["sha256"].removeprefix("sha256:")
            raw = fetch(client, cache, component["url"], component["bytes"], digest)
            selected = [entry for entry in files if entry.component == name]
            prefix = component.get("prefix", "")
            if component["kind"] == "zip":
                if "sha3-256:" + hashlib.sha3_256(raw).hexdigest() != component["sha3_256"]:
                    raise ValueError("source_archive_sha3")
                with zipfile.ZipFile(io.BytesIO(raw)) as archive:
                    if (
                        sorted(archive.namelist()) != sorted(component["entries"])
                        or sum(item.file_size for item in archive.infolist()) > 32 * 1024 * 1024
                    ):
                        raise ValueError("source_zip_members")
                    for entry in selected:
                        item = archive.getinfo(prefix + "/" + entry.source_path)
                        if (
                            item.is_dir()
                            or item.file_size != entry.size
                            or stat.S_IFMT(item.external_attr >> 16) not in {0, stat.S_IFREG}
                        ):
                            raise ValueError("source_zip_member_invalid")
                        data = source_bytes(entry, archive.read(item))
                        result[entry.path] = publish(cache, data, entry.sha256)
            else:
                wanted = {
                    (prefix + "/" if prefix else "") + entry.source_path: entry
                    for entry in selected
                }
                seen: set[str] = set()
                expanded = 0
                with tarfile.open(fileobj=io.BytesIO(raw), mode="r|xz") as tar_archive:
                    for index, member_info in enumerate(tar_archive):
                        expanded += member_info.size
                        if index >= 32768 or expanded > MAX_TOTAL:
                            raise ValueError("source_tar_archive_bound")
                        if member_info.name not in wanted:
                            continue
                        if member_info.name in seen:
                            raise ValueError("source_tar_duplicate_member")
                        seen.add(member_info.name)
                        entry = wanted[member_info.name]
                        if not member_info.isfile() or member_info.size != entry.size:
                            raise ValueError("source_tar_member_invalid")
                        stream = tar_archive.extractfile(member_info)
                        if stream is None:
                            raise ValueError("source_tar_member_missing")
                        with stream:
                            data = source_bytes(entry, stream.read(entry.size + 1))
                        result[entry.path] = publish(cache, data, entry.sha256)
                if seen != set(wanted):
                    raise ValueError("source_tar_member_missing")

        def git_source(entry: SourceFile) -> tuple[str, bytes]:
            if entry.link_target is not None:
                return entry.path, source_bytes(entry, entry.link_target.encode("utf-8"))
            component = components[entry.component]
            commit = component["commit"].removeprefix("git-sha1:")
            url = f"https://raw.githubusercontent.com/{component['repository']}/{commit}/" + quote(
                entry.source_path, safe="/._-"
            )
            return entry.path, source_bytes(
                entry, fetch(client, cache, url, entry.size, entry.sha256)
            )

        pool = ThreadPoolExecutor(max_workers=8)
        try:
            for path, data in pool.map(
                git_source,
                (entry for entry in files if components[entry.component]["kind"] == "git"),
            ):
                result[path] = data
        finally:
            pool.shutdown(wait=True, cancel_futures=True)
    return result


def pack(lock: dict[str, Any], data: dict[str, bytes], path: Path) -> str:
    _, files = parse(lock)
    with (
        path.open("xb") as output,
        gzip.GzipFile(fileobj=output, mode="wb", filename="", mtime=0) as compressed,
        tarfile.open(fileobj=compressed, mode="w", format=tarfile.PAX_FORMAT) as archive,
    ):
        for entry in files:
            raw = source_bytes(entry, data[entry.path])
            item = tarfile.TarInfo(entry.path)
            item.mode, item.mtime, item.uid, item.gid = entry.mode, 0, 0, 0
            if entry.link_target is not None:
                item.type, item.linkname = tarfile.SYMTYPE, entry.link_target
                archive.addfile(item)
            else:
                item.size = len(raw)
                archive.addfile(item, io.BytesIO(raw))
    return hashlib.sha256(path.read_bytes()).hexdigest()


def repository_info(lock: dict[str, Any], data: dict[str, bytes]) -> dict[str, Any]:
    components, files = parse(lock)
    core = components.get("zeek", {})
    if (
        core.get("kind") != "git"
        or core.get("repository") != "zeek/zeek"
        or core.get("root") != "zeek"
    ):
        raise ValueError("source_repository_identity")
    version_file = next((entry for entry in files if entry.path == "zeek/VERSION"), None)
    if (
        version_file is None
        or version_file.component != "zeek"
        or version_file.source_path != "VERSION"
        or version_file.link_target is not None
    ):
        raise ValueError("source_repository_version_identity")
    version = source_bytes(version_file, data[version_file.path]).decode("utf-8").strip()
    if version != "9.0.1":
        raise ValueError("source_repository_version_mismatch")
    modules = []
    roots: set[str] = set()
    for name, component in components.items():
        if component["kind"] != "git":
            continue
        root = relative(component.get("root"))
        if root in roots:
            raise ValueError("source_repository_component_root_duplicate")
        roots.add(root)
        selected = [entry for entry in files if entry.component == name]
        if any(not entry.path.startswith(root + "/") for entry in selected):
            raise ValueError("source_repository_component_root")
        if root.startswith("zeek/") and selected:
            modules.append(
                {
                    "path": root.removeprefix("zeek/"),
                    "commit": component["commit"].removeprefix("git-sha1:"),
                    "acquisition": "verified_text_subset",
                }
            )
    return {
        "name": "zeek",
        "version": version,
        "commit": core["commit"].removeprefix("git-sha1:"),
        "acquisition": "verified_text_subset",
        "git_checkout": False,
        "source_tree_complete": False,
        "submodules": sorted(modules, key=lambda item: item["path"]),
        "build_patches": {
            name: digest for name, digest in lock["local_files"].items() if name.endswith(".patch")
        },
    }


def main() -> int:
    raw = (POLICY / "source.lock.json").read_bytes()
    lock = json.loads(raw)
    parse(lock)
    cache = (ROOT / "artifacts/zeek-source-cache").resolve()
    if not cache.is_relative_to(ROOT):
        raise ValueError("source_cache_outside_workspace")
    local_bytes: dict[str, bytes] = {}
    for name, digest in lock["local_files"].items():
        path = ROOT / name
        if path.is_symlink() or not path.resolve().is_relative_to(ROOT):
            raise ValueError("source_local_path")
        if path.stat().st_size > MAX_FILE:
            raise ValueError("source_local_bound")
        local_bytes[name] = checked(
            path.read_bytes(), path.stat().st_size, digest.removeprefix("sha256:")
        )
    data = acquire(lock, cache)
    info = repository_info(lock, data)
    info["source_lock_sha256"] = "sha256:" + hashlib.sha256(raw).hexdigest()
    repository_bytes = (json.dumps(info, indent=2, sort_keys=True) + "\n").encode("utf-8")
    context = Path(tempfile.mkdtemp(prefix="zeek-source-context-", dir=ROOT / "artifacts"))
    digest = pack(lock, data, context / "sources.tar.gz")
    for name in LOCAL_FILES:
        target = context / "local" / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(local_bytes[name])
    shutil.copyfile(context / "local/infra/zeek/Dockerfile.source", context / "Dockerfile")
    (context / "source-lock.json").write_bytes(raw)
    (context / "repo-info.json").write_bytes(repository_bytes)
    (context / ".dockerignore").write_text(
        "**\n!Dockerfile\n!sources.tar.gz\n!source-lock.json\n!repo-info.json\n!local/**\n",
        encoding="utf-8",
    )
    proof = {
        "context": str(context),
        "lock_sha256": "sha256:" + hashlib.sha256(raw).hexdigest(),
        "source_archive_sha256": "sha256:" + digest,
        "repository_info_sha256": "sha256:" + hashlib.sha256(repository_bytes).hexdigest(),
        "source_files": len(lock["files"]),
        "local_files": len(LOCAL_FILES),
        "runtime_pin_changed": False,
        "release_accepted": False,
    }
    (context / "preparation.json").write_text(json.dumps(proof, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(proof), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
