import json
from datetime import UTC, datetime
from uuid import UUID

import pytest
from mediguard_contracts.dns import (
    ZeekDnsQuery,
    dns_fingerprint,
    dns_record_digest,
    normalize_domain_suffix,
    normalize_name,
    parse_dns_query,
    suffix_matches,
)
from mediguard_contracts.network import (
    MetadataDecodeError,
    SourceContext,
    normalize_connection,
    parse_connection,
    record_digest,
)

BASE = {
    "ts": 1700000000.25,
    "uid": "CDns001",
    "id.orig_h": "192.0.2.10",
    "id.resp_h": "198.51.100.53",
    "id.resp_p": 53,
    "proto": "udp",
    "query": "Telemetry.Corp.TEST.",
    "qtype_name": "A",
    "rcode_name": "NOERROR",
    "answers": ["203.0.113.7"],
}


def line(**overrides):
    return json.dumps({**BASE, **overrides}).encode()


def test_valid_row_is_normalized_and_exact():
    record = parse_dns_query(line())
    assert record.normalized_query == "telemetry.corp.test"
    assert record.observed_us == 1_700_000_000_250_000
    assert [str(a) for a in record.answers] == ["203.0.113.7"]


@pytest.mark.parametrize(
    "extra",
    [
        {"id.orig_p": 40000},  # source port is not on the allowlist
        {"answers_text": "x"},
        {"TTLs": [1.0]},
        {"payload": "AAAA"},
        {"trans_id": 7},
        {"AA": False},
    ],
)
def test_unknown_fields_are_rejected(extra):
    with pytest.raises(MetadataDecodeError) as raised:
        parse_dns_query(line(**extra))
    assert raised.value.code == "invalid_dns_query"


@pytest.mark.parametrize(
    "query",
    ["example.com", "host.local", "corp.test.evil.com", "evil.localhost", "a..test"],
)
def test_non_reserved_or_malformed_names_are_rejected(query):
    with pytest.raises(MetadataDecodeError):
        parse_dns_query(line(query=query))


def test_underscore_service_labels_are_allowed_but_hyphen_edges_are_not():
    assert parse_dns_query(line(query="_sip._tcp.corp.test", qtype_name="SRV"))
    assert parse_dns_query(line(query="_script_.test")).normalized_query == "_script_.test"
    for bad in ("-a.test", "a-.test", "a.-b.test"):
        with pytest.raises(MetadataDecodeError):
            parse_dns_query(line(query=bad))


def test_reserved_tlds_and_reverse_names_only_for_ptr():
    for name in ("a.test", "a.example", "a.invalid", "TEST", "x.y.EXAMPLE."):
        parse_dns_query(line(query=name))
    ptr = "7.113.0.203.in-addr.arpa"
    assert parse_dns_query(line(query=ptr, qtype_name="PTR")).qtype_name == "PTR"
    with pytest.raises(MetadataDecodeError):
        parse_dns_query(line(query=ptr, qtype_name="A"))
    with pytest.raises(MetadataDecodeError):
        parse_dns_query(line(query="evil.arpa", qtype_name="PTR"))


def test_length_label_and_idna_bounds():
    with pytest.raises(MetadataDecodeError):
        parse_dns_query(line(query="a" * 64 + ".test"))
    padded = ".".join(["b" * 61, "c" * 61, "d" * 61, "e" * 62]) + ".test"
    assert len(padded) == 253
    assert parse_dns_query(line(query=padded)).normalized_query == padded
    with pytest.raises(MetadataDecodeError):
        parse_dns_query(line(query="d" + padded))
    assert normalize_name("bücher.test") == "xn--bcher-kva.test"
    with pytest.raises(ValueError):
        normalize_name("bad name.test")
    with pytest.raises(ValueError):
        normalize_name("x\x00.test")


@pytest.mark.parametrize(
    "overrides",
    [
        {"qtype_name": "TXT"},
        {"qtype_name": "MX"},
        {"rcode_name": "WEIRD"},
        {"proto": "icmp"},
        {"answers": ["not-an-ip"]},
        {"answers": ["198.51.100.1"] * 9},
        {"answers": ["alias.corp.test"]},
        {"answers": [1]},
        {"ts": "1700000000"},
        {"ts": True},
        {"id.resp_p": "53"},
        {"id.orig_h": "not-an-ip"},
        {"uid": "bad uid!"},
    ],
)
def test_field_enums_and_types_are_strict(overrides):
    with pytest.raises(MetadataDecodeError):
        parse_dns_query(line(**overrides))


