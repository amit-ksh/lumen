"""Review configuration pins through the normal authorized PostgreSQL-backed API."""

from datetime import datetime, timedelta
from ipaddress import ip_address
from uuid import UUID, uuid4

import pytest
from mediguard_api.baselines.models import Baseline, BaselinePeer, BaselineRevision
from mediguard_api.baselines.schemas import BaselinePublish
from mediguard_api.baselines.service import effective_baseline, publish_baseline
from mediguard_api.db import transaction
from mediguard_api.ingestion.models import EventIdentityCandidate, NetworkEvent
from mediguard_api.inventory.models import DeviceMapping, MappingRevision
from mediguard_api.inventory.resolver import resolve_static_identity
from mediguard_api.inventory.schemas import MappingCreate, MappingPublish
from mediguard_api.inventory.service import create_mapping, publish_mapping
from mediguard_contracts.fixture_catalog import approved_fixtures
from sqlalchemy import delete, select

from tests.integration.auth_support import mutation_headers, signin
from tests.integration.test_event_snapshots import configuration
from tests.integration.test_ingestion import body, send, source_time
from tests.integration.test_investigation_reads import fetch
from tests.integration.test_investigation_recovery import (
    retired_failure_window as retired_failure_window,
)
from tests.integration.test_positive_evidence_review import path as positive_path
from tests.integration.test_positive_evidence_timing import timing_case as timing_case
from tests.integration.test_positive_expiry_approval import approve, intent
from tests.integration.test_positive_expiry_storage import approval_scope as approval_scope
from tests.integration.test_retention_api import POLICY
from tests.integration.test_source_sessions import register

pytestmark = pytest.mark.postgres
PATH = "/api/v1/retention-configuration-revisions"


def test_configuration_review_is_admin_only_and_pins_exact_original_event(sensor_env):
    env = sensor_env.auth
    source = register(sensor_env).json()["source"]
    devices, mappings = configuration(sensor_env, source)
    assert send(sensor_env, body(source)).status_code == 200
    with transaction(env.engine) as session:
        baseline = session.scalar(
            select(BaselineRevision.id)
            .join(Baseline, Baseline.id == BaselineRevision.baseline_id)
            .where(Baseline.tenant_id == env.scope.tenant_id, Baseline.device_id == devices[0])
        )
        assert baseline is not None
    for kind, identifier in (("baseline", baseline), ("mapping", mappings[0])):
        target = f"{PATH}/{kind}/{identifier}"
        for role, tenant, status in (
            ("viewer", "lab-a", 403),
            ("analyst", "lab-a", 403),
            ("foreign", "lab-b", 404),
        ):
            signin(env, role, tenant=tenant)
            assert env.client.get(target).status_code == status
        signin(env)
        review = fetch(env.client, target)
        assert review["tenant_id"] == str(env.scope.tenant_id) and review["kind"] == kind
        assert review["revision_id"] == str(identifier)
        assert review["version"] == review["published_version"] == 1
        assert review["has_retained_events"] is True
        assert review["has_identity_candidates"] is (kind == "mapping")
        assert review["overlapping_reviewed_fixtures"] >= 1
        assert review["has_overlapping_source"] is True
        assert (
            env.client.get(
                target, params={"tenant_id": str(env.foreign_scope.tenant_id)}
            ).status_code
            == 422
        )


def test_mapping_review_reports_ambiguous_candidates_without_direct_reference(sensor_env):
    env = sensor_env.auth
    source = register(sensor_env).json()["source"]
    _, mappings = configuration(sensor_env, source, count=2)
    assert send(sensor_env, body(source)).status_code == 200
    signin(env)
    for identifier in mappings:
        review = fetch(env.client, f"{PATH}/mapping/{identifier}")
        assert review["has_retained_events"] is False and review["has_identity_candidates"] is True


