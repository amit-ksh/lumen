"""Rebuild the reviewed PCAP catalog from the fixed generators and native Zeek outputs.

No input path, interface or script argument exists. Conn logs are copied only from the already
reviewed ``data/fixtures/zeek-9.0.1`` outputs, whose digests ``mg zeek-verify`` re-proves against
the pinned image. Datasets without such an output are catalogued as not yet run through Zeek.
"""

import hashlib
import json
import sys
from pathlib import Path

from scripts.synthetic_pcap_failures import assert_zero_payload, datasets

ROOT = Path(__file__).resolve().parents[1]
NATIVE = ROOT / "data/fixtures/zeek-9.0.1"
TARGET = ROOT / "packages/contracts/src/mediguard_contracts/fixtures/pcap-v1"
GENERATORS = {
    "header": "scripts/synthetic_pcap.py",
    "matrix": "scripts/synthetic_pcap.py",
    "failures": "scripts/synthetic_pcap_failures.py",
    "failure-near-miss": "scripts/synthetic_pcap_failures.py",
}


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def build() -> tuple[dict[str, object], dict[str, bytes]]:
    runtime = json.loads((ROOT / "infra/zeek/runtime.json").read_text(encoding="utf-8"))
    manifest = json.loads((NATIVE / "manifest.json").read_text(encoding="utf-8"))
    logs: dict[str, bytes] = {}
    entries = []
    for name, (capture, count) in datasets().items():
        packets = assert_zero_payload(capture)
        native = NATIVE / (name + ".jsonl")
        output: dict[str, str] | None = None
        if name in manifest["datasets"] and native.exists():
            raw = native.read_bytes()
            if digest(raw) != manifest["datasets"][name]["output_sha256"]:
                raise ValueError("native_output_drift")
            if digest(capture) != manifest["datasets"][name]["input_sha256"]:
                raise ValueError("generator_output_drift")
            logs[name + ".jsonl"] = raw
            output = {
                "file": name + ".jsonl",
                "sha256": digest(raw),
                "status": "native_zeek_9.0.1",
            }
        entries.append(
            {
                "catalog_id": "pcap-v1-" + name,
                "dataset": name,
                "generator": {
                    "script": GENERATORS[name],
                    "sha256": digest((ROOT / GENERATORS[name]).read_bytes()),
                },
                "pcap_sha256": digest(capture),
                "packet_count": packets,
                "payload_bytes": 0,
                "expected_events": count,
                "stable_record_keys": [f"pcap-v1-{name}-{i:03}" for i in range(1, count + 1)],
                "zeek_output": output,
            }
        )
    catalog = {
        "schema_version": 1,
        "runtime": {
            "image": runtime["image"],
            "digest": runtime["image"].split("@sha256:")[1],
            "profile": runtime["profile"],
            "profile_sha256": manifest["profile_sha256"],
        },
        "entries": entries,
    }
    return catalog, logs


def main() -> int:
    check = "--check" in sys.argv[1:]
    catalog, logs = build()
    files = {"catalog.json": (json.dumps(catalog, indent=2) + "\n").encode(), **logs}
    TARGET.mkdir(exist_ok=True)
    for name, data in files.items():
        path = TARGET / name
        if check:
            if not path.exists() or path.read_bytes() != data:
                print("error: pcap_catalog_drift " + name)
                return 1
        else:
            path.write_bytes(data)
    print("pcap_catalog: " + ("verified" if check else "written"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
