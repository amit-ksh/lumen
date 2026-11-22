from dataclasses import replace
from datetime import timedelta
from uuid import UUID

import pytest
from mediguard_api.ai.aliases import scoped_aliases
from mediguard_api.ai.assembly import SelectedEvidence, assemble
from mediguard_api.auth.proofs import SessionProofs
from mediguard_api.investigations.schemas import (
    EvidenceFact,
    EvidencePage,
    FailureSnapshotPage,
    FailureSnapshotView,
    ManualIncidentView,
    NetworkAlertView,
    NetworkEvidence,
    SensorAlertView,
    SensorEvidence,
)
from pydantic import ValidationError
from test_evidence_projection import AT, source_episode, source_event


def case(count=0, severity=None):
    return ManualIncidentView(
        id=UUID(int=500),
        title="Private synthetic case",
        summary="Untrusted synthetic human summary",
        status="open",
        version=1,
        assigned_user_id=None,
        resolved_at=None,
        resolution_reason=None,
        severity_max=severity,
        alert_count=count,
        created_at=AT,
        updated_at=AT,
    )


def aliases():
    return scoped_aliases(
        SessionProofs("fictional-evidence-purpose-fixture-" * 2),
        UUID(int=900),
        "manual",
        UUID(int=500),
    )


def network(rule="NET-001", count=1, alert_id=12):
    event = source_event()
    if rule == "NET-003":
        event = EvidenceFact.model_validate({**event.model_dump(), "connection_state": "S0"})
    alert = NetworkAlertView(
        id=UUID(int=alert_id),
        title="Private synthetic alert",
        description="Untrusted synthetic description",
        rule_id=rule,
        rule_version=1,
        spec_sha256="b" * 64,
        evidence_confidence="high",
        created_at=AT,
        updated_at=AT,
        severity="medium",
        identity_confidence="high",
        device_id=event.device_id,
        responder_ip=event.responder_ip,
        responder_port=event.responder_port,
        transport=event.transport,
        bucket_at=AT,
        match_count=count,
        first_seen_at=AT,
        last_seen_at=AT,
    )
    reason = {
        "NET-001": "peer_not_approved",
        "NET-002": "port_transport_not_approved",
        "NET-003": "failure_threshold",
        "NET-004": "connection_byte_limit_exceeded",
    }[rule]
    items = tuple(
        NetworkEvidence(
            evaluation_id=UUID(int=200 + i),
            reason=reason,
            event=EvidenceFact.model_validate({**event.model_dump(), "id": UUID(int=1 + i)}),
        )
        for i in range(min(3, count))
    )
    page = EvidencePage(
        items=items, next_cursor="sample." + "a" * 64 if count > 3 else None, total_matches=count
    )
    windows = ()
    if rule == "NET-003":
        window_items = []
        for i in range(min(3, count)):
            anchor = EvidenceFact.model_validate({**event.model_dump(), "id": UUID(int=100 + i)})
            witnesses = tuple(
                EvidenceFact.model_validate(
                    {
                        **event.model_dump(),
                        "id": UUID(int=1000 + i * 5 + j),
                        "observed_at": AT - timedelta(seconds=j + 1),
                    }
                )
                for j in range(5)
            )
            window_items.append(
                FailureSnapshotView(
                    id=UUID(int=300 + i),
                    evaluation_id=UUID(int=400 + i) if count > 3 else items[i].evaluation_id,
                    source_session_id=event.source_session_id,
                    device_id=event.device_id,
                    qualifying_count=6,
                    recorded_at=AT,
                    anchor=anchor,
                    witnesses=witnesses,
                )
            )
        windows = tuple(window_items)
        if count <= 3:
            page = EvidencePage(
                items=tuple(
                    NetworkEvidence(
                        evaluation_id=w.evaluation_id, reason="failure_threshold", event=w.anchor
                    )
                    for w in windows
                ),
                next_cursor=None,
                total_matches=count,
            )
    snapshots = FailureSnapshotPage(
        applicable=rule == "NET-003",
        items=windows,
        next_cursor="windows." + "b" * 64 if rule == "NET-003" and count > 3 else None,
    )
    return SelectedEvidence(alert, page, snapshots)


