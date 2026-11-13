import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from scripts import collect_zeek_compile_inputs as collector
from scripts.app_e2e import browser_environment


def test_collection_rejects_optimization_before_accessing_image_files():
    script = Path(collector.__file__)
    result = subprocess.run(
        [sys.executable, "-O", str(script)],
        env=browser_environment(),
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert result.returncode != 0
    assert "requires assertions enabled" in result.stderr
    assert not result.stdout


def test_collection_requires_the_qualified_source_files(tmp_path, monkeypatch):
    monkeypatch.setattr(collector, "SOURCE_LOCK", tmp_path / "missing-lock.json")
    with pytest.raises(RuntimeError, match="qualified Zeek source image"):
        collector.collect()


def test_package_ownership_preserves_architecture_and_exact_paths():
    assert collector.parse_package_owners(
        "libc6-dev:amd64: /usr/include/stdio.h\nlinux-libc-dev:amd64: /usr/include/linux/if.h\n",
        {"/usr/include/stdio.h", "/usr/include/linux/if.h"},
    ) == {
        "/usr/include/stdio.h": "libc6-dev:amd64",
        "/usr/include/linux/if.h": "linux-libc-dev:amd64",
    }


@pytest.mark.parametrize(
    "output",
    [
        "",
        "dpkg-query: no path found matching pattern /usr/include/stdio.h\n",
        "libc6-dev:amd64: /usr/include/wrong.h\n",
        "libc6-dev:amd64, other-dev:amd64: /usr/include/stdio.h\n",
        "libc6-dev:amd64: /usr/include/stdio.h\nlibc6-dev:amd64: /usr/include/stdio.h\n",
    ],
)
def test_package_ownership_rejects_incomplete_ambiguous_or_unexpected_results(output):
    with pytest.raises(ValueError, match="ownership"):
        collector.parse_package_owners(output, {"/usr/include/stdio.h"})


@pytest.mark.parametrize("matches", [True, False])
def test_installed_header_preserves_all_byte_matches_and_rejects_missing_provenance(
    tmp_path, monkeypatch, matches
):
    import hashlib

    first, second = tmp_path / "one.h", tmp_path / "two.h"
    first.write_bytes(b"identical header")
    second.write_bytes(first.read_bytes())
    digest = "sha256:" + hashlib.sha256(first.read_bytes()).hexdigest()

    def query(command, **kwargs):
        return SimpleNamespace(
            stdout=(
                "libc6-dev:amd64: /usr/include/stdio.h\n"
                if command[1] == "-S"
                else "libc6-dev:amd64\t2.43\tglibc\t2.43\n"
            ),
            stderr="",
        )

    monkeypatch.setattr(collector.subprocess, "run", query)
    files = {
        "/usr/include/stdio.h": {"kind": "system_header"},
        "/opt/project/header.h": {
            "kind": "installed_project_header",
            "sha256": digest if matches else "sha256:" + "0" * 64,
        },
    }
    source_owners = {str(first): "component-one", str(second): "component-two"}
    if not matches:
        with pytest.raises(AssertionError, match="unmatched_installed_header"):
            collector.attribute_headers(files, source_owners)
        return
    result = collector.attribute_headers(files, source_owners)
    candidates = result["installed_header_matches"]["/opt/project/header.h"]
    assert {row["component"] for row in candidates["matching_locked_source_paths"]} == {
        "component-one",
        "component-two",
    }
    assert candidates["matching_generated_inputs"] == []


def test_generated_input_uses_closest_observed_project():
    projects = {
        "/build/zeek": {"component": "zeek"},
        "/build/zeek/libkqueue-build": {"component": "libkqueue"},
    }
    assert collector.project_for_path("/build/zeek/src/parser.h", projects) == "/build/zeek"
    assert (
        collector.project_for_path("/build/zeek/libkqueue-build/config.h", projects)
        == "/build/zeek/libkqueue-build"
    )
    with pytest.raises(ValueError, match="no observed build project"):
        collector.project_for_path("/build/zeek-other/config.h", projects)


@pytest.mark.parametrize("text", ["#define VERSION 1\n#define VERSION 2\n", "no version\n"])
def test_version_declaration_rejects_missing_and_conflicting_literals(tmp_path, text):
    header = tmp_path / "version.h"
    header.write_text(text, encoding="utf-8")
    with pytest.raises(ValueError, match="Missing or ambiguous"):
        collector.version_declaration(header, r"^#define VERSION ([0-9]+)$")


def test_version_declaration_preserves_development_suffix_and_evidence(tmp_path):
    version = tmp_path / "VERSION"
    version.write_text("2.8.0-dev.329", encoding="utf-8")
    evidence = collector.version_declaration(version, r"^([^\n]+)\Z")
    assert evidence["declared_version"] == "2.8.0-dev.329"
    assert evidence["declaration"] == "2.8.0-dev.329"
    assert evidence["line"] == 1
