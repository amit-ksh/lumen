import copy
import hashlib
import io
import json
import tarfile
import zipfile
from pathlib import Path

import httpx
import pytest

from scripts import apply_util_linux_patches as distribution
from scripts import prepare_zeek_source as source


def entry(path="zeek/compiler.c", data=b"int value = 1;\n", component="zeek"):
    return {
        "path": path,
        "source_path": path.split("/", 1)[1],
        "component": component,
        "bytes": len(data),
        "mode": 0o644,
        "sha256": "sha256:" + hashlib.sha256(data).hexdigest(),
        "git_blob": "git-sha1:"
        + hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest(),
    }


def lock():
    return {
        "schema_version": 1,
        "components": {
            "zeek": {
                "kind": "git",
                "repository": "zeek/zeek",
                "root": "zeek",
                "commit": "git-sha1:" + "0" * 40,
            }
        },
        "files": [entry()],
        "local_files": {name: "sha256:" + "0" * 64 for name in source.LOCAL_FILES},
    }


def transport(monkeypatch, callback):
    client = httpx.Client

    def create(**kwargs):
        assert kwargs["trust_env"] is False and kwargs["follow_redirects"] is False
        return client(transport=httpx.MockTransport(callback), **kwargs)

    monkeypatch.setattr(source.httpx, "Client", create)


def test_repository_lock_matches_compiler_and_maintained_build_inputs():
    metadata = json.loads((source.POLICY / "source.lock.json").read_text(encoding="utf-8"))
    _, files = source.parse(metadata)
    for name, digest in metadata["local_files"].items():
        assert "sha256:" + hashlib.sha256((source.ROOT / name).read_bytes()).hexdigest() == digest
    assert (
        metadata["compiler"]["lock_sha256"]
        == metadata["local_files"]["infra/zeek/builder.lock.json"]
    )
    destinations = {entry.path for entry in files}
    assert all(
        "zeek/" + alias["path"] not in destinations for alias in metadata["excluded_aliases"]
    )
    assert not metadata["compiler"]["release_accepted"]


def test_source_download_cache_and_deterministic_archive(monkeypatch, tmp_path):
    requests = []

    def respond(request):
        requests.append(request)
        assert request.url.host == "raw.githubusercontent.com"
        assert not request.headers.get("authorization")
        return httpx.Response(200, content=b"int value = 1;\n")

    transport(monkeypatch, respond)
    metadata = lock()
    cache = tmp_path / "cache"
    first = source.acquire(metadata, cache)
    assert first == source.acquire(metadata, cache)
    assert len(requests) == 1
    a, b = tmp_path / "a.tar.gz", tmp_path / "b.tar.gz"
    assert source.pack(metadata, first, a) == source.pack(metadata, first, b)
    with tarfile.open(a) as archive:
        item = archive.getmember("zeek/compiler.c")
        assert item.mode == 0o644 and item.mtime == item.uid == item.gid == 0
        assert archive.extractfile(item).read() == b"int value = 1;\n"


@pytest.mark.parametrize(
    "path",
    ["../outside.c", "/absolute.c", "zeek/../outside.c", "zeek\\file.c", "zeek/a.pcap", "."],
)
def test_source_paths_fail_before_download(path):
    metadata = lock()
    metadata["files"][0]["source_path"] = path
    with pytest.raises(ValueError, match="source_path_invalid"):
        source.parse(metadata)


def test_duplicate_parent_overlap_and_unlisted_local_files_reject():
    metadata = lock()
    metadata["files"].append(copy.deepcopy(metadata["files"][0]))
    with pytest.raises(ValueError, match="duplicate"):
        source.parse(metadata)
    metadata = lock()
    metadata["files"].append(entry("zeek/compiler.c/nested.c"))
    with pytest.raises(ValueError, match="overlap"):
        source.parse(metadata)
    metadata = lock()
    metadata["local_files"][".env"] = "sha256:" + "0" * 64
    with pytest.raises(ValueError, match="allowlist"):
        source.parse(metadata)


