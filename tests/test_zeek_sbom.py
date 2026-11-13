import copy
import hashlib
import io
import json
import tarfile

import pytest

from scripts import generate_zeek_sbom as sbom


def image_archive(path, corrupt=None, platform="amd64"):
    objects = {}
    names = {}

    def store(role, value):
        raw = value if isinstance(value, bytes) else json.dumps(value).encode()
        digest = "sha256:" + hashlib.sha256(raw).hexdigest()
        name = "blobs/sha256/" + digest[7:]
        objects[name] = raw
        names[role] = name
        return {"digest": digest, "size": len(raw)}

    layer = store("layer", b"synthetic build-layer data")
    config = store(
        "config",
        {"architecture": "amd64", "os": "linux", "rootfs": {"diff_ids": [layer["digest"]]}},
    )
    manifest = store("manifest", {"config": config, "layers": [layer]})
    index = store(
        "index",
        {"manifests": [{**manifest, "platform": {"architecture": platform, "os": "linux"}}]},
    )
    objects["index.json"] = json.dumps({"manifests": [index]}).encode()
    if corrupt:
        objects[names[corrupt]] = b"X" * len(objects[names[corrupt]])
    with tarfile.open(path, "w") as archive:
        for name, raw in objects.items():
            member = tarfile.TarInfo(name)
            member.size = len(raw)
            archive.addfile(member, io.BytesIO(raw))
    return index["digest"], config["digest"]


def test_archive_binds_index_platform_config_and_every_layer(tmp_path):
    path = tmp_path / "image.tar"
    image, config = image_archive(path)
    proof = sbom.verify_archive(path, image)
    assert proof["runtime_config"] == config
    assert proof["layer_blobs_verified"] == 1
    with pytest.raises(ValueError, match="index identity mismatch"):
        sbom.verify_archive(path, "sha256:" + "0" * 64)


@pytest.mark.parametrize("corrupt", ["index", "manifest", "config", "layer"])
def test_archive_rejects_tampered_metadata_and_same_size_layer_bytes(tmp_path, corrupt):
    path = tmp_path / "image.tar"
    image, _ = image_archive(path, corrupt=corrupt)
    with pytest.raises(ValueError, match="digest mismatch"):
        sbom.verify_archive(path, image)


def test_archive_rejects_a_different_platform(tmp_path):
    path = tmp_path / "image.tar"
    image, _ = image_archive(path, platform="arm64")
    with pytest.raises(ValueError, match="linux/amd64"):
        sbom.verify_archive(path, image)


def inputs():
    identity = {"runtime_config": "sha256:" + "1" * 64, "diff_ids": ["sha256:" + "2" * 64]}
    scanner = {
        "bomFormat": "CycloneDX",
        "specVersion": "1.7",
        "metadata": {
            "timestamp": "2026-11-13T00:00:00Z",
            "component": {
                "type": "container",
                "name": "runtime",
                "bom-ref": "root",
                "properties": [
                    {"name": "aquasecurity:trivy:ImageID", "value": identity["runtime_config"]},
                    {"name": "aquasecurity:trivy:DiffID", "value": identity["diff_ids"][0]},
                ],
            },
            "tools": {"components": []},
        },
        "components": [
            {"type": "library", "name": "libc6", "version": "2.43-old", "bom-ref": "libc"}
        ],
        "dependencies": [{"ref": "root", "dependsOn": ["libc"]}],
        "vulnerabilities": [
            {
                "id": "unresolved-test-finding",
                "ratings": [{"severity": "high"}],
                "affects": [{"ref": "libc"}],
            }
        ],
    }
    inventory = {
        "component_catalog": {
            "local_build_and_patch_inputs": [],
            "locked_source_components": {
                "broker": {
                    "source_identity": {
                        "repository": "zeek/broker",
                        "commit": "git-sha1:" + "3" * 40,
                    },
                    "version_evidence": {"declared_version": "2.8.0-dev.329"},
                    "observed_source_input_count": 1,
                },
                "unknown": {
                    "source_identity": {"commit": "git-sha1:" + "4" * 40},
                    "version_evidence": None,
                    "observed_source_input_count": 1,
                },
            },
            "zeek_vendored_input_groups": {
                "fragment": {
                    "parent_source_revision": "git-sha1:" + "5" * 40,
                    "version_evidence": None,
                    "consumed_file_sha256": {"/src/fragment.h": "sha256:" + "6" * 64},
                }
            },
        },
        "header_attribution": {
            "system_header_packages": {
                "libc6-dev:amd64": {
                    "version": "2.43-new",
                    "source_package": "glibc",
                    "source_version": "2.43-new",
                }
            }
        },
    }
    return scanner, inventory, identity


def test_enrichment_preserves_findings_runtime_versions_unknowns_and_input_objects():
    scanner, inventory, identity = inputs()
    before = copy.deepcopy(scanner)
    result = sbom.render(scanner, inventory, identity)
    assert scanner == before
    assert result["components"][:1] == scanner["components"]
    assert result["dependencies"] == scanner["dependencies"]
    assert result["vulnerabilities"] == scanner["vulnerabilities"]
    by_ref = {c["bom-ref"]: c for c in result["components"]}
    assert by_ref["mediguard:source:broker"]["version"] == "2.8.0-dev.329"
    assert "version" not in by_ref["mediguard:source:unknown"]
    assert "version" not in by_ref["mediguard:vendored:fragment"]
    assert by_ref["mediguard:compiler-header:libc6-dev:amd64"]["version"] == "2.43-new"
    assert not any("scope" in c for c in result["components"][1:])
    assert result["compositions"] == [{"aggregate": "incomplete", "assemblies": ["root"]}]
    result["vulnerabilities"][0]["ratings"][0]["severity"] = "low"
    assert scanner == before


@pytest.mark.parametrize("field", ["runtime_config", "diff_ids"])
def test_enrichment_rejects_scanner_identity_mismatch(field):
    scanner, inventory, identity = inputs()
    identity[field] = "sha256:" + "9" * 64 if field == "runtime_config" else []
    with pytest.raises(ValueError, match="identities differ"):
        sbom.render(scanner, inventory, identity)


def test_enrichment_rejects_component_identity_collisions():
    scanner, inventory, identity = inputs()
    scanner["components"][0]["bom-ref"] = "mediguard:source:broker"
    with pytest.raises(ValueError, match="Duplicate SBOM component"):
        sbom.render(scanner, inventory, identity)


@pytest.mark.parametrize("kind", ["duplicate", "too_many"])
def test_archive_rejects_ambiguous_and_unbounded_member_lists(tmp_path, kind):
    path = tmp_path / "image.tar"
    with tarfile.open(path, "w") as archive:
        for number in range(2 if kind == "duplicate" else 129):
            member = tarfile.TarInfo("same" if kind == "duplicate" else str(number))
            archive.addfile(member, io.BytesIO(b""))
    with pytest.raises(ValueError, match="Ambiguous|Oversized"):
        sbom.verify_archive(path, "sha256:" + "0" * 64)


@pytest.mark.parametrize("raw", [b"[]", b"012345678"])
def test_json_evidence_rejects_non_objects_and_oversized_files(tmp_path, monkeypatch, raw):
    path = tmp_path / "input.json"
    path.write_bytes(raw)
    monkeypatch.setattr(sbom, "MAX_JSON", 8)
    with pytest.raises(ValueError, match="Expected an evidence object|Oversized"):
        sbom.json_input(path)