def test_retired_and_shadowed_revision_windows_follow_real_selector_precedence(sensor_env):
    env, segment = sensor_env.auth, sensor_env.segment["id"]
    source = register(sensor_env).json()["source"]
    at = source_time(source)
    devices, mappings = configuration(sensor_env, source)
    with transaction(env.engine) as session:
        starter = session.get(MappingRevision, mappings[0])
        assert starter is not None
        mapping_id = starter.mapping_id
        baseline_retired = publish_baseline(
            session,
            env.scope,
            env.ids["admin"],
            devices[0],
            UUID(segment),
            BaselinePublish(
                expected_version=1,
                state="retired",
                peers=[],
                services=[],
                rationale="Review synthetic configuration retirement",
            ),
            at - timedelta(seconds=1),
            uuid4(),
        )
        mapping_retired = publish_mapping(
            session,
            env.scope,
            env.ids["admin"],
            mapping_id,
            MappingPublish(
                version=1,
                state="retired",
                address="192.0.2.11",
                identity_confidence="high",
                rationale="Review synthetic mapping retirement",
            ),
            at - timedelta(seconds=1),
            uuid4(),
        )
        # A higher version may start before a lower scheduled version.
        future = at + timedelta(days=300)
        never_selected = publish_baseline(
            session,
            env.scope,
            env.ids["admin"],
            devices[0],
            UUID(segment),
            BaselinePublish(
                expected_version=2,
                effective_from=future,
                peers=[],
                services=[],
                rationale="Review a scheduled synthetic configuration",
            ),
            at + timedelta(seconds=1),
            uuid4(),
        )
        cutoff = at + timedelta(days=200)
        publish_baseline(
            session,
            env.scope,
            env.ids["admin"],
            devices[0],
            UUID(segment),
            BaselinePublish(
                expected_version=3,
                effective_from=cutoff,
                peers=[],
                services=[],
                rationale="Supersede a scheduled synthetic configuration",
            ),
            at + timedelta(seconds=2),
            uuid4(),
        )
        publish_mapping(
            session,
            env.scope,
            env.ids["admin"],
            mapping_id,
            MappingPublish(
                version=2,
                state="active",
                effective_from=cutoff,
                address="192.0.2.11",
                identity_confidence="high",
                rationale="Publish later synthetic mapping",
            ),
            at + timedelta(seconds=2),
            uuid4(),
        )
    with transaction(env.engine) as session:
        baseline_at_fixture = effective_baseline(session, env.scope, devices[0], UUID(segment), at)
        assert baseline_at_fixture.reason == "retired"
        assert baseline_at_fixture.selected.id == baseline_retired.id
        identity_at_fixture = resolve_static_identity(
            session, env.scope, UUID(segment), ip_address("192.0.2.11"), at
        )
        assert identity_at_fixture.status == "unknown"

    signin(env)
    for kind, identifier in (("baseline", baseline_retired.id), ("mapping", mapping_retired.id)):
        view = fetch(env.client, f"{PATH}/{kind}/{identifier}")
        assert view["state"] == "retired" and view["version"] < view["published_version"]
        assert view["has_retained_events"] is False
        assert view["has_overlapping_source"] is True and view["overlapping_reviewed_fixtures"] >= 1
        assert view["selection_window"]["until"] == cutoff.isoformat().replace("+00:00", "Z")
    view = fetch(env.client, f"{PATH}/baseline/{never_selected.id}")
    assert view["selection_window"] is None
    assert view["has_overlapping_source"] is False and view["overlapping_reviewed_fixtures"] == 0

    with transaction(env.engine) as session:
        damaged = session.get(DeviceMapping, mapping_id)
        assert damaged is not None
        damaged.version += 1
    blocked = env.client.get(f"{PATH}/mapping/{mapping_retired.id}")
    assert (
        blocked.status_code == 503
        and blocked.json()["error"]["code"] == "configuration_review_unavailable"
    )


def test_review_pins_approved_future_registration_even_without_a_registered_source(sensor_env):
    env = sensor_env.auth
    fixture = approved_fixtures()[0]
    _, revisions = configuration(
        sensor_env, {"synthetic_start_at": fixture.synthetic_start_at.isoformat()}
    )
    signin(env)
    view = fetch(env.client, f"{PATH}/mapping/{revisions[0]}")
    assert view["has_retained_events"] is False and view["has_identity_candidates"] is False
    assert view["has_overlapping_source"] is False
    assert view["overlapping_reviewed_fixtures"] >= 1


def test_fenced_source_leaves_retained_event_pins_visible(approval_scope, sensor_env):
    env, values, _, _ = approval_scope
    source_id = values["review_source_id"]
    source = {"id": str(source_id)}
    with transaction(env.engine) as session:
        baseline = session.scalar(
            select(NetworkEvent.baseline_revision_id)
            .where(
                NetworkEvent.tenant_id == env.scope.tenant_id,
                NetworkEvent.source_session_id == source_id,
                NetworkEvent.baseline_revision_id.is_not(None),
            )
            .limit(1)
        )
        assert baseline is not None
    review_url = f"{PATH}/baseline/{baseline}"
    before = fetch(env.client, review_url)
    assert before["has_overlapping_source"] and before["has_retained_events"]
    timing = fetch(env.client, positive_path(source))["timing"]
    approve(sensor_env, source, intent(timing))

    after = fetch(env.client, review_url)
    assert after["has_overlapping_source"] is False
    assert after["has_retained_events"] is True
    assert after["overlapping_reviewed_fixtures"] == before["overlapping_reviewed_fixtures"] > 0