def test_source_aliases_keep_checked_declared_targets_and_reject_cycles(tmp_path):
    metadata = lock()
    alias = entry("zeek/alias", b"compiler.c")
    alias["link_target"] = "compiler.c"
    metadata["files"].append(alias)
    archive_path = tmp_path / "alias.tar.gz"
    source.pack(
        metadata,
        {"zeek/compiler.c": b"int value = 1;\n", "zeek/alias": b"compiler.c"},
        archive_path,
    )
    with tarfile.open(archive_path) as archive:
        assert archive.getmember("zeek/alias").issym()
        assert archive.getmember("zeek/alias").linkname == "compiler.c"
    missing = entry("zeek/alias", b"absent")
    missing["link_target"] = "absent"
    metadata["files"][-1] = missing
    with pytest.raises(ValueError, match="target_missing"):
        source.parse(metadata)
    cycle = entry("zeek/alias", b"alias")
    cycle["link_target"] = "alias"
    metadata["files"][-1] = cycle
    with pytest.raises(ValueError, match="link_cycle"):
        source.parse(metadata)


def test_corrupt_cache_is_not_overwritten_or_refetched(tmp_path):
    raw = b"source"
    digest = hashlib.sha256(raw).hexdigest()
    target = tmp_path / digest
    target.write_bytes(b"broken")
    with httpx.Client(
        transport=httpx.MockTransport(lambda request: pytest.fail("unexpected network"))
    ) as client:
        with pytest.raises(ValueError, match="integrity"):
            source.fetch(
                client, tmp_path, "https://raw.githubusercontent.com/x/y/z", len(raw), digest
            )
    assert target.read_bytes() == b"broken"


def test_oversized_cache_rejects_before_reading(tmp_path, monkeypatch):
    target = tmp_path / ("0" * 64)
    target.write_bytes(b"oversized")
    monkeypatch.setattr(Path, "read_bytes", lambda path: pytest.fail("oversized cache was read"))
    with httpx.Client() as client, pytest.raises(ValueError, match="integrity"):
        source.fetch(client, tmp_path, "https://example.invalid", 1, "0" * 64)


def test_download_bound_git_identity_and_binary_text_controls(monkeypatch, tmp_path):
    transport(monkeypatch, lambda request: httpx.Response(200, content=b"too much source data"))
    metadata = lock()
    metadata["files"][0]["bytes"] = 1
    with pytest.raises(ValueError, match="download_bound"):
        source.acquire(metadata, tmp_path / "bounded")
    value = source.parse(lock())[1][0]
    with pytest.raises(ValueError, match="git_identity"):
        source.source_bytes(
            source.SourceFile(
                value.path,
                value.component,
                value.source_path,
                value.size,
                value.sha256,
                value.mode,
                "0" * 40,
                None,
            ),
            b"int value = 1;\n",
        )
    with pytest.raises(ValueError, match="text_nul"):
        source.checked(b"\0", 1, hashlib.sha256(b"\0").hexdigest(), text=True)


def test_tar_reads_only_selected_regular_members(monkeypatch, tmp_path):
    output = io.BytesIO()
    data = b"int value = 1;\n"
    with tarfile.open(fileobj=output, mode="w:xz") as archive:
        for name, raw in (
            ("source/compiler.c", data),
            ("source/tests/ignored.c", b"not selected\n"),
        ):
            item = tarfile.TarInfo(name)
            item.size = len(raw)
            archive.addfile(item, io.BytesIO(raw))
    raw = output.getvalue()
    metadata = lock()
    metadata["components"]["zeek"] = {
        "kind": "tar",
        "url": "https://snapshot.ubuntu.com/ubuntu/20261113T050000Z/pool/main/u/util-linux/source.tar.xz",
        "prefix": "source",
        "bytes": len(raw),
        "sha256": "sha256:" + hashlib.sha256(raw).hexdigest(),
    }
    original = tarfile.TarFile.extractfile

    def selected_only(archive, item):
        assert item.name == "source/compiler.c"
        return original(archive, item)

    monkeypatch.setattr(tarfile.TarFile, "extractfile", selected_only)
    transport(monkeypatch, lambda request: httpx.Response(200, content=raw))
    assert source.acquire(metadata, tmp_path) == {"zeek/compiler.c": data}