def sensor(alert_id=12):
    episode = source_episode()
    alert = SensorAlertView(
        id=UUID(int=alert_id),
        title="Private synthetic sensor",
        description="Untrusted synthetic description",
        spec_sha256="b" * 64,
        evidence_confidence="high",
        created_at=episode.detected_at,
        updated_at=episode.detected_at,
        severity="low",
        identity_confidence="unknown",
        time_basis="server_time",
        episode=episode,
    )
    return SelectedEvidence(
        alert,
        EvidencePage(items=(SensorEvidence(episode=episode),), next_cursor=None, total_matches=1),
        FailureSnapshotPage(applicable=False, items=(), next_cursor=None),
    )


def test_empty_manual_case_has_no_invented_facts_or_severity():
    bundle = assemble(case(), (), aliases(), AT)
    assert bundle.minimized_evidence.case.total_alerts == 0
    assert bundle.minimized_evidence.case.severity_max is None
    assert len(bundle.local_references) == 1
    assert "Untrusted" not in bundle.model_dump_json()


def test_network_sample_keeps_only_minimized_facts_and_exact_local_navigation():
    selected = network()
    bundle = assemble(case(1, "medium"), (selected,), aliases(), AT)
    facts = bundle.minimized_evidence
    assert len(facts.events) == len(facts.matches) == len(facts.alerts) == 1
    assert len(bundle.local_references) == 4
    assert all(
        x.parent_alert_id == selected.alert.id
        for x in bundle.local_references
        if x.resource in {"event", "evaluation"}
    )
    for text in ["192.0.2.11", "198.51.100.20", "Untrusted", "Private", str(selected.alert.id)]:
        assert text not in facts.model_dump_json()


def test_sensor_and_network_equal_alert_ids_remain_distinct_and_share_no_facts():
    bundle = assemble(case(2, "medium"), (network(), sensor()), aliases(), AT)
    facts = bundle.minimized_evidence
    assert len({a.ref for a in facts.alerts}) == 2
    assert len(facts.episodes) == 1 and len(facts.events) == 1
    assert len(bundle.local_references) == 6
    assert {x.kind for x in bundle.local_references if x.resource == "alert"} == {
        "sensor",
        "network",
    }


def test_failure_windows_include_all_original_witnesses_and_extra_anchor_matches():
    selected = network("NET-003", 10)
    bundle = assemble(case(1, "medium"), (selected,), aliases(), AT)
    facts = bundle.minimized_evidence
    assert len(facts.matches) == 6 and len(facts.events) == 21 and len(facts.windows) == 3
    assert facts.alerts[0].matches_truncated and facts.alerts[0].windows_truncated
    assert all(
        len(w.witness_refs) == 5 and w.anchor_ref not in w.witness_refs for w in facts.windows
    )
    assert {m.ref for m in facts.matches} >= {w.match_ref for w in facts.windows}


def test_complete_failure_evidence_reports_neither_sample_as_truncated():
    bundle = assemble(case(1, "medium"), (network("NET-003"),), aliases(), AT)
    assert len(bundle.minimized_evidence.events) == 6
    assert not bundle.minimized_evidence.alerts[0].matches_truncated
    assert not bundle.minimized_evidence.alerts[0].windows_truncated


def test_shared_event_deduplicates_across_two_rules_with_a_legitimate_local_parent():
    first = network()
    second = network("NET-002", alert_id=13)
    second = SelectedEvidence(
        second.alert,
        EvidencePage(
            items=(
                NetworkEvidence(
                    evaluation_id=UUID(int=250),
                    reason="port_transport_not_approved",
                    event=second.evidence.items[0].event,
                ),
            ),
            next_cursor=None,
            total_matches=1,
        ),
        second.snapshots,
    )
    bundle = assemble(case(2, "medium"), (first, second), aliases(), AT)
    assert (
        len(bundle.minimized_evidence.events) == 1 and len(bundle.minimized_evidence.matches) == 2
    )
    assert len(bundle.local_references) == 6


def test_contradictory_copies_of_one_event_fail_closed():
    first = network()
    second = network("NET-002", alert_id=13)
    event = EvidenceFact.model_validate(
        {**source_event().model_dump(), "received_at": AT + timedelta(seconds=500)}
    )
    second = SelectedEvidence(
        second.alert,
        EvidencePage(
            items=(
                NetworkEvidence(
                    evaluation_id=UUID(int=250), reason="port_transport_not_approved", event=event
                ),
            ),
            next_cursor=None,
            total_matches=1,
        ),
        second.snapshots,
    )
    with pytest.raises((ValueError, ValidationError)):
        assemble(case(2, "medium"), (first, second), aliases(), AT)


