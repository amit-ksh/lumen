import json

import pytest
from mediguard_contracts.identity import (
    PassiveIdentityObservation,
    identity_fingerprint,
    identity_record_digest,
    normalize_mac,
    parse_identity_observation,
)
from mediguard_contracts.identity_catalog import identity_catalog, reviewed_identity_input
from mediguard_contracts.network import MetadataDecodeError

DHCP = {
    "ts": 1793860210,
    "uid": "CIdent001",
    "kind": "dhcp_lease",
    "mac": "02:00:5e:10:00:01",
    "ip": "192.0.2.21",
    "lease_seconds": 3600,
}
ARP = {k: v for k, v in DHCP.items() if k != "lease_seconds"} | {"kind": "arp_observation"}


def line(**overrides):
    value = {**DHCP, **overrides}
    return json.dumps({k: v for k, v in value.items() if v is not ...}).encode()


def test_mac_is_normalized_and_only_the_synthetic_prefix_is_accepted():
    assert normalize_mac("02-00-5E-10-00-01") == "02:00:5e:10:00:01"
    assert normalize_mac("02:00:5E:10:00:01") == "02:00:5e:10:00:01"
    for bad in (
        "00:1a:2b:3c:4d:5e",  # a vendor (universally administered) address
        "06:00:5e:10:00:01",  # locally administered but not the 02 synthetic octet
        "03:00:5e:10:00:01",  # multicast bit
        "02:00:5e:10:00",
        "02:00:5e:10:00:01:02",
        "02005e100001",
        "02:00:5e:10:00:0g",
        "",
    ):
        with pytest.raises(ValueError):
            normalize_mac(bad)


def test_valid_rows_parse_with_exact_time_and_derived_values():
    dhcp = parse_identity_observation(line())
    arp = parse_identity_observation(json.dumps(ARP).encode())
    assert dhcp.kind == "dhcp_lease" and dhcp.lease_seconds == 3600
    assert arp.kind == "arp_observation" and arp.lease_seconds is None
    assert dhcp.observed_us == 1793860210 * 1_000_000
    assert dhcp.observed_at.isoformat() == "2026-11-05T06:30:10+00:00"


@pytest.mark.parametrize(
    "extra",
    [
        {"hostname": "pump-7"},
        {"client_id": "01:aa"},
        {"vendor_class": "MSFT 5.0"},
        {"fqdn": "pump.example.test"},
        {"options": ["53"]},
        {"payload": "AAAA"},
        {"id.orig_h": "192.0.2.1"},
        {"tenant_id": "x"},
    ],
)
def test_excluded_and_unknown_fields_are_rejected(extra):
    with pytest.raises(MetadataDecodeError) as excinfo:
        parse_identity_observation(line(**extra))
    assert excinfo.value.code == "invalid_identity_observation"


@pytest.mark.parametrize(
    "overrides",
    [
        {"lease_seconds": 59},
        {"lease_seconds": 604801},
        {"lease_seconds": ...},
        {"lease_seconds": "3600"},
        {"kind": "arp_observation"},  # lease_seconds is DHCP only
        {"kind": "dns"},
        {"mac": "00:1a:2b:3c:4d:5e"},
        {"ip": "not-an-ip"},
        {"ip": "0.0.0.0"},
        {"ip": "224.0.0.1"},
        {"segment": "Bad Segment"},
        {"ts": "1793860210"},
        {"ts": -1},
        {"uid": "bad uid"},
    ],
)
def test_malformed_rows_are_rejected(overrides):
    with pytest.raises(MetadataDecodeError):
        parse_identity_observation(line(**overrides))


def test_duplicate_keys_nonfinite_numbers_and_oversize_lines_are_rejected():
    with pytest.raises(MetadataDecodeError) as dup:
        parse_identity_observation(b'{"ts":1,"ts":2}')
    assert dup.value.code == "duplicate_json_key"
    with pytest.raises(MetadataDecodeError) as nan:
        parse_identity_observation(b'{"ts":NaN}')
    assert nan.value.code == "nonfinite_number"
    with pytest.raises(MetadataDecodeError) as big:
        parse_identity_observation(b" " * 70_000)
    assert big.value.code == "line_too_large"
    with pytest.raises(MetadataDecodeError):
        parse_identity_observation(b"[1]")


def test_digest_and_fingerprint_are_stable_and_server_bound():
    record = PassiveIdentityObservation.model_validate(DHCP)
    same = PassiveIdentityObservation.model_validate({**DHCP, "uid": "COther9"})
    other = PassiveIdentityObservation.model_validate({**DHCP, "ip": "192.0.2.22"})
    assert identity_record_digest(record) == identity_record_digest(same)  # source uid excluded
    assert identity_record_digest(record) != identity_record_digest(other)
    a = identity_fingerprint(record, tenant_id="t1", sensor_id="s1", stable_record_key="k")
    assert a == identity_fingerprint(record, tenant_id="t1", sensor_id="s1", stable_record_key="k")
    assert a != identity_fingerprint(record, tenant_id="t2", sensor_id="s1", stable_record_key="k")
    assert a != identity_fingerprint(record, tenant_id="t1", sensor_id="s2", stable_record_key="k")


def test_packaged_fixtures_are_digest_pinned_synthetic_and_validated():
    catalog = identity_catalog()
    assert catalog.provenance == "hand_authored_synthetic"
    assert {item.fixture_id for item in catalog.fixtures} == {
        "identity-v1-positive",
        "identity-v1-near-misses",
    }
    for entry in catalog.fixtures:
        _, rows = reviewed_identity_input(entry.fixture_id)
        assert len(rows) == entry.record_count
        assert all(record.mac.startswith("02:") for _, _, record in rows)
    with pytest.raises(ValueError):
        reviewed_identity_input("identity-v1-unknown")
    with pytest.raises(ValueError):
        reviewed_identity_input("../../etc/passwd")