def test_zip_link_member_rejects_without_extraction(monkeypatch, tmp_path):
    output = io.BytesIO()
    names = ["source/", "source/compiler.c", "source/a.h", "source/b.h", "source/c.c"]
    with zipfile.ZipFile(output, "w") as archive:
        for name in names:
            item = zipfile.ZipInfo(name)
            item.external_attr = (0o120777 if name.endswith("compiler.c") else 0o100644) << 16
            archive.writestr(item, b"int value = 1;\n" if name.endswith("compiler.c") else b"")
    raw = output.getvalue()
    metadata = lock()
    metadata["components"]["zeek"] = {
        "kind": "zip",
        "url": "https://sqlite.org/2026/sqlite-amalgamation-1.zip",
        "prefix": "source",
        "entries": names,
        "bytes": len(raw),
        "sha256": "sha256:" + hashlib.sha256(raw).hexdigest(),
        "sha3_256": "sha3-256:" + hashlib.sha3_256(raw).hexdigest(),
    }
    transport(monkeypatch, lambda request: httpx.Response(200, content=raw))
    with pytest.raises(ValueError, match="zip_member_invalid"):
        source.acquire(metadata, tmp_path)


@pytest.mark.parametrize("damage", ["duplicate", "missing", "symlink"])
def test_tar_rejects_ambiguous_missing_or_nonregular_selected_members(
    monkeypatch, tmp_path, damage
):
    output = io.BytesIO()
    with tarfile.open(fileobj=output, mode="w:xz") as archive:
        for _ in range(2 if damage == "duplicate" else 1):
            item = tarfile.TarInfo(
                "source/absent.c" if damage == "missing" else "source/compiler.c"
            )
            if damage == "symlink":
                item.type, item.linkname = tarfile.SYMTYPE, "other.c"
                archive.addfile(item)
            else:
                raw = b"int value = 1;\n"
                item.size = len(raw)
                archive.addfile(item, io.BytesIO(raw))
    raw = output.getvalue()
    metadata = lock()
    metadata["components"]["zeek"] = {
        "kind": "tar",
        "url": "https://snapshot.ubuntu.com/ubuntu/20261113T050000Z/pool/main/u/util-linux/source.tar.xz",
        "prefix": "source",
        "bytes": len(raw),
        "sha256": "sha256:" + hashlib.sha256(raw).hexdigest(),
    }
    transport(monkeypatch, lambda request: httpx.Response(200, content=raw))
    with pytest.raises(ValueError, match="source_tar_"):
        source.acquire(metadata, tmp_path)


def test_redirects_are_not_followed_or_cached(tmp_path):
    with (
        httpx.Client(
            trust_env=False,
            follow_redirects=False,
            transport=httpx.MockTransport(
                lambda request: httpx.Response(
                    302, headers={"location": "https://unreviewed.invalid"}
                )
            ),
        ) as client,
        pytest.raises(httpx.HTTPStatusError),
    ):
        source.fetch(client, tmp_path, "https://raw.githubusercontent.com/x/y/z", 1, "0" * 64)
    assert not list(tmp_path.iterdir())


def test_distribution_patches_only_existing_selected_source(tmp_path):
    root = tmp_path / "source"
    patches = root / "debian/patches"
    patches.mkdir(parents=True)
    (root / "main.c").write_text("int value = 1;\n", encoding="utf-8")
    (root / "tests").mkdir()
    (root / "tests/test.c").write_text("int test = 1;\n", encoding="utf-8")
    (patches / "series").write_text("# reviewed\nchange.patch\n", encoding="utf-8")
    (patches / "change.patch").write_text(
        "--- a/main.c\n+++ b/main.c\n@@ -1 +1 @@\n-int value = 1;\n+int value = 2;\n"
        "--- a/tests/test.c\n+++ b/tests/test.c\n@@ -1 +1 @@\n-int test = 1;\n+int test = 2;\n",
        encoding="utf-8",
    )
    results = distribution.apply(root)
    assert (root / "main.c").read_text(encoding="utf-8") == "int value = 2;\n"
    assert (root / "tests/test.c").read_text(encoding="utf-8") == "int test = 1;\n"
    assert results[0]["applied_paths"] == ["main.c"]


def test_distribution_series_cannot_escape_patch_directory(tmp_path):
    (tmp_path / "debian/patches").mkdir(parents=True)
    (tmp_path / "debian/patches/series").write_text("../outside.patch\n", encoding="utf-8")
    with pytest.raises(ValueError, match="path_invalid"):
        distribution.apply(tmp_path)


