from copy import deepcopy

import pytest
from mediguard_api.baselines.schemas import BaselinePublish
from pydantic import ValidationError


def payload() -> dict:
    return {
        "expected_version": 0,
        "rationale": "Reviewed fictional lab policy",
        "peers": [{"address": "2001:db8::20"}],
        "services": [{"peer_address": "2001:db8::20", "transport": "tcp", "port": 443}],
    }


@pytest.mark.parametrize(
    "changes",
    [
        {"expected_version": -1},
        {"expected_version": True},
        {"expected_version": "0"},
        {"expected_version": 2**31 - 1},
        {"tenant_id": "untrusted-tenant"},
        {"approved_by_user_id": "untrusted-actor"},
        {"recorded_at": "2026-11-05T12:00:00Z"},
        {"peer_count": 1},
        {"rationale": "   "},
        {"effective_from": "2026-11-05T12:00:00"},
        {"effective_from": "2026-11-05"},
        {"effective_from": "2026-11-05T12:00:00Z", "effective_until": "2026-11-05T12:00:00Z"},
        {"peers": [{"address": "192.0.2.0/24"}]},
        {"peers": [{"address": "fe80::1%eth0"}]},
        {"peers": [{"address": "2001:db8::20"}, {"address": "2001:0db8:0:0::20"}]},
        {"peers": [{"address": "2001:db8::20", "observed": True}]},
        {"peers": [{"address": f"192.0.2.{i}"} for i in range(101)]},
        {"services": [{"transport": "tcp"}]},
        {"services": [{"transport": "udp", "port": None}]},
        {"services": [{"transport": "icmp", "port": 8}]},
        {"services": [{"transport": "unknown", "port": 0}]},
        {"services": [{"transport": "tcp", "port": True}]},
        {"services": [{"transport": "tcp", "port": 65536}]},
        {"services": [{"transport": "tcp", "port": 443, "service": "<script>"}]},
        {"services": [{"transport": "tcp", "port": 443, "service": "a" * 33}]},
        {"services": [{"peer_address": "192.0.2.99", "transport": "tcp", "port": 443}]},
        {"services": [{"transport": "icmp"}, {"transport": "icmp", "port": None}]},
        {"services": [{"transport": "tcp", "port": i} for i in range(101)]},
        {"state": "retired"},
    ],
)
def test_baseline_rejects_ambiguous_unbounded_or_authoritative_input(changes: dict) -> None:
    with pytest.raises(ValidationError):
        BaselinePublish.model_validate({**payload(), **deepcopy(changes)})


@pytest.mark.parametrize("missing", ["peers", "services", "expected_version"])
def test_snapshot_requires_explicit_arrays_and_version(missing: str) -> None:
    body = payload()
    del body[missing]
    with pytest.raises(ValidationError):
        BaselinePublish.model_validate(body)


def test_explicit_empty_policy_and_protocol_only_or_port_zero_are_supported() -> None:
    for state in ["active", "retired"]:
        item = BaselinePublish.model_validate(
            {**payload(), "state": state, "peers": [], "services": []}
        )
        assert item.peers == item.services == []
    for transport, port in [("tcp", 0), ("udp", 65535), ("icmp", None), ("unknown", None)]:
        item = BaselinePublish.model_validate(
            {**payload(), "services": [{"transport": transport, "port": port}]}
        )
        assert item.services[0].port == port and item.services[0].service is None


def test_scope_is_preserved_and_dates_are_canonical_utc() -> None:
    item = BaselinePublish.model_validate(
        {**payload(), "effective_from": "2026-11-05T17:30:00+05:30"}
    )
    assert item.effective_from.isoformat() == "2026-11-05T12:00:00+00:00"
    assert str(item.services[0].peer_address) == "2001:db8::20"