def test_truncated_identity_leaves_a_pin_for_a_revision_outside_the_stored_candidates(sensor_env):
    env = sensor_env.auth
    source = register(sensor_env).json()["source"]
    devices, _ = configuration(sensor_env, source)
    historical = source_time(source) - timedelta(seconds=10)
    mapping = MappingCreate(
        device_id=devices[0],
        capture_segment_id=UUID(sensor_env.segment["id"]),
        address="192.0.2.11",
        identity_confidence="high",
        rationale="Review the synthetic ambiguity outside the display cap",
    )
    with transaction(env.engine) as session:
        for _ in range(100):
            create_mapping(session, env.scope, env.ids["admin"], mapping, historical, uuid4())
    assert send(sensor_env, body(source)).status_code == 200
    with transaction(env.engine) as session:
        revisions = set(
            session.scalars(
                select(MappingRevision.id).where(MappingRevision.tenant_id == env.scope.tenant_id)
            )
        )
        candidates = set(
            session.scalars(
                select(EventIdentityCandidate.mapping_revision_id).where(
                    EventIdentityCandidate.tenant_id == env.scope.tenant_id
                )
            )
        )
        assert len(revisions) == 101 and len(candidates) == 100
        (omitted,) = revisions - candidates
    signin(env)
    view = fetch(env.client, f"{PATH}/mapping/{omitted}")
    assert not view["has_identity_candidates"] and not view["has_retained_events"]
    assert view["has_truncated_candidate_evidence"] is True

    # Replay selection can shrink as more configuration is published.
    with transaction(env.engine) as session:
        observation = session.scalar(
            select(NetworkEvent.observed_at).where(
                NetworkEvent.tenant_id == env.scope.tenant_id,
                NetworkEvent.candidates_truncated.is_(True),
            )
        )
        original = session.get(MappingRevision, omitted)
        assert observation == source_time(source) and original is not None
        publish_mapping(
            session,
            env.scope,
            env.ids["admin"],
            original.mapping_id,
            MappingPublish(
                version=1,
                state="retired",
                address="192.0.2.11",
                identity_confidence="high",
                rationale="Supersede the original synthetic candidate",
            ),
            observation,
            uuid4(),
        )
    superseded = fetch(env.client, f"{PATH}/mapping/{omitted}")
    assert superseded["selection_window"]["until"] == observation.isoformat().replace("+00:00", "Z")
    assert superseded["has_truncated_candidate_evidence"] is True

    with transaction(env.engine) as session:
        foreign_address = create_mapping(
            session,
            env.scope,
            env.ids["admin"],
            MappingCreate(
                device_id=devices[0],
                capture_segment_id=UUID(sensor_env.segment["id"]),
                address="192.0.2.21",
                identity_confidence="high",
                rationale="Review a synthetic address outside the retained ambiguity",
            ),
            historical,
            uuid4(),
        )
        different_revision = session.scalar(
            select(MappingRevision.id).where(
                MappingRevision.tenant_id == env.scope.tenant_id,
                MappingRevision.mapping_id == foreign_address.id,
            )
        )
        assert different_revision is not None
    distinct = fetch(env.client, f"{PATH}/mapping/{different_revision}")
    assert distinct["has_truncated_candidate_evidence"] is False