def test_duplicate_keys_nonfinite_and_oversize_rejected():
    with pytest.raises(MetadataDecodeError) as dup:
        parse_dns_query(b'{"ts":1,"ts":2}')
    assert dup.value.code == "duplicate_json_key"
    with pytest.raises(MetadataDecodeError) as nan:
        parse_dns_query(b'{"ts":NaN}')
    assert nan.value.code == "nonfinite_number"
    with pytest.raises(MetadataDecodeError) as big:
        parse_dns_query(b" " * 20_000)
    assert big.value.code == "line_too_large"
    with pytest.raises(MetadataDecodeError):
        parse_dns_query(b"[]")


def test_fingerprint_and_digest_are_stable_and_uid_independent():
    first = parse_dns_query(line())
    other_uid = parse_dns_query(line(uid="FreshUid9"))
    ids = {"tenant_id": UUID(int=1), "sensor_id": UUID(int=2), "stable_record_key": "k1"}
    assert dns_fingerprint(first, **ids) == dns_fingerprint(other_uid, **ids)
    assert len(dns_fingerprint(first, **ids)) == 64
    assert dns_record_digest(first) == dns_record_digest(other_uid)
    case_variant = parse_dns_query(line(query="TELEMETRY.corp.test"))
    assert dns_record_digest(case_variant) == dns_record_digest(first)
    changed = parse_dns_query(line(answers=["203.0.113.8"]))
    assert dns_record_digest(changed) != dns_record_digest(first)
    other_sensor = {**ids, "sensor_id": UUID(int=3)}
    assert dns_fingerprint(first, **other_sensor) != dns_fingerprint(first, **ids)
    other_key = {**ids, "stable_record_key": "k2"}
    assert dns_fingerprint(first, **other_key) != dns_fingerprint(first, **ids)


def test_conn_canonical_event_identity_is_byte_identical():
    """The DNS contract must never change conn ids or fingerprints (ADR-0047)."""
    raw = (
        b'{"ts":1700000000.25,"uid":"CAbc123","id.orig_h":"192.0.2.10","id.orig_p":40000,'
        b'"id.resp_h":"198.51.100.20","id.resp_p":443,"proto":"tcp","conn_state":"SF",'
        b'"orig_bytes":10,"resp_bytes":20}'
    )
    record = parse_connection(raw)
    context = SourceContext(
        tenant_id=UUID(int=1),
        sensor_id=UUID(int=2),
        source_session_id=UUID(int=3),
        capture_segment_id=UUID(int=4),
        source_type="fixture",
        fixture_id="golden-1",
    )
    event = normalize_connection(
        record,
        context,
        "golden-key-1",
        event_id=UUID(int=9),
        received_at=datetime(2026, 1, 1, tzinfo=UTC),
    )
    # Values recorded from the conn code before the DNS contract existed.
    assert event.event_fingerprint == (
        "3f1896256bcc2e87d1f7b75901ec60810d0085bfa3aaca92cbd1e3acb09662bb"
    )
    assert record_digest(record) == (
        "c1aafb024e0ef3fced4509b2577068d79e0ffe8586f8d1b372c88ebf01e76fbc"
    )
    assert event.fingerprint_version == 1 and event.schema_version == 1
    with pytest.raises(MetadataDecodeError):
        parse_connection(line())  # a DNS row is not a conn row


def test_suffix_matching_is_label_bounded_and_case_insensitive():
    approved = normalize_domain_suffix("Corp.EXAMPLE.test.")
    assert approved == "corp.example.test"
    assert suffix_matches("corp.example.test", approved)
    assert suffix_matches("a.b.corp.example.test", approved)
    assert not suffix_matches("evilcorp.example.test", approved)
    assert not suffix_matches("corp.example.test.evil.test", approved)
    for bad in ("example.com", "x", "a.b", ""):
        with pytest.raises(ValueError):
            normalize_domain_suffix(bad)
    assert normalize_domain_suffix("in-addr.arpa") == "in-addr.arpa"


def test_model_is_frozen_and_forbids_extras():
    record = parse_dns_query(line())
    assert isinstance(record, ZeekDnsQuery)
    with pytest.raises(ValueError):
        record.uid = "x"