def test_main_context_copies_only_verified_allowlisted_local_inputs(tmp_path, monkeypatch, capsys):
    metadata = lock()
    metadata["files"].append(entry("zeek/VERSION", b"9.0.1\n"))
    for name in source.LOCAL_FILES:
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        raw = b"reviewed build input\n"
        path.write_bytes(raw)
        metadata["local_files"][name] = "sha256:" + hashlib.sha256(raw).hexdigest()
    policy = tmp_path / "infra/zeek"
    (policy / "source.lock.json").write_text(json.dumps(metadata), encoding="utf-8")
    (tmp_path / ".env").write_text("AI_ENABLED=false\n", encoding="utf-8")
    (tmp_path / "artifacts").mkdir()
    monkeypatch.setattr(source, "ROOT", tmp_path)
    monkeypatch.setattr(source, "POLICY", policy)
    transport(
        monkeypatch,
        lambda request: httpx.Response(
            200,
            content=b"9.0.1\n" if request.url.path.endswith("/VERSION") else b"int value = 1;\n",
        ),
    )
    assert source.main() == 0
    proof = json.loads(capsys.readouterr().out)
    context = Path(proof["context"])
    copied = {
        path.relative_to(context / "local").as_posix()
        for path in (context / "local").rglob("*")
        if path.is_file()
    }
    assert copied == set(source.LOCAL_FILES)
    assert not (context / ".env").exists()
    assert (context / ".dockerignore").read_text(encoding="utf-8").startswith("**\n")
    assert len(list(context.glob("sources.tar.gz"))) == 1
    info_bytes = (context / "repo-info.json").read_bytes()
    info = json.loads(info_bytes)
    assert info["version"] == "9.0.1" and info["source_lock_sha256"] == proof["lock_sha256"]
    assert "sha256:" + hashlib.sha256(info_bytes).hexdigest() == proof["repository_info_sha256"]
    assert not info["git_checkout"] and not info["source_tree_complete"]
    assert not (context / ".git").exists()

    (tmp_path / source.LOCAL_FILES[0]).write_bytes(b"changed build input\n")
    monkeypatch.setattr(
        source, "acquire", lambda *_: pytest.fail("download before local verification")
    )
    with pytest.raises(ValueError, match="integrity"):
        source.main()


def test_repository_metadata_derives_only_verified_identity_and_selected_modules():
    metadata = lock()
    metadata["files"].append(entry("zeek/VERSION", b"9.0.1\n"))
    metadata["components"]["helper"] = {
        "kind": "git",
        "repository": "example/helper",
        "commit": "git-sha1:" + "1" * 40,
        "root": "zeek/auxil/helper",
    }
    metadata["files"].append(entry("zeek/auxil/helper/compiler.c", component="helper"))
    data = {"zeek/VERSION": b"9.0.1\n"}
    info = source.repository_info(metadata, data)
    assert info["version"] == "9.0.1" and info["commit"] == "0" * 40
    assert info["submodules"] == [
        {"path": "auxil/helper", "commit": "1" * 40, "acquisition": "verified_text_subset"}
    ]
    assert "dirty" not in info and "branch" not in info and "describe" not in info
    metadata["components"]["helper"]["root"] = "zeek/other"
    with pytest.raises(ValueError, match="component_root"):
        source.repository_info(metadata, data)
    metadata["components"]["helper"]["root"] = "../outside"
    with pytest.raises(ValueError, match="path_invalid"):
        source.repository_info(metadata, data)
    metadata["components"]["helper"]["root"] = "zeek"
    with pytest.raises(ValueError, match="component_root_duplicate"):
        source.repository_info(metadata, data)


@pytest.mark.parametrize("damage", ["missing", "wrong_version", "tampered", "alias", "wrong_repo"])
def test_repository_metadata_rejects_unproven_version_or_core_identity(damage):
    metadata = lock()
    data = {"zeek/VERSION": b"9.0.2\n" if damage == "wrong_version" else b"9.0.1\n"}
    metadata["files"].append(entry("zeek/VERSION", data["zeek/VERSION"]))
    if damage == "missing":
        metadata["files"].pop()
    elif damage == "tampered":
        data["zeek/VERSION"] = b"9.0.2\n"
    elif damage == "alias":
        metadata["files"][-1]["source_path"] = "OTHER"
    elif damage == "wrong_repo":
        metadata["components"]["zeek"]["repository"] = "example/other"
    with pytest.raises(ValueError, match="source_"):
        source.repository_info(metadata, data)
