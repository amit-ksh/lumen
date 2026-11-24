"""ADR-0060: SPECS is frozen; signal rules join the catalog beside it."""

from mediguard_api.detection.rules import (
    CATALOG,
    DNS_SPEC,
    ID_001_SPEC,
    ID_002_SPEC,
    RULE_FAMILY,
    SIGNAL_SPECS,
    SPECS,
    spec_digest,
)

# Recorded before the signal family existed. A silent predicate edit must force a new version.
PINNED_SPEC_DIGESTS = {
    "NET-001": "5cc092c9275abf87673c40c9de31ff857bc1ca454f084a196c31336e6f140a34",
    "NET-002": "62c566247d5372e583bfd64cfb853a6421a5921bf6bf343a5624d5f5793681f7",
    "NET-003": "1dd6b8416d500c57af65b3b86c1ec0515ceff0e48233ae06710495bda3ff857a",
    "SYS-001": "15942c84a33d1419bbec0135c5dab31f07e77cb1da74ca111dfb0ea4ec237d88",
    "NET-004": "9305a69cc06bb620e4bb42f1c7bc435c9ac0fa199654eb169f078a7aed05cf44",
}
PINNED_DNS_DIGEST = "c3e8a7b42ffa4a64b517dbb7ea84ef94fa4428bb4f41ca9685283045b152206c"
PINNED_ID_DIGESTS = {
    "ID-001": "c41e854b8f8ff4d6fbc83be0a05bd31a35af4af83b5e87a20b3f5a02f9a69d57",
    "ID-002": "0f897feb3d8d5237c445bc06b56535077187fcfe80c73958ca2d4f9835b4fc6c",
}


def test_frozen_specs_keep_their_recorded_digests() -> None:
    assert {str(spec["rule_id"]): spec_digest(spec) for spec in SPECS} == PINNED_SPEC_DIGESTS


def test_catalog_is_specs_plus_signal_specs_and_dns_is_not_a_connection_rule() -> None:
    assert CATALOG == (*SPECS, *SIGNAL_SPECS)
    assert [spec["rule_id"] for spec in SIGNAL_SPECS] == ["DNS-001", "ID-001", "ID-002"]
    assert all(spec["rule_id"] != "DNS-001" for spec in SPECS)
    assert spec_digest(DNS_SPEC) == PINNED_DNS_DIGEST
    assert {"ID-001": spec_digest(ID_001_SPEC), "ID-002": spec_digest(ID_002_SPEC)} == (
        PINNED_ID_DIGESTS
    )
    assert all(spec["rule_id"] not in PINNED_ID_DIGESTS for spec in SPECS)
    ids = [spec["rule_id"] for spec in CATALOG]
    assert len(ids) == len(set(ids))


def test_every_signal_rule_has_a_family_outside_its_spec_json() -> None:
    assert set(RULE_FAMILY) == {str(spec["rule_id"]) for spec in SIGNAL_SPECS}
    assert RULE_FAMILY["DNS-001"] == "dns"
    assert RULE_FAMILY["ID-001"] == RULE_FAMILY["ID-002"] == "identity"
    assert all("family" not in spec for spec in CATALOG)