@pytest.mark.parametrize(
    "corruption", ["count", "cursor", "oversample", "sensor_episode", "snapshot_kind", "anchor"]
)
def test_contradictory_selected_dtos_fail_closed(corruption):
    selected = sensor() if corruption == "sensor_episode" else network("NET-003")
    if corruption == "count":
        selected = SelectedEvidence(
            selected.alert,
            selected.evidence.model_copy(update={"total_matches": 2}),
            selected.snapshots,
        )
    elif corruption == "cursor":
        selected = SelectedEvidence(
            selected.alert,
            selected.evidence.model_copy(update={"next_cursor": "unexpected"}),
            selected.snapshots,
        )
    elif corruption == "oversample":
        selected = SelectedEvidence(
            selected.alert,
            selected.evidence.model_copy(update={"items": selected.evidence.items * 4}),
            selected.snapshots,
        )
    elif corruption == "sensor_episode":
        episode = source_episode(2)
        selected = SelectedEvidence(
            selected.alert,
            EvidencePage(
                items=(SensorEvidence(episode=episode),), next_cursor=None, total_matches=1
            ),
            selected.snapshots,
        )
    elif corruption == "snapshot_kind":
        selected = SelectedEvidence(
            selected.alert,
            selected.evidence,
            selected.snapshots.model_copy(update={"applicable": False}),
        )
    else:
        window = selected.snapshots.items[0]
        event = EvidenceFact.model_validate({**window.anchor.model_dump(), "id": UUID(int=999)})
        selected = SelectedEvidence(
            selected.alert,
            selected.evidence,
            selected.snapshots.model_copy(
                update={"items": (window.model_copy(update={"anchor": event}),)}
            ),
        )
    with pytest.raises((ValueError, ValidationError)):
        assemble(
            case(1, "low" if corruption == "sensor_episode" else "medium"),
            (selected,),
            aliases(),
            AT,
        )


def test_case_requires_a_complete_bounded_member_sample():
    with pytest.raises((ValueError, ValidationError)):
        assemble(case(2, "medium"), (network(),), aliases(), AT)


def test_preparation_time_changes_do_not_change_facts_digest():
    selected = (network(),)
    assert (
        assemble(case(1, "medium"), selected, aliases(), AT).facts_sha256
        == assemble(case(1, "medium"), selected, aliases(), AT + timedelta(seconds=1)).facts_sha256
    )


def test_duplicate_selected_evaluation_is_not_misreported_as_a_full_page():
    selected = network(count=2)
    page = selected.evidence.model_copy(update={"items": (selected.evidence.items[0],) * 2})
    with pytest.raises((ValueError, ValidationError)):
        assemble(
            case(1, "medium"),
            (SelectedEvidence(selected.alert, page, selected.snapshots),),
            aliases(),
            AT,
        )


def test_duplicate_original_snapshot_is_not_silently_deduplicated_as_complete():
    selected = network("NET-003")
    snapshots = selected.snapshots.model_copy(update={"items": selected.snapshots.items * 2})
    with pytest.raises((ValueError, ValidationError)):
        assemble(
            case(1, "medium"),
            (SelectedEvidence(selected.alert, selected.evidence, snapshots),),
            aliases(),
            AT,
        )


def test_original_volume_reason_is_projected_without_restricted_arithmetic():
    from mediguard_api.investigations.schemas import ConnectionVolume

    selected = network("NET-004")
    bundle = assemble(case(1, "medium"), (selected,), aliases(), AT)
    matched = selected.evidence.items[0]
    assert isinstance(matched, NetworkEvidence)
    detailed = matched.model_copy(
        update={
            "volume": ConnectionVolume(
                origin_bytes=str(2**63 - 1),
                response_bytes=str(2**63 - 1),
                connection_byte_limit="500",
            )
        }
    )
    changed = replace(
        selected, evidence=selected.evidence.model_copy(update={"items": (detailed,)})
    )
    assert assemble(case(1, "medium"), (changed,), aliases(), AT) == bundle
    assert bundle.minimized_evidence.matches[0].reason == "connection_byte_limit_exceeded"
    assert "9223372036854775807" not in bundle.model_dump_json()
    assert set(bundle.minimized_evidence.matches[0].model_dump()) == {
        "ref",
        "alert_ref",
        "event_ref",
        "reason",
    }
