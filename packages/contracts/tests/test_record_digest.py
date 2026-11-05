from datetime import UTC, datetime
from decimal import Decimal, localcontext
from pathlib import Path
from uuid import uuid4

import pytest
from mediguard_contracts.fixture_catalog import approved_fixtures, reviewed_input
from mediguard_contracts.network import (
    MetadataDecodeError,
    SourceContext,
    normalize_connection,
    parse_connection,
    record_digest,
)

RAW = (Path(__file__).resolve().parents[3] / "data/fixtures/metadata-v1/normal.jsonl").read_bytes()


def test_complete_facts_digest_ignores_uid_and_equivalent_numeric_encoding():
    original = parse_connection(RAW)
    equivalent = parse_connection(
        RAW.replace(b"SyntheticC001", b"FreshUID").replace(b"0.125", b"0.125000")
    )
    assert record_digest(original) == record_digest(equivalent)
    for before, after in [
        (b'"resp_pkts":3', b'"resp_pkts":4'),
        (b'"orig_bytes":0', b'"orig_bytes":1'),
        (b'"missed_bytes":0', b'"missed_bytes":null'),
    ]:
        assert before in RAW
        assert record_digest(original) != record_digest(
            parse_connection(RAW.replace(before, after))
        )
    assert record_digest(parse_connection(RAW.replace(b"0.125", b"0e-100"))) == record_digest(
        parse_connection(RAW.replace(b"0.125", b"-0.000"))
    )


def test_scaling_and_submicrosecond_rejection_do_not_depend_on_decimal_context():
    raw = RAW.replace(b"0.125", b"0.123456789012345678901234567890123456789")
    with localcontext() as context:
        context.prec = 9
        record = parse_connection(raw)
        event = normalize_connection(
            record,
            SourceContext(
                tenant_id=uuid4(),
                sensor_id=uuid4(),
                source_session_id=uuid4(),
                capture_segment_id=uuid4(),
                source_type="fixture",
                fixture_id="metadata-v1-normal",
            ),
            "normal-001",
            event_id=uuid4(),
            received_at=datetime(2026, 11, 5, tzinfo=UTC),
        )
        assert event.duration_ms == Decimal("123.456789012345678901234567890123456789")
        assert record.observed_us == 1793860200123456
        with pytest.raises(MetadataDecodeError):
            parse_connection(
                RAW.replace(b"1793860200.123456", b"1793860200.12345600000000000000000001")
            )


@pytest.mark.parametrize("number", [b"1e-101", b"0e-999999999", b"0." + b"1" * 101])
def test_numeric_encoding_is_bounded_before_hash_or_database(number):
    with pytest.raises(MetadataDecodeError):
        parse_connection(RAW.replace(b"0.125", number))


def test_keyed_reviewed_input_is_immutable_and_pinned_to_same_bytes():
    approved, records = reviewed_input("metadata-v1-normal")
    assert approved == approved_fixtures()[0]
    assert records == (("normal-001", parse_connection(RAW)),)
    with pytest.raises(ValueError):
        records[0][1].uid = "CannotMutate"
    with pytest.raises(ValueError):
        reviewed_input("../unreviewed")
