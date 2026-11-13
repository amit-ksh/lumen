"""Enrich the reviewed runtime CycloneDX scan with observed compiler inputs."""

import argparse
import copy
import hashlib
import json
import re
import tarfile
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
MAX_JSON = 16 * 1024 * 1024


def json_input(path: Path) -> tuple[dict[str, Any], str]:
    with path.open("rb") as stream:
        raw = stream.read(MAX_JSON + 1)
    if len(raw) > MAX_JSON:
        raise ValueError("Oversized SBOM evidence input")
    value = json.loads(raw)
    if not isinstance(value, dict):
        raise ValueError("Expected an evidence object")
    return value, "sha256:" + hashlib.sha256(raw).hexdigest()


def verify_archive(path: Path, image: str) -> dict[str, Any]:
    if path.stat().st_size > 512 * 1024 * 1024:
        raise ValueError("Oversized runtime image archive")
    with tarfile.open(path, "r:") as archive:
        members: list[tarfile.TarInfo] = []
        for member in archive:
            if len(members) >= 128:
                raise ValueError("Oversized runtime image member list")
            members.append(member)
        if len({m.name for m in members}) != len(members):
            raise ValueError("Ambiguous runtime image archive")

        def blob(descriptor: dict[str, Any]) -> bytes:
            digest = descriptor["digest"]
            if not re.fullmatch(r"sha256:[a-f0-9]{64}", digest):
                raise ValueError("Unsupported image descriptor digest")
            member = archive.getmember("blobs/sha256/" + digest[7:])
            if not member.isfile() or member.size != descriptor["size"]:
                raise ValueError("Image descriptor size/type mismatch")
            stream = archive.extractfile(member)
            if stream is None:
                raise ValueError("Missing image descriptor")
            if member.size > MAX_JSON:
                raise ValueError("Oversized image metadata")
            raw = stream.read()
            if "sha256:" + hashlib.sha256(raw).hexdigest() != digest:
                raise ValueError("Image descriptor digest mismatch")
            return raw

        index_member = archive.getmember("index.json")
        if not index_member.isfile() or index_member.size > MAX_JSON:
            raise ValueError("Invalid image archive index")
        stream = archive.extractfile(index_member)
        if stream is None:
            raise ValueError("Missing image archive index")
        index = json.load(stream)
        if len(index["manifests"]) != 1 or index["manifests"][0]["digest"] != image:
            raise ValueError("Runtime image index identity mismatch")
        indexed = json.loads(blob(index["manifests"][0]))
        matches = [
            entry
            for entry in indexed["manifests"]
            if entry.get("platform") == {"architecture": "amd64", "os": "linux"}
        ]
        if len(matches) != 1:
            raise ValueError("Missing or ambiguous linux/amd64 image manifest")
        manifest = json.loads(blob(matches[0]))
        config = json.loads(blob(manifest["config"]))
        if config.get("architecture") != "amd64" or config.get("os") != "linux":
            raise ValueError("Runtime config platform mismatch")
        for layer in manifest["layers"]:
            digest = layer["digest"]
            if not re.fullmatch(r"sha256:[a-f0-9]{64}", digest):
                raise ValueError("Unsupported image layer digest")
            member = archive.getmember("blobs/sha256/" + digest[7:])
            if not member.isfile() or member.size != layer["size"]:
                raise ValueError("Image layer size/type mismatch")
            stream = archive.extractfile(member)
            if stream is None:
                raise ValueError("Missing image layer")
            checksum = hashlib.sha256()
            with stream:
                while chunk := stream.read(1024 * 1024):
                    checksum.update(chunk)
            if "sha256:" + checksum.hexdigest() != digest:
                raise ValueError("Image layer digest mismatch")
        return {
            "runtime_index": image,
            "runtime_manifest": matches[0]["digest"],
            "runtime_config": manifest["config"]["digest"],
            "layer_blobs_verified": len(manifest["layers"]),
            "diff_ids": config["rootfs"]["diff_ids"],
        }


