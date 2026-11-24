"""Compose bounded approved investigation DTOs without provider or database access."""

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from mediguard_api.ai.projection import (
    Aliases,
    project_case,
    project_episode,
    project_event,
    project_match,
    project_network_alert,
    project_sensor_alert,
    project_signal_alert,
    project_window,
)
from mediguard_api.ai.schemas import (
    AlertFact,
    BundleFacts,
    EpisodeFact,
    EventFact,
    EvidenceBundle,
    MatchFact,
    View,
    WindowFact,
    make_bundle,
)
from mediguard_api.investigations.registry import IncidentKind
from mediguard_api.investigations.schemas import (
    DnsEvidence,
    EvidencePage,
    FailureSnapshotPage,
    IdentityEvidence,
    IncidentView,
    NetworkAlertView,
    NetworkEvidence,
    SensorAlertView,
    SensorEvidence,
    SignalAlertView,
)


@dataclass(frozen=True)
class SelectedEvidence:
    alert: NetworkAlertView | SensorAlertView | SignalAlertView
    evidence: EvidencePage
    snapshots: FailureSnapshotPage


def _remember[T: View](facts: dict[str, T], ref: str, fact: T) -> None:
    if ref in facts and facts[ref] != fact:
        raise ValueError("Contradictory copies of selected evidence")
    facts[ref] = fact


def assemble(
    case: IncidentView,
    selected: tuple[SelectedEvidence, ...],
    alias: Aliases,
    prepared_at: datetime,
) -> EvidenceBundle:
    if len(selected) != min(5, case.alert_count):
        raise ValueError("Incomplete bounded alert selection")
    alerts: list[AlertFact] = []
    events: dict[str, EventFact] = {}
    matches: dict[str, MatchFact] = {}
    windows: dict[str, WindowFact] = {}
    episodes: dict[str, EpisodeFact] = {}
    local: dict[str, dict[str, object]] = {}

    def navigate(
        ref: str, resource: str, record: UUID, kind: IncidentKind, parent: UUID | None = None
    ) -> None:
        entry: dict[str, object] = dict(
            ref=ref, resource=resource, record_id=record, kind=kind, parent_alert_id=parent
        )
        if ref in local:
            if any(local[ref][key] != entry[key] for key in ("resource", "record_id", "kind")):
                raise ValueError("Contradictory local evidence identity")
        else:
            local[ref] = entry

    def add_match(item: NetworkEvidence, alert_id: UUID, represented: dict[str, MatchFact]) -> None:
        fact = project_event(item.event, alias)
        _remember(events, fact.ref, fact)
        navigate(fact.ref, "event", item.event.id, "network", alert_id)
        match = project_match(alert_id, item, alias)
        _remember(matches, match.ref, match)
        _remember(represented, match.ref, match)
        navigate(match.ref, "evaluation", item.evaluation_id, "network", alert_id)

    root = project_case(case, len(selected), alias)
    navigate(root.ref, "incident", case.id, case.kind)
    for selection in selected:
        alert, page, snapshots = selection.alert, selection.evidence, selection.snapshots
        alert_ref = alias("alert", f"{alert.kind}:{alert.id}")
        navigate(alert_ref, "alert", alert.id, alert.kind)
        if isinstance(alert, SensorAlertView):
            if (
                page.total_matches != 1
                or len(page.items) != 1
                or not isinstance(page.items[0], SensorEvidence)
                or page.items[0].episode != alert.episode
                or page.next_cursor is not None
                or snapshots.applicable
                or snapshots.items
                or snapshots.next_cursor is not None
            ):
                raise ValueError("Inconsistent selected sensor evidence")
            episode = project_episode(alert.episode, alias)
            _remember(episodes, episode.ref, episode)
            navigate(episode.ref, "sensor_episode", alert.episode.id, "sensor", alert.id)
            alerts.append(project_sensor_alert(alert, alias))
            continue
        if isinstance(alert, SignalAlertView):
            if (
                page.total_matches != alert.match_count
                or len(page.items) != min(3, alert.match_count)
                or (page.next_cursor is not None) != (alert.match_count > 3)
                or not all(isinstance(item, (DnsEvidence, IdentityEvidence)) for item in page.items)
                or snapshots.applicable
                or snapshots.items
                or snapshots.next_cursor is not None
            ):
                raise ValueError("Inconsistent selected signal evidence")
            # The selected rows contain names; only counts and classification enter the bundle.
            alerts.append(project_signal_alert(alert, alias))
            continue
        if (
            page.total_matches != alert.match_count
            or len(page.items) != min(3, alert.match_count)
            or (page.next_cursor is not None) != (alert.match_count > 3)
            or len({item.evaluation_id for item in page.items if isinstance(item, NetworkEvidence)})
            != len(page.items)
        ):
            raise ValueError("Inconsistent selected network evidence page")
        if alert.rule_id != "NET-003":
            if snapshots.applicable or snapshots.items or snapshots.next_cursor is not None:
                raise ValueError("Unexpected selected failure snapshots")
        elif (
            not snapshots.applicable
            or not 1 <= len(snapshots.items) <= 3
            or len({window.id for window in snapshots.items}) != len(snapshots.items)
            or (snapshots.next_cursor is not None and len(snapshots.items) != 3)
            or (
                snapshots.next_cursor is None
                and len({w.evaluation_id for w in snapshots.items}) != alert.match_count
            )
        ):
            raise ValueError("Incomplete original failure snapshots")
        selected_matches: dict[str, MatchFact] = {}

        for item in page.items:
            if not isinstance(item, NetworkEvidence):
                raise ValueError("Wrong selected evidence kind")
            add_match(item, alert.id, selected_matches)
        for snapshot in snapshots.items:
            add_match(
                NetworkEvidence(
                    evaluation_id=snapshot.evaluation_id,
                    reason="failure_threshold",
                    event=snapshot.anchor,
                ),
                alert.id,
                selected_matches,
            )
            window = project_window(alert.id, snapshot, alias)
            _remember(windows, window.ref, window)
            navigate(window.ref, "failure_snapshot", snapshot.id, "network", alert.id)
            for witness in snapshot.witnesses:
                fact = project_event(witness, alias)
                _remember(events, fact.ref, fact)
                navigate(fact.ref, "event", witness.id, "network", alert.id)
        covered = {alias("match", snapshot.evaluation_id) for snapshot in snapshots.items}
        windows_truncated = alert.rule_id == "NET-003" and (
            snapshots.next_cursor is not None or bool(set(selected_matches) - covered)
        )
        alerts.append(project_network_alert(alert, len(selected_matches), windows_truncated, alias))
    facts = BundleFacts(
        case=root,
        alerts=tuple(alerts),
        events=tuple(events.values()),
        matches=tuple(matches.values()),
        windows=tuple(windows.values()),
        episodes=tuple(episodes.values()),
    )
    return make_bundle(facts, tuple(local.values()), prepared_at)