@pytest.mark.parametrize("kind", ["baseline", "mapping"])
def test_configuration_period_uses_real_supersession_and_exact_utc_boundary(sensor_env, kind):
    env = sensor_env.auth
    source = register(sensor_env).json()["source"]
    devices, mappings = configuration(sensor_env, source)
    assert send(sensor_env, body(source)).status_code == 200
    now = env.clock()
    closes_at = now + timedelta(hours=2)
    with transaction(env.engine) as session:
        if kind == "baseline":
            original_id = session.scalar(
                select(BaselineRevision.id)
                .join(Baseline, Baseline.id == BaselineRevision.baseline_id)
                .where(Baseline.tenant_id == env.scope.tenant_id, Baseline.device_id == devices[0])
            )
        else:
            original_id = mappings[0]
    assert original_id is not None
    path = f"{PATH}/{kind}/{original_id}"
    headers = mutation_headers(signin(env))

    default = fetch(env.client, path)["timing"]
    assert default == {
        "status": "policy_disabled",
        "policy_version": 0,
        "retention_days": None,
        "age_basis_at": None,
        "review_after": None,
        "review_sha256": None,
    }
    approved = env.client.patch(
        POLICY,
        headers=headers,
        json={
            "version": 0,
            "configuration_revision_days": 1,
            "rationale": "Review the fictional configuration retention period",
        },
    )
    assert approved.status_code == 200, approved.text
    assert approved.json()["configuration_revision_days"] == 1
    assert fetch(env.client, path)["timing"]["status"] == "awaiting_supersession"

    with transaction(env.engine) as session:
        if kind == "baseline":
            publish_baseline(
                session,
                env.scope,
                env.ids["admin"],
                devices[0],
                UUID(sensor_env.segment["id"]),
                BaselinePublish(
                    expected_version=1,
                    effective_from=closes_at,
                    peers=[],
                    services=[],
                    rationale="Schedule fictional policy supersession",
                ),
                now,
                uuid4(),
            )
        else:
            original = session.get(MappingRevision, original_id)
            assert original is not None
            publish_mapping(
                session,
                env.scope,
                env.ids["admin"],
                original.mapping_id,
                MappingPublish(
                    version=1,
                    state="active",
                    effective_from=closes_at,
                    address="192.0.2.11",
                    identity_confidence="high",
                    rationale="Schedule fictional mapping supersession",
                ),
                now,
                uuid4(),
            )
    pending = fetch(env.client, path)["timing"]
    assert pending == {
        "status": "awaiting_supersession",
        "policy_version": 1,
        "retention_days": 1,
        "age_basis_at": None,
        "review_after": None,
        "review_sha256": None,
    }

    cutoff = closes_at + timedelta(days=1)
    env.clock.now = cutoff - timedelta(microseconds=1)
    headers = mutation_headers(signin(env))
    waiting = fetch(env.client, path)
    assert waiting["timing"]["status"] == "age_not_reached"
    assert datetime.fromisoformat(waiting["timing"]["age_basis_at"]) == closes_at
    assert datetime.fromisoformat(waiting["timing"]["review_after"]) == cutoff
    env.clock.now = cutoff
    elapsed = fetch(env.client, path)
    assert elapsed["timing"] == {**waiting["timing"], "status": "age_reached"}
    assert elapsed["timing"]["review_sha256"] is None
    assert elapsed["has_retained_events"] is True
    assert elapsed["has_overlapping_source"] is True
    assert elapsed["overlapping_reviewed_fixtures"] >= 1
    assert env.client.post(path, headers=headers, json={}).status_code == 405
    assert env.client.delete(path, headers=headers).status_code == 405

    disabled = env.client.patch(
        POLICY,
        headers=headers,
        json={
            "version": 1,
            "configuration_revision_days": None,
            "rationale": "Disable the fictional configuration retention period",
        },
    )
    assert disabled.status_code == 200, disabled.text
    assert fetch(env.client, path)["timing"] == {**default, "policy_version": 2}


