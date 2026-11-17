from uuid import UUID

import pytest
from mediguard_api.ai.aliases import scoped_aliases
from mediguard_api.auth.proofs import SessionProofs

KEY = "fictional-evidence-purpose-fixture-" * 2
TENANT = UUID(int=1)
CASE = UUID(int=2)
RECORD = UUID(int=3)


def selected(tenant=TENANT, kind="manual", case=CASE, key=KEY):
    return scoped_aliases(SessionProofs(key), tenant, kind, case)


def test_aliases_are_stable_in_case_but_separate_tenants_case_kinds_ids_and_keys():
    current = selected()
    value = current("event", RECORD)
    assert value == selected()("event", RECORD)
    assert value.startswith("event:") and len(value) == len("event:") + 64
    assert str(RECORD) not in value
    for other in [
        selected(tenant=UUID(int=4)),
        selected(kind="network"),
        selected(case=UUID(int=5)),
        selected(key=KEY + "changed"),
    ]:
        assert other("event", RECORD) != value
    assert current("device", RECORD) != current("sensor", RECORD)


def test_equal_cross_kind_alert_uuids_get_different_aliases_with_the_same_display_prefix():
    aliases = selected()
    network = aliases("alert", "network:" + str(RECORD))
    sensor = aliases("alert", "sensor:" + str(RECORD))
    assert network != sensor
    assert network.startswith("alert:") and sensor.startswith("alert:")
    assert aliases("case", "manual:" + str(CASE)).startswith("case:")


@pytest.mark.parametrize(
    ("tag", "value"),
    [
        ("unknown", RECORD),
        ("event", str(RECORD)),
        ("fixture", ""),
        ("fixture", "x" * 129),
        ("fixture", RECORD),
        ("event", None),
        ("alert", RECORD),
        ("alert", "manual:" + str(RECORD)),
        ("case", "manual:" + str(RECORD)),
        ("case", "network:" + str(CASE)),
    ],
)
def test_namespace_rejects_unknown_tags_wrong_identifier_types_and_foreign_case(tag, value):
    with pytest.raises(ValueError):
        selected()(tag, value)


def test_maximum_unicode_source_label_is_opaque_and_bounded():
    value = selected()("fixture", "🧪" * 128)
    assert value.startswith("fixture:") and len(value) == len("fixture:") + 64
    assert "🧪" not in value
