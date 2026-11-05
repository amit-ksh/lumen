from datetime import UTC, datetime
from uuid import uuid4

import pytest
from mediguard_api import pagination
from mediguard_api.auth.proofs import SessionProofs
from mediguard_api.errors import ApiError


def test_cursor_is_bound_to_tenant_user_purpose_filters_and_key_with_exact_time():
    proofs = SessionProofs("fictional-pagination-fixture-" * 2)
    tenant, user, identifier = uuid4(), uuid4(), uuid4()
    context = pagination.binding(proofs, tenant, user, "events-v1", '{"transport":"tcp"}')
    at = datetime(2026, 11, 5, 0, 0, 0, 123456, tzinfo=UTC)
    token = pagination.encode(proofs, context, at, identifier)
    assert proofs.locate(token) is None
    result = pagination.decode(proofs, context, token)
    assert result.at == at and result.id == identifier
    for changed in [
        pagination.binding(proofs, uuid4(), user, "events-v1", '{"transport":"tcp"}'),
        pagination.binding(proofs, tenant, uuid4(), "events-v1", '{"transport":"tcp"}'),
        pagination.binding(proofs, tenant, user, "alerts-v1", '{"transport":"tcp"}'),
        pagination.binding(proofs, tenant, user, "events-v1", '{"transport":"udp"}'),
    ]:
        with pytest.raises(ApiError, match="invalid_cursor"):
            pagination.decode(proofs, changed, token)
    with pytest.raises(ApiError, match="invalid_cursor"):
        pagination.decode(
            SessionProofs("another-fictional-pagination-fixture-" * 2), context, token
        )


@pytest.mark.parametrize("token", ["", "x", "x." + "0" * 64, "A" * 2049, "☃." + "0" * 64])
def test_malformed_cursors_have_only_value_free_errors(token):
    proofs = SessionProofs("fictional-pagination-fixture-" * 2)
    with pytest.raises(ApiError) as failed:
        pagination.decode(proofs, "0" * 64, token)
    assert failed.value.status == 422 and failed.value.code == "invalid_cursor"
    assert failed.value.message == "Page cursor is invalid for this request"


def test_large_valid_filter_context_is_hashed_before_signing():
    proofs = SessionProofs("fictional-pagination-fixture-" * 2)
    context = pagination.binding(proofs, uuid4(), uuid4(), "events-v1", "x" * 8192)
    assert len(context) == 64
    with pytest.raises(ValueError, match="cursor_bounds"):
        proofs.cursor_signature(b"x" * 1025)


def test_equivalent_timestamp_offsets_and_ipv6_spellings_have_one_filter_context():
    from mediguard_api.events.schemas import EventQuery

    utc = EventQuery.model_validate(
        {
            "observed_from": "2026-11-05T00:00:00.123456Z",
            "origin_ip": "2001:db8::1",
        }
    )
    offset = EventQuery.model_validate(
        {
            "observed_from": "2026-11-05T05:30:00.123456+05:30",
            "origin_ip": "2001:0db8:0000:0000:0000:0000:0000:0001",
        }
    )
    assert utc.model_dump_json(exclude={"limit", "after"}) == offset.model_dump_json(
        exclude={"limit", "after"}
    )