def test_clear_revision_binding_covers_exact_configuration_and_catalogue(sensor_env, monkeypatch):
    env = sensor_env.auth
    catalogue = approved_fixtures()
    start = max(env.clock(), *(item.synthetic_end_at for item in catalogue)) + timedelta(days=2)
    devices, mappings = configuration(
        sensor_env, {"synthetic_start_at": start.isoformat()}, baseline="missing"
    )
    device, mapping_id = devices[0], mappings[0]
    segment = UUID(sensor_env.segment["id"])
    published = start
    closes = published + timedelta(seconds=10)
    with transaction(env.engine) as session:
        baseline = publish_baseline(
            session,
            env.scope,
            env.ids["admin"],
            device,
            segment,
            BaselinePublish(
                expected_version=0,
                peers=[{"address": "192.0.2.32", "label": "Fictional approved peer"}],
                services=[],
                rationale="Synthetic original baseline review binding",
            ),
            published,
            uuid4(),
        )
        baseline_id = baseline.id
        publish_baseline(
            session,
            env.scope,
            env.ids["admin"],
            device,
            segment,
            BaselinePublish(
                expected_version=1,
                peers=[],
                services=[],
                rationale="Synthetic higher baseline publication",
            ),
            closes,
            uuid4(),
        )
        original = session.get(MappingRevision, mapping_id)
        assert original is not None
        publish_mapping(
            session,
            env.scope,
            env.ids["admin"],
            original.mapping_id,
            MappingPublish(
                version=1,
                state="retired",
                address="192.0.2.11",
                identity_confidence="high",
                rationale="Synthetic higher mapping publication",
            ),
            closes,
            uuid4(),
        )

    env.clock.now = closes
    headers = mutation_headers(signin(env))
    policy = env.client.patch(
        POLICY,
        headers=headers,
        json={
            "version": 0,
            "configuration_revision_days": 1,
            "rationale": "Review configuration revisions after one day",
        },
    )
    assert policy.status_code == 200, policy.text
    baseline_path = f"{PATH}/baseline/{baseline_id}"
    mapping_path = f"{PATH}/mapping/{mapping_id}"
    waiting = fetch(env.client, baseline_path)["timing"]
    assert waiting["status"] == "age_not_reached"
    baseline_hash = waiting["review_sha256"]
    mapping_hash = fetch(env.client, mapping_path)["timing"]["review_sha256"]
    assert len(baseline_hash) == len(mapping_hash) == 64 and baseline_hash != mapping_hash

    env.clock.now = closes + timedelta(days=1)
    headers = mutation_headers(signin(env))
    before = fetch(env.client, baseline_path)
    assert before["timing"] == {**waiting, "status": "age_reached"}
    original_mapping = fetch(env.client, mapping_path)
    assert original_mapping["timing"].pop("review_sha256") == mapping_hash
    with transaction(env.engine) as session:
        row = session.get(MappingRevision, mapping_id)
        assert row is not None
        row.address = ip_address("192.0.2.14")
    changed_mapping = fetch(env.client, mapping_path)
    assert changed_mapping["timing"].pop("review_sha256") != mapping_hash
    assert changed_mapping == original_mapping
    with transaction(env.engine) as session:
        row = session.get(MappingRevision, mapping_id)
        assert row is not None
        row.address = ip_address("192.0.2.11")

    with transaction(env.engine) as session:
        peer = session.scalar(
            select(BaselinePeer).where(
                BaselinePeer.tenant_id == env.scope.tenant_id,
                BaselinePeer.revision_id == baseline_id,
            )
        )
        assert peer is not None
        peer.label = "Changed equally sized peer data"
    changed = fetch(env.client, baseline_path)
    after_hash = changed["timing"].pop("review_sha256")
    assert after_hash != baseline_hash
    before["timing"].pop("review_sha256")
    assert changed == before

    changed_catalogue = (
        catalogue[0].model_copy(update={"content_sha256": "a" * 64}),
        *catalogue[1:],
    )
    monkeypatch.setattr(
        "mediguard_api.retention.configuration.approved_fixtures", lambda: changed_catalogue
    )
    assert fetch(env.client, mapping_path)["timing"]["review_sha256"] != mapping_hash
    monkeypatch.setattr(
        "mediguard_api.retention.configuration.approved_fixtures",
        lambda: tuple(reversed(catalogue)),
    )
    assert fetch(env.client, mapping_path)["timing"]["review_sha256"] == mapping_hash

    updated = env.client.patch(
        POLICY,
        headers=headers,
        json={
            "version": 1,
            "expired_session_days": 2,
            "rationale": "Change an independent synthetic retention period",
        },
    )
    assert updated.status_code == 200, updated.text
    after_policy = fetch(env.client, mapping_path)["timing"]
    assert after_policy["policy_version"] == 2
    assert after_policy["review_sha256"] != mapping_hash
    before_third = fetch(env.client, baseline_path)["timing"]["review_sha256"]

    now = env.clock()
    with transaction(env.engine) as session:
        publish_baseline(
            session,
            env.scope,
            env.ids["admin"],
            device,
            segment,
            BaselinePublish(
                expected_version=2,
                peers=[],
                services=[],
                rationale="Synthetic third baseline publication",
            ),
            now,
            uuid4(),
        )
    after_publish = fetch(env.client, baseline_path)
    assert after_publish["published_version"] == 3
    assert after_publish["timing"]["review_sha256"] != before_third

    eligible_review = fetch(env.client, mapping_path)
    assert eligible_review["overlapping_reviewed_fixtures"] == 0
    overlap = catalogue[0].model_copy(
        update={"synthetic_start_at": start, "synthetic_end_at": start}
    )
    monkeypatch.setattr(
        "mediguard_api.retention.configuration.approved_fixtures", lambda: (overlap,)
    )
    blocked = fetch(env.client, mapping_path)
    assert blocked["overlapping_reviewed_fixtures"] == 1
    assert blocked["timing"]["review_sha256"] is None
    monkeypatch.setattr(
        "mediguard_api.retention.configuration.approved_fixtures", lambda: catalogue
    )

    with transaction(env.engine) as session:
        session.execute(
            delete(BaselinePeer).where(
                BaselinePeer.tenant_id == env.scope.tenant_id,
                BaselinePeer.revision_id == baseline_id,
            )
        )
    assert env.client.get(baseline_path).status_code == 503
