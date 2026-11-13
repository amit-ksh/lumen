import copy
import json

import pytest

from scripts import generate_zeek_builder as builder


def inputs():
    lock = json.loads((builder.DIRECTORY / "builder.lock.json").read_text(encoding="utf-8"))
    template = (builder.DIRECTORY / "Dockerfile.builder.in").read_text(encoding="utf-8")
    return lock, template


def test_reviewed_recipe_has_no_drift_and_uses_every_archive_offline():
    lock, template = inputs()
    output = builder.render(lock, template)
    for name, text in output.items():
        assert (builder.DIRECTORY / name).read_text(encoding="utf-8") == text
    recipe = output["Dockerfile.builder"]
    assert recipe.count("ADD --checksum=sha256:") == len(lock["packages"])
    assert "install /debs/*.deb" in recipe and "RUN --network=none" in recipe
    assert "apt-get update" not in recipe and "zeek/zeek:" not in recipe
    assert len(output["builder-archives.sha256"].splitlines()) == len(lock["packages"])
    assert len(output["builder-packages.tsv"].splitlines()) == len(lock["expected_packages"])


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("name", "bad\nRUN command"),
        ("version", "1; command"),
        ("url", "https://unreviewed.invalid/file/" + "0" * 40),
        ("url", "http://snapshot.ubuntu.com/ubuntu/20261113T050000Z/pool/main/a.deb"),
        ("url", "https://snapshotXubuntuYcom/ubuntu/20261113T050000Z/pool/main/a.deb"),
        ("sha256", "md5:" + "0" * 32),
        ("bytes", True),
        ("bytes", 100_000_001),
        ("architecture", "arm64"),
    ],
)
def test_lock_rejects_injected_unreviewed_or_inconsistent_archives(key, value):
    lock, template = inputs()
    lock["packages"][0][key] = value
    with pytest.raises(ValueError):
        builder.render(lock, template)


def test_lock_rejects_duplicate_packages_and_broadened_base():
    lock, template = inputs()
    duplicate = copy.deepcopy(lock)
    duplicate["packages"].append(duplicate["packages"][0])
    with pytest.raises(ValueError, match="conflict"):
        builder.render(duplicate, template)
    lock["base_image"] = "zeek/zeek:latest"
    with pytest.raises(ValueError):
        builder.render(lock, template)


def test_lock_rejects_manifest_conflict():
    lock, template = inputs()
    lock["packages"][0]["version"] = "unreviewed"
    with pytest.raises(ValueError, match="conflict"):
        builder.render(lock, template)


def test_lock_rejects_a_different_snapshot_than_the_locked_archives():
    lock, template = inputs()
    lock["snapshot"] = "20261112T050000Z"
    with pytest.raises(ValueError):
        builder.render(lock, template)


def test_lock_rejects_missing_template_marker():
    lock, template = inputs()
    with pytest.raises(ValueError):
        builder.render(lock, template.replace("@ARCHIVES@", ""))


def test_check_mode_rejects_changed_output_without_rewriting_it(tmp_path, monkeypatch):
    lock, template = inputs()
    (tmp_path / "builder.lock.json").write_text(json.dumps(lock), encoding="utf-8")
    (tmp_path / "Dockerfile.builder.in").write_text(template, encoding="utf-8")
    for name, text in builder.render(lock, template).items():
        (tmp_path / name).write_text(text, encoding="utf-8")
    changed = tmp_path / "Dockerfile.builder"
    changed.write_text("changed", encoding="utf-8")
    monkeypatch.setattr(builder, "DIRECTORY", tmp_path)
    monkeypatch.setattr("sys.argv", ["generate_zeek_builder.py", "--check"])
    with pytest.raises(ValueError, match="builder_generated_drift:Dockerfile.builder"):
        builder.main()
    assert changed.read_text(encoding="utf-8") == "changed"
