from datetime import UTC, datetime
from uuid import uuid4

import pytest
from mediguard_api import pagination
from mediguard_api.auth.proofs import SessionProofs
from mediguard_api.errors import ApiError
from mediguard_api.investigations.schemas import InvestigationQuery, SensorEpisodeView
from pydantic import ValidationError


def test_legacy_event_cursor_bytes_remain_compatible_and_typed_kinds_remain_distinct():
    import base64

    proofs = SessionProofs("fictional-pagination-fixture-" * 2)
    context = pagination.binding(proofs, uuid4(), uuid4(), "alerts-v1", "{}")
    at, identifier = datetime(2026, 11, 5, tzinfo=UTC), uuid4()
    old = pagination.encode(proofs, context, at, identifier)
    assert b'"kind"' not in base64.urlsafe_b64decode(old.split(".")[0] + "==")
    assert pagination.decode(proofs, context, old).kind is None
    network = pagination.encode(proofs, context, at, identifier, kind="network")
    sensor = pagination.encode(proofs, context, at, identifier, kind="sensor")
    assert old != network != sensor
    assert pagination.decode(proofs, context, network).kind == "network"
    assert pagination.decode(proofs, context, sensor).kind == "sensor"
    parent = pagination.binding(proofs, uuid4(), uuid4(), "incident-alerts-v1", "{}")
    with pytest.raises(ApiError, match="invalid_cursor"):
        pagination.decode(proofs, parent, sensor)


@pytest.mark.parametrize("sequence", [0, 1, 2**53 + 1, 2**63 - 1])
def test_receipt_sequences_have_exact_bounded_decimal_transport(sequence):
    assert SensorEpisodeView.sequence(sequence) == str(sequence)


@pytest.mark.parametrize("sequence", [-1, 2**63, "9" * 1000, "1.0", True, 1.0])
def test_unsupported_receipt_sequences_are_rejected(sequence):
    with pytest.raises(ValueError, match="Invalid receipt sequence"):
        SensorEpisodeView.sequence(sequence)


def test_investigation_equivalent_filters_have_canonical_binding_and_strict_limits():
    utc = InvestigationQuery(created_from="2026-11-05T00:00:00.123456Z", limit=1)
    offset = InvestigationQuery(created_from="2026-11-05T05:30:00.123456+05:30", limit=100)
    assert utc.model_dump_json(exclude={"limit", "after"}) == offset.model_dump_json(
        exclude={"limit", "after"}
    )
    for value in [True, 1.0, "1e2", "+1", "１", "1.0"]:
        with pytest.raises(ValidationError):
            InvestigationQuery(limit=value)
