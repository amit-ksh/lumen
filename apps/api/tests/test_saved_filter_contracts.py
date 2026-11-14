import pytest
from mediguard_api.events.schemas import EventFilters, EventQuery
from mediguard_api.investigations.schemas import IncidentQuery, InvestigationQuery
from mediguard_api.saved_filters.schemas import SavedFilterCreate
from pydantic import ValidationError


def test_extracted_filters_preserve_existing_cursor_bytes_and_absent_port_context():
    assert EventQuery().canonical_filters() == (
        '{"device_id":null,"sensor_id":null,"capture_segment_id":null,'
        '"source_session_id":null,"origin_ip":null,"responder_ip":null,'
        '"transport":null,"identity_status":null,"time_quality":null,'
        '"observed_from":null,"observed_until":null}'
    )
    assert EventQuery(origin_port=0).canonical_filters().endswith(',"origin_port":0}')
    assert InvestigationQuery(kind="sensor", rule_id="SYS-001").model_dump_json(
        exclude={"limit", "after"}
    ) == (
        '{"kind":"sensor","rule_id":"SYS-001","severity":null,"device_id":null,'
        '"sensor_id":null,"created_from":null,"created_until":null}'
    )
    assert IncidentQuery(status="under_review").model_dump_json(exclude={"limit", "after"}) == (
        '{"kind":null,"rule_id":null,"severity":null,"device_id":null,'
        '"sensor_id":null,"created_from":null,"created_until":null,'
        '"status":"under_review"}'
    )
    assert (
        EventQuery(origin_port="00000").origin_port == EventFilters(origin_port=0).origin_port == 0
    )


@pytest.mark.parametrize("name", ["\ud800", "x\u007fx", "\u0085", "x\tx", "x\u2028x", "x\u2029x"])
def test_saved_filter_names_reject_malformed_unicode_and_controls(name):
    with pytest.raises(ValidationError):
        SavedFilterCreate(name=name, selection={"resource": "events", "filters": {}})