def render(
    scanner: dict[str, Any], inventory: dict[str, Any], identities: dict[str, Any]
) -> dict[str, Any]:
    if scanner.get("bomFormat") != "CycloneDX" or scanner.get("specVersion") != "1.7":
        raise ValueError("Expected reviewed CycloneDX 1.7 scanner evidence")
    root = scanner["metadata"]["component"]
    properties = root.get("properties", [])
    configs = [p["value"] for p in properties if p["name"] == "aquasecurity:trivy:ImageID"]
    diff_ids = [p["value"] for p in properties if p["name"] == "aquasecurity:trivy:DiffID"]
    if configs != [identities["runtime_config"]] or Counter(diff_ids) != Counter(
        identities["diff_ids"]
    ):
        raise ValueError("Scanner and runtime archive identities differ")
    result = copy.deepcopy(scanner)
    result["serialNumber"] = "urn:uuid:" + str(uuid4())
    result["version"] = 1
    metadata = result["metadata"]
    observed = metadata["timestamp"]
    metadata["timestamp"] = datetime.now(UTC).isoformat()
    metadata.setdefault("properties", []).extend(
        {"name": "mediguard:" + key, "value": str(value)}
        for key, value in {
            **{k: v for k, v in identities.items() if k != "diff_ids"},
            "scanner_timestamp": observed,
            "scanner_serial_number": scanner.get("serialNumber", "unknown"),
            "observation": (
                "Runtime scan plus runtime-target compiler inputs; code retention is not inferred"
            ),
            "embedded_advisory_assessment": "incomplete; prior findings remain unwaived",
        }.items()
    )
    metadata.setdefault("lifecycles", []).append({"phase": "post-build"})
    metadata["tools"]["components"].append(
        {"type": "application", "name": "MediGuard Zeek SBOM enrichment"}
    )
    additions = []
    catalog = inventory["component_catalog"]
    metadata["properties"].append(
        {
            "name": "mediguard:local_build_patch_inputs",
            "value": json.dumps(catalog["local_build_and_patch_inputs"], sort_keys=True),
        }
    )
    for name, row in catalog["locked_source_components"].items():
        source = row["source_identity"]
        evidence = row["version_evidence"]
        component = {
            "bom-ref": "mediguard:source:" + name,
            "type": "application" if name in {"zeek", "util-upstream"} else "library",
            "name": source.get("repository", name),
            "properties": [
                {"name": "mediguard:observation", "value": "locked_source_build_input"},
                {"name": "mediguard:source_identity", "value": json.dumps(source, sort_keys=True)},
                {
                    "name": "mediguard:source_input_count",
                    "value": str(row["observed_source_input_count"]),
                },
                {
                    "name": "mediguard:release_version",
                    "value": "declared" if evidence else "unknown",
                },
            ],
        }
        if "repository" in source and "commit" in source:
            component["externalReferences"] = [
                {
                    "type": "vcs",
                    "url": "https://github.com/"
                    + source["repository"]
                    + "/tree/"
                    + source["commit"].removeprefix("git-sha1:"),
                }
            ]
        elif "url" in source:
            component["externalReferences"] = [{"type": "distribution", "url": source["url"]}]
        if evidence:
            component["version"] = evidence["declared_version"]
            component["properties"].append(
                {
                    "name": "mediguard:version_evidence",
                    "value": json.dumps(evidence, sort_keys=True),
                }
            )
        additions.append(component)
    for name, row in catalog["zeek_vendored_input_groups"].items():
        evidence = row["version_evidence"]
        component = {
            "bom-ref": "mediguard:vendored:" + name,
            "type": "library",
            "name": name,
            "properties": [
                {"name": "mediguard:observation", "value": "consumed_vendored_source_files"},
                {
                    "name": "mediguard:parent_source_revision",
                    "value": row["parent_source_revision"],
                },
                {
                    "name": "mediguard:release_version",
                    "value": "declared" if evidence else "unknown",
                },
            ],
            "components": [],
        }
        if evidence:
            component["version"] = evidence["declared_version"]
        for path, digest in row["consumed_file_sha256"].items():
            if not re.fullmatch(r"sha256:[a-f0-9]{64}", digest):
                raise ValueError("Invalid consumed-source checksum")
            component["components"].append(
                {
                    "bom-ref": "mediguard:source-file:" + path,
                    "type": "file",
                    "name": path,
                    "hashes": [{"alg": "SHA-256", "content": digest[7:]}],
                }
            )
        additions.append(component)
    for name, row in inventory["header_attribution"]["system_header_packages"].items():
        additions.append(
            {
                "bom-ref": "mediguard:compiler-header:" + name,
                "type": "library",
                "name": name,
                "version": row["version"],
                "properties": [
                    {"name": "mediguard:observation", "value": "compiler_header_package"},
                    {"name": "mediguard:source_package", "value": row["source_package"]},
                    {"name": "mediguard:source_version", "value": row["source_version"]},
                ],
            }
        )
    result["components"].extend(additions)
    # Compiler consumption is not proof of a runtime call graph, so add no dependency edges.
    result.setdefault("compositions", []).append(
        {"aggregate": "incomplete", "assemblies": [root["bom-ref"]]}
    )
    refs: set[str] = set()

    def unique(component: dict[str, Any]) -> None:
        ref = component.get("bom-ref")
        if ref is not None:
            if ref in refs:
                raise ValueError("Duplicate SBOM component identity")
            refs.add(ref)
        for child in component.get("components", []):
            unique(child)

    unique(metadata["component"])
    for component in metadata["tools"]["components"] + result["components"]:
        unique(component)
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scan-sbom", type=Path, required=True)
    parser.add_argument("--compile-inputs", type=Path, required=True)
    parser.add_argument("--image-archive", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    scanner, scan_hash = json_input(args.scan_sbom)
    inventory, inventory_hash = json_input(args.compile_inputs)
    runtime, runtime_hash = json_input(ROOT / "infra/zeek/runtime-source-candidate-review.json")
    compilation, _ = json_input(ROOT / "infra/zeek/compile-input-candidate-review.json")
    if (
        scan_hash != runtime["scanner"]["results"]["sbom"]["report_sha256"]
        or inventory_hash != compilation["proofs_sha256"].get(args.compile_inputs.name)
        or runtime_hash
        != compilation["inputs_sha256"]["infra/zeek/runtime-source-candidate-review.json"]
        or inventory["source_lock_sha256"]
        != compilation["inputs_sha256"]["infra/zeek/source.lock.json"]
        or runtime["runtime"]["source_image"] != compilation["compile_inputs"]["source_image"]
    ):
        raise ValueError("SBOM inputs do not match reviewed build/scan evidence")
    identity = verify_archive(args.image_archive, runtime["runtime"]["image"])
    identity.update(
        {
            "source_image": runtime["runtime"]["source_image"],
            "scanner_sbom_sha256": scan_hash,
            "compile_inventory_sha256": inventory_hash,
            "source_lock_sha256": inventory["source_lock_sha256"],
        }
    )
    output = render(scanner, inventory, identity)
    args.output.write_text(
        json.dumps(output, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n"
    )
    print(
        json.dumps(
            {
                "components": len(output["components"]),
                "vulnerabilities": len(output.get("vulnerabilities", [])),
                "image_binding": identity,
                "composition": "incomplete",
            }
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
