import json
from uuid import uuid4

import httpx
import pytest
from mediguard_contracts.dns_catalog import dns_catalog, reviewed_dns_input
from mediguard_forwarder.dns_mode import send_dns_fixture
from mediguard_forwarder.errors import ForwarderError
from mediguard_forwarder.transport import Transport
from pydantic import SecretStr


def transport_for(handler):
    return Transport(
        "http://127.0.0.1:8000",
        SecretStr("fictional-bearer"),
        client=httpx.Client(transport=httpx.MockTransport(handler)),
    )


def receipt_for(body):
    records = body["records"]
    return {
        "schema_version": 1,
        "batch_id": body["batch_id"],
        "received_at": "2026-11-05T12:00:00Z",
        "input_count": len(records),
        "accepted_count": len(records),
        "duplicate_count": 0,
        "rejected_count": 0,
        "results": [
            {"index": index, "outcome": "accepted", "code": "ok", "observation_id": str(uuid4())}
            for index in range(len(records))
        ],
    }


def test_reviewed_fixtures_are_digest_pinned_reserved_and_catalogued():
    entries = {entry.fixture_id: entry for entry in dns_catalog().fixtures}
    assert set(entries) == {"dns-v1-positive", "dns-v1-near-misses"}
    for fixture_id, entry in entries.items():
        _, rows = reviewed_dns_input(fixture_id)
        assert len(rows) == entry.record_count
        assert all(record.normalized_query.rsplit(".", 1)[-1] in {"test"} for _, _, record in rows)
        assert len({key for key, _, _ in rows}) == len(rows)
    with pytest.raises(ValueError):
        reviewed_dns_input("dns-v1-unknown")
    with pytest.raises(ValueError):
        reviewed_dns_input("../../etc/passwd")


def test_dns_mode_sends_only_the_packaged_fixture_with_deterministic_batches():
    seen = []

    def handler(request):
        assert request.url.path == "/api/v1/ingest/zeek/dns"
        assert request.headers["authorization"] == "Bearer fictional-bearer"
        body = json.loads(request.content)
        assert set(body) == {"schema_version", "batch_id", "records"}  # no sensor or tenant
        seen.append(body)
        return httpx.Response(200, json=receipt_for(body))

    transport = transport_for(handler)
    first = send_dns_fixture(transport, "dns-v1-positive")
    again = send_dns_fixture(transport, "dns-v1-positive")
    assert (first.accepted, first.batches) == (3, 1)
    assert seen[0]["batch_id"] == seen[1]["batch_id"]  # a retry reuses the same batch id
    assert [row["stable_record_key"] for row in seen[0]["records"]] == [
        f"dns-v1-positive-000{index}" for index in (1, 2, 3)
    ]
    assert again.accepted == 3
    run = uuid4()
    send_dns_fixture(transport, "dns-v1-positive", run_id=run)
    assert seen[2]["batch_id"] != seen[0]["batch_id"]
    assert all(row["stable_record_key"].endswith(str(run)) for row in seen[2]["records"])


def test_server_refusal_halts_with_a_safe_code():
    def handler(request):
        return httpx.Response(
            409, json={"error": {"code": "dns_enrichment_disabled", "message": "x"}}
        )

    with pytest.raises(ForwarderError) as raised:
        send_dns_fixture(transport_for(handler), "dns-v1-near-misses")
    assert raised.value.code == "dns_enrichment_refused"


def test_receipt_that_contradicts_the_batch_is_not_acknowledged():
    def handler(request):
        body = json.loads(request.content)
        data = receipt_for(body)
        data["accepted_count"] = 0
        return httpx.Response(200, json=data)

    with pytest.raises(ForwarderError) as raised:
        send_dns_fixture(transport_for(handler), "dns-v1-positive")
    assert raised.value.code == "invalid_receipt"
