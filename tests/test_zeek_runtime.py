import copy
import json

import pytest

from scripts import generate_zeek_runtime as runtime
from scripts import repackage_zeek_util_linux as package


def inputs():
    lock = json.loads((runtime.DIRECTORY / "runtime.lock.json").read_text(encoding="utf-8"))
    return lock, (runtime.DIRECTORY / "Dockerfile.runtime.in").read_text(encoding="utf-8")


def test_runtime_outputs_match_and_stock_manifest_changes_only_helper_package():
    lock, template = inputs()
    output = runtime.render(lock, template)
    for name, text in output.items():
        assert (runtime.DIRECTORY / name).read_text(encoding="utf-8") == text
    assert "FROM " + lock["source_image"] + " AS qualified" in output["Dockerfile.runtime"]
    assert output["Dockerfile.runtime"].count("ADD --checksum=sha256:") == len(lock["packages"])
    before = output["runtime-packages.tsv"].splitlines()
    after = output["runtime-installed-packages.tsv"].splitlines()
    assert len(before) == len(after) == len(lock["expected_packages"])
    assert [(a, b) for a, b in zip(before, after, strict=True) if a != b] == [
        (
            "util-linux\t" + package.BASE_VERSION + "\tamd64",
            "util-linux\t" + package.LOCAL_VERSION + "\tamd64",
        )
    ]


@pytest.mark.parametrize(
    "value",
    [
        "mediguard-zeek-source:latest",
        "unreviewed/source@sha256:" + "0" * 64,
        "mediguard-zeek-source:checkpoint89-locked@sha256:" + "0" * 64 + "\nRUN unexpected",
    ],
)
def test_runtime_rejects_unpinned_or_injected_source(value):
    lock, template = inputs()
    lock["source_image"] = value
    with pytest.raises(ValueError):
        runtime.render(lock, template)


def test_runtime_keeps_shared_archive_validation_and_rejects_wrong_helper_version():
    lock, template = inputs()
    unsafe = copy.deepcopy(lock)
    unsafe["packages"][0]["url"] = "https://unreviewed.invalid/archive.deb"
    with pytest.raises(ValueError):
        runtime.render(unsafe, template)
    for entry in lock["expected_packages"]:
        if entry["name"] == "util-linux":
            entry["version"] = "unreviewed"
    with pytest.raises(ValueError):
        runtime.render(lock, template)


@pytest.mark.parametrize("marker", ["@SOURCE_IMAGE@", "@EPOCH@"])
def test_runtime_rejects_missing_source_or_epoch_marker(marker):
    lock, template = inputs()
    with pytest.raises(ValueError, match="runtime_template_marker"):
        runtime.render(lock, template.replace(marker, ""))


def test_runtime_check_mode_detects_drift_without_rewriting(tmp_path, monkeypatch):
    lock, template = inputs()
    (tmp_path / "runtime.lock.json").write_text(json.dumps(lock), encoding="utf-8")
    (tmp_path / "Dockerfile.runtime.in").write_text(template, encoding="utf-8")
    for name, text in runtime.render(lock, template).items():
        (tmp_path / name).write_text(text, encoding="utf-8")
    target = tmp_path / "Dockerfile.runtime"
    target.write_text("changed", encoding="utf-8")
    monkeypatch.setattr(runtime, "DIRECTORY", tmp_path)
    monkeypatch.setattr("sys.argv", ["generate_zeek_runtime", "--check"])
    with pytest.raises(ValueError, match="runtime_generated_drift"):
        runtime.main()
    assert target.read_text(encoding="utf-8") == "changed"


@pytest.fixture
def payload(tmp_path):
    root, binaries, documents = [tmp_path / name for name in ("package", "binaries", "documents")]
    for path in (
        root / "usr/bin",
        root / "usr/share/doc/util-linux",
        root / "DEBIAN",
        binaries,
        documents,
    ):
        path.mkdir(parents=True)
    (root / "DEBIAN/control").write_text(
        "Package: util-linux\nVersion: "
        + package.BASE_VERSION
        + "\nMaintainer: Original\nDepends: preserved\n",
        encoding="utf-8",
    )
    for name in ("nsenter", "unshare"):
        (root / "usr/bin" / name).write_bytes(b"original-" + name.encode())
        (root / "usr/bin" / name).chmod(0o755)
        (binaries / name).write_bytes(b"qualified-" + name.encode())
    (root / "usr/share/doc/util-linux/copyright").write_bytes(b"original copyright\n")
    (root / "usr/bin/other-tool").write_bytes(b"unchanged\n")
    for name in package.DOCUMENTS:
        (documents / name).write_bytes(b"reviewed synthetic build evidence\n")
    return root, binaries, documents


def test_package_preserves_all_other_bytes_modes_and_dependencies(payload):
    root, binaries, documents = payload
    before = package.inventory(root)
    proof = package.repackage(root, binaries, documents)
    after = package.inventory(root)
    assert proof["changed_existing_payload_files"] == ["usr/bin/nsenter", "usr/bin/unshare"]
    assert len(proof["added_documentation_files"]) == 3
    for name, entry in before.items():
        if name in proof["changed_existing_payload_files"]:
            assert entry["mode"] == after[name]["mode"]
        else:
            assert entry == after[name]
    assert "Depends: preserved\n" in (root / "DEBIAN/control").read_text(encoding="utf-8")
    assert "Version: " + package.LOCAL_VERSION + "\n" in (root / "DEBIAN/control").read_text(
        encoding="utf-8"
    )
    sums = (root / "DEBIAN/md5sums").read_text(encoding="utf-8").splitlines()
    assert len(sums) == len(after)
    assert all(any(line.endswith("  " + name) for line in sums) for name in after)


@pytest.mark.parametrize(
    "failure", ["version", "maintainer", "binary", "document", "existing_document"]
)
def test_invalid_package_fails_before_changing_payload(payload, failure):
    root, binaries, documents = payload
    if failure in {"version", "maintainer"}:
        control = root / "DEBIAN/control"
        text = control.read_text(encoding="utf-8")
        text = (
            text.replace(package.BASE_VERSION, "unreviewed")
            if failure == "version"
            else text.replace("Maintainer: Original\n", "")
        )
        control.write_text(text, encoding="utf-8")
    elif failure == "binary":
        (binaries / "nsenter").unlink()
    elif failure == "document":
        (documents / next(iter(package.DOCUMENTS))).unlink()
    else:
        (root / "usr/share/doc/util-linux/mediguard-source-review.json").write_bytes(b"existing")
    before = package.inventory(root)
    with pytest.raises(ValueError):
        package.repackage(root, binaries, documents)
    assert package.inventory(root) == before
