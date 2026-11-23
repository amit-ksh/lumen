import hashlib
import json
import struct
from pathlib import Path

import pytest
from mediguard_contracts import pcap_catalog
from mediguard_contracts.pcap_catalog import (
    PcapEntry,
    approved_pcaps,
    checked_pcap,
    parse_catalog,
    reviewed_pcap_input,
)
from mediguard_contracts.pcap_catalog import (
    pcap_catalog as load_catalog,
)
from pydantic import ValidationError

from scripts.pcap_catalog_build import build
from scripts.synthetic_pcap_failures import assert_zero_payload, datasets, failure_capture

ROOT = Path(__file__).resolve().parents[3]
PACKAGED = Path(__file__).resolve().parents[1] / "src/mediguard_contracts/fixtures/pcap-v1"
NATIVE = ROOT / "data/fixtures/zeek-9.0.1"


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def test_catalog_equals_a_fresh_build_from_generators_and_native_outputs():
    catalog, logs = build()
    assert json.loads((PACKAGED / "catalog.json").read_bytes()) == catalog
    for name, data in logs.items():
        assert (PACKAGED / name).read_bytes() == data == (NATIVE / name).read_bytes()


def test_runtime_pin_is_the_strict_container_image_and_digest():
    runtime = json.loads((ROOT / "infra/zeek/runtime.json").read_text(encoding="utf-8"))
    pin = load_catalog().runtime
    assert pin.image == runtime["image"] and runtime["image"].endswith("@sha256:" + pin.digest)
    assert pin.profile == runtime["profile"] == "strict-metadata-v1"


def test_only_natively_run_entries_are_registrable_and_pending_entries_stay_unavailable():
    catalog = load_catalog()
    pending = {item.catalog_id for item in catalog.entries if item.zeek_output is None}
    assert pending == {"pcap-v1-failures", "pcap-v1-failure-near-miss"}
    offered = {item.catalog_id for item in approved_pcaps()}
    assert offered == {"pcap-v1-header", "pcap-v1-matrix"}
    for catalog_id in (*pending, "pcap-v1-unknown", "../pcap-v1-header", "metadata-v1-normal"):
        with pytest.raises(ValueError):
            reviewed_pcap_input(catalog_id)


def test_reviewed_input_derives_facts_with_zero_application_observations():
    approved, rows = reviewed_pcap_input("pcap-v1-matrix")
    assert approved.record_count == 7 == len(rows)
    assert approved.provenance == "reviewed_synthetic_pcap" and approved.source_type == "zeek"
    assert approved.zeek_runtime_digest == load_catalog().runtime.digest
    assert all(
        record.service is None and record.orig_bytes in {0, None} and record.resp_bytes in {0, None}
        for _, record in rows
    )


def test_catalog_digest_mismatch_is_refused_for_content_and_for_pins():
    catalog = load_catalog()
    entry = next(item for item in catalog.entries if item.catalog_id == "pcap-v1-header")
    raw = (PACKAGED / "header.jsonl").read_bytes()
    checked_pcap(catalog, entry, raw)
    with pytest.raises(ValueError, match="catalog digest"):
        checked_pcap(catalog, entry, raw.replace(b'"conn_state":"SF"', b'"conn_state":"S0"'))
    with pytest.raises(ValueError, match="catalog digest"):
        checked_pcap(catalog, entry, raw + b"\n")
    raw_catalog = json.loads((PACKAGED / "catalog.json").read_bytes())
    raw_catalog["runtime"]["digest"] = "0" * 64
    with pytest.raises(ValidationError):
        parse_catalog(json.dumps(raw_catalog).encode())
    raw_catalog = json.loads((PACKAGED / "catalog.json").read_bytes())
    raw_catalog["entries"][0]["stable_record_keys"].append("extra-key")
    with pytest.raises(ValidationError):
        parse_catalog(json.dumps(raw_catalog).encode())


def test_application_claims_in_a_reviewed_log_are_refused():
    catalog = load_catalog()
    entry = next(item for item in catalog.entries if item.catalog_id == "pcap-v1-header")
    raw = (PACKAGED / "header.jsonl").read_bytes()
    claimed = raw.replace(b'"orig_bytes":0', b'"orig_bytes":512')
    forged = entry.model_copy(
        update={"zeek_output": entry.zeek_output.model_copy(update={"sha256": sha(claimed)})}
    )
    with pytest.raises(ValueError, match="application observations"):
        checked_pcap(catalog, forged, claimed)


def test_catalog_refuses_nonzero_payload_declaration_and_unknown_fields():
    base = json.loads((PACKAGED / "catalog.json").read_bytes())
    entry = base["entries"][0]
    with pytest.raises(ValidationError):
        PcapEntry.model_validate({**entry, "payload_bytes": 1})
    with pytest.raises(ValidationError):
        PcapEntry.model_validate({**entry, "interface": "eth0"})
    with pytest.raises(ValueError):
        parse_catalog(b'{"schema_version":1,"schema_version":1}')


def test_every_generated_capture_is_header_only_and_matches_its_catalog_digest():
    entries = {item.dataset: item for item in load_catalog().entries}
    assert set(entries) == set(datasets())
    for name, (capture, count) in datasets().items():
        assert assert_zero_payload(capture) == entries[name].packet_count
        assert sha(capture) == entries[name].pcap_sha256
        assert entries[name].expected_events == count and entries[name].payload_bytes == 0


def test_zero_payload_assertion_refuses_a_single_application_byte():
    capture = bytearray(failure_capture(1))
    # Append one byte to the only packet and keep the pcap record lengths consistent with it.
    captured = struct.unpack("<I", capture[32:36])[0]
    capture[32:36] = struct.pack("<I", captured + 1)
    capture[36:40] = struct.pack("<I", captured + 1)
    capture += b"A"
    with pytest.raises(ValueError, match="payload_bytes_present"):
        assert_zero_payload(bytes(capture))
    with pytest.raises(ValueError, match="truncated_packet"):
        assert_zero_payload(failure_capture(1)[:-1])
    with pytest.raises(ValueError, match="unsupported_capture_header"):
        assert_zero_payload(b"not a pcap" * 4)


def test_failure_captures_are_exact_s0_and_rej_shapes():
    # 6 failures alternate S0 (SYN only) and REJ (SYN then RST|ACK): 6 SYNs + 3 RSTs.
    assert assert_zero_payload(failure_capture(6)) == 9
    assert assert_zero_payload(failure_capture(4)) == 6
    with pytest.raises(ValueError):
        failure_capture(0)


def test_module_exposes_no_path_or_interface_reader():
    public = {name for name in dir(pcap_catalog) if not name.startswith("_")}
    assert not {"read_path", "open_pcap", "capture_interface"} & public
