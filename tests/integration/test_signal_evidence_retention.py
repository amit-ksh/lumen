"""Signal-evidence retention (ADR-0061): expiry, fences, erasure, recovery and purge, DNS and identity."""

from datetime import timedelta
from hashlib import sha256
from uuid import UUID, uuid4

import pytest
from alembic import command
from mediguard_api.db import MIGRATION_HEAD, transaction
from mediguard_api.dns.models import DnsObservation
from mediguard_api.errors import ApiError
from mediguard_api.identity.models import IdentityObservation, IdentityRuleEvaluation
from mediguard_api.retention import (
    positive_erasure,
    recovery,
    signal_evidence,
    signal_expiry,
    signal_observations,
)
from mediguard_api.retention import positive_erasure_progress as worker
from mediguard_api.retention.models import (
    PositiveEvidenceExpiry,
    PositiveEvidenceExpiryObservation,
)
from mediguard_api.retention.recovery_record import RecoveryBlocked, read_record
from mediguard_api.retention.schemas import PositiveEvidenceApproval, SessionRetentionRequest
from mediguard_api.signals.models import SignalAlert, SignalAlertEvidence, SignalIncident
from sqlalchemy import delete, func, insert, select, update
from sqlalchemy.exc import IntegrityError

from tests.conftest import migration_config
from tests.integration import dns_support, identity_support
from tests.integration.auth_support import mutation_headers, signin
from tests.integration.test_investigation_erasure import close_case, reviewed_request
from tests.integration.test_investigation_expiry_review import POLICY, set_days
from tests.integration.test_investigation_reads import INCIDENTS, fetch
from tests.integration.test_retention_approval import authorized

pytestmark = pytest.mark.postgres
REVIEW = "/api/v1/retention-signal-incidents/{}/evidence"


def seed(env, family):
    if family == "dns":
        dns_support.configure(env)
        dns_support.enable(env)
        sent = dns_support.send(env, dns_support.body(dns_support.fixture_rows("dns-v1-positive")))
    else:
        identity_support.configure(env)
        identity_support.enable(env)
        sent = identity_support.send(
            env, identity_support.body(identity_support.fixture_rows("identity-v1-positive"))
        )
    assert sent.status_code == 200, sent.text
    with transaction(env.auth.engine) as session:
        return session.scalar(
            select(SignalIncident.id).where(
                SignalIncident.tenant_id == env.auth.scope.tenant_id,
                SignalIncident.family == family,
                SignalIncident.subject_kind == "device",
            )
        )


def review(env, incident):
    return fetch(env.auth.client, REVIEW.format(incident))


def retire(env, incident):
    """Close, set both periods, and retire the signal incident through the real API."""
    auth = env.auth
    headers = mutation_headers(signin(auth))
    detail = fetch(auth.client, f"{INCIDENTS}/{incident}", kind="signal")
    close_case(auth, headers, "signal", str(incident), detail["version"])
    assert (
        set_days(auth, headers, 0, 1, dns_observation_days=1, passive_identity_days=1).status_code
        == 200
    )
    auth.clock.now += timedelta(days=2)
    headers = mutation_headers(signin(auth))
    done = auth.client.post(
        f"{INCIDENTS}/{incident}/retention-expiry",
        params={"kind": "signal"},
        headers=headers,
        json=reviewed_request(auth, "signal", str(incident)),
    )
    assert done.status_code == 200, done.text


def eligible(env, incident):
    env.auth.clock.now += timedelta(days=1)
    signin(env.auth)
    result = review(env, incident)
    assert result["timing"]["status"] == "age_reached", result
    return result


def approval(timing, **changes):
    return PositiveEvidenceApproval.model_validate(
        {
            "confirm_expiry": True,
            "operation_id": str(uuid4()),
            "policy_version": timing["policy_version"],
            "component_sha256": timing["component_sha256"],
            **changes,
        }
    )


def approve(env, incident, request):
    with authorized(env) as context:
        return signal_expiry.approve(context, incident, request, uuid4())


def erase(env, expiry):
    with authorized(env, write=False) as context:
        plan = positive_erasure.review(context, expiry)
    with authorized(env) as context:
        authority = positive_erasure.authorize(
            context,
            expiry,
            positive_erasure.ErasureAuthorization(
                operation_id=uuid4(), confirm_erasure=True, plan_sha256=plan.sha256
            ),
            uuid4(),
        )
    progress = worker.Progress(0, 0, 0)
    for _ in range(len(plan.phases) + 3):
        with transaction(env.auth.engine) as session:
            progress = worker.advance(
                session, env.auth.scope, authority.id, expected_step=progress.step
            )
        if progress.next_phase == len(plan.phases):
            break
    assert progress.next_phase == len(plan.phases)
    return plan, authority


def counts(env):
    tenant = env.auth.scope.tenant_id
    with transaction(env.auth.engine) as session:
        return {
            model.__tablename__: session.scalar(
                select(func.count()).select_from(model).where(model.tenant_id == tenant)
            )
            for model in (
                DnsObservation,
                IdentityObservation,
                IdentityRuleEvaluation,
                SignalAlert,
                SignalAlertEvidence,
                SignalIncident,
            )
        }


@pytest.mark.parametrize("family", ["dns", "identity"])
def test_review_states_walk_disabled_pending_held_and_age(sensor_env, family):
    env = sensor_env
    incident = seed(env, family)
    assert review(env, incident)["timing"]["status"] == "policy_disabled"
    auth = env.auth
    headers = mutation_headers(signin(auth))
    detail = fetch(auth.client, f"{INCIDENTS}/{incident}", kind="signal")
    version = close_case(auth, headers, "signal", str(incident), detail["version"])
    assert (
        set_days(auth, headers, 0, 1, dns_observation_days=1, passive_identity_days=1).status_code
        == 200
    )
    pending = review(env, incident)
    assert pending["timing"]["status"] == "investigation_pending"
    assert pending["unretired_count"] == 1 and pending["family"] == family
    hold = {
        "operation_id": str(uuid4()),
        "expected_investigation_version": version,
        "expected_hold_version": 0,
        "held": True,
    }
    path = f"{INCIDENTS}/{incident}/retention-hold"
    assert (
        auth.client.patch(path, headers=headers, params={"kind": "signal"}, json=hold).status_code
        == 200
    )
    assert review(env, incident)["timing"]["status"] == "held"
    release = hold | {"operation_id": str(uuid4()), "expected_hold_version": 1, "held": False}
    assert (
        auth.client.patch(
            path, headers=headers, params={"kind": "signal"}, json=release
        ).status_code
        == 200
    )
    auth.clock.now += timedelta(days=2)
    headers = mutation_headers(signin(auth))
    assert (
        auth.client.post(
            f"{INCIDENTS}/{incident}/retention-expiry",
            params={"kind": "signal"},
            headers=headers,
            json=reviewed_request(auth, "signal", str(incident)),
        ).status_code
        == 200
    )
    young = review(env, incident)["timing"]
    assert young["status"] == "age_not_reached" and young["component_sha256"]
    eligible(env, incident)


@pytest.mark.parametrize("family", ["dns", "identity"])
def test_positive_observations_cannot_be_deleted_or_purged(sensor_env, family):
    env = sensor_env
    seed(env, family)
    model = DnsObservation if family == "dns" else IdentityRuleEvaluation
    with pytest.raises(IntegrityError):
        with transaction(env.auth.engine) as session:
            ids = session.scalars(
                select(
                    SignalAlertEvidence.dns_observation_id
                    if family == "dns"
                    else SignalAlertEvidence.identity_evaluation_id
                )
            ).all()
            session.execute(delete(model).where(model.id.in_(ids)))
    auth = env.auth
    headers = mutation_headers(signin(auth))
    column = "dns_observation_days" if family == "dns" else "passive_identity_days"
    assert (
        auth.client.patch(
            POLICY,
            headers=headers,
            json={"version": 0, column: 1, "rationale": "Reviewed fictional observation period"},
        ).status_code
        == 200
    )
    auth.clock.now += timedelta(days=30)
    signin(auth)
    before = counts(env)
    with authorized(env) as context:
        row = signal_observations.run(
            context,
            family,
            SessionRetentionRequest(operation_id=uuid4(), policy_version=1),
            uuid4(),
        )
    after = counts(env)
    assert after["signal_alert_evidence"] == before["signal_alert_evidence"]
    assert after["signal_alerts"] == before["signal_alerts"]
    if family == "dns":
        assert row.observations_erased == 0 and after == before
    else:
        # Only observations no alert references may go; every positive one remains.
        with transaction(env.auth.engine) as session:
            positive = set(
                session.scalars(
                    select(IdentityRuleEvaluation.observation_id).join(
                        SignalAlertEvidence,
                        SignalAlertEvidence.identity_evaluation_id == IdentityRuleEvaluation.id,
                    )
                )
            )
            kept = set(session.scalars(select(IdentityObservation.id)))
        assert positive and positive <= kept


@pytest.mark.parametrize("family", ["dns", "identity"])
def test_non_positive_observations_purge_through_one_audited_idempotent_receipt(sensor_env, family):
    env = sensor_env
    seed(env, family)
    fixture = "dns-v1-near-misses" if family == "dns" else "identity-v1-near-misses"
    support = dns_support if family == "dns" else identity_support
    assert support.send(env, support.body(support.fixture_rows(fixture))).status_code == 200
    before = counts(env)
    auth = env.auth
    headers = mutation_headers(signin(auth))
    column = "dns_observation_days" if family == "dns" else "passive_identity_days"
    assert (
        auth.client.patch(
            POLICY,
            headers=headers,
            json={"version": 0, column: 1, "rationale": "Reviewed fictional observation period"},
        ).status_code
        == 200
    )
    young = fetch(
        auth.client, f"/api/v1/retention-{'dns' if family == 'dns' else 'identity'}-observations"
    )
    assert young["eligible_in_next_batch"] == 0
    auth.clock.now += timedelta(days=2)
    signin(auth)
    operation = uuid4()
    request = SessionRetentionRequest(operation_id=operation, policy_version=1)
    with authorized(env) as context:
        first = signal_observations.run(context, family, request, uuid4())
    assert first.observations_erased > 0
    with authorized(env) as context:
        again = signal_observations.run(context, family, request, uuid4())
        assert again.observations_erased == first.observations_erased
        assert again.executed_at == first.executed_at
        with pytest.raises(ApiError) as conflict:
            signal_observations.run(
                context,
                family,
                SessionRetentionRequest(operation_id=operation, policy_version=2),
                uuid4(),
            )
        assert conflict.value.status in {404, 409}
    after = counts(env)
    assert after["signal_alert_evidence"] == before["signal_alert_evidence"]
    assert after["signal_alerts"] == before["signal_alerts"]
    key = "dns_observations" if family == "dns" else "passive_identity_observations"
    assert after[key] < before[key]


@pytest.mark.parametrize("family", ["dns", "identity"])
def test_expiry_fences_erases_and_recovery_refuses_resurrection(sensor_env, family):
    env = sensor_env
    incident = seed(env, family)
    retire(env, incident)
    timing = eligible(env, incident)["timing"]
    before_counts = counts(env)

    # Cross-tenant: the foreign administrator cannot see or approve the component.
    with pytest.raises(ApiError) as hidden:
        with transaction(env.auth.engine) as session:
            signal_evidence.assess(session, env.auth.foreign_scope, incident, env.auth.clock.now)
    assert hidden.value.status == 404

    with recovery.snapshot(env.auth.engine) as pre_approval:
        request = approval(timing)
        receipt = approve(env, incident, request)
        assert receipt.review_incident_id == incident and receipt.review_family == family
        assert approve(env, incident, request) == receipt  # idempotent retry returns the original
        with pytest.raises(ApiError) as other:
            approve(
                env,
                incident,
                approval(timing, operation_id=str(request.operation_id), component_sha256="0" * 64),
            )
        assert other.value.code == "operation_conflict"
        with pytest.raises(ApiError) as again:
            approve(env, incident, approval(timing))
        assert again.value.code in {"already_expired", "review_conflict"}

        with recovery.snapshot(env.auth.engine) as reference:
            record = recovery.capture_record(reference)
            content = record.canonical_bytes()
            portable = read_record(content, sha256(content).hexdigest())
            assert sum(entry.positive_expiry_count for entry in record.tenants) == 1
            for verify, baseline in (
                (recovery.check_coverage, reference),
                (recovery.check_record, portable),
            ):
                with pytest.raises(RecoveryBlocked, match="missing_positive_evidence_expiry"):
                    verify(baseline, pre_approval)

    with transaction(env.auth.engine) as session:
        fences = session.scalars(select(PositiveEvidenceExpiryObservation)).all()
        assert len(fences) == receipt.observation_count >= 1
        kind = "dns_observation" if family == "dns" else "identity_evaluation"
        assert {item.evidence_kind for item in fences} == {kind}
        marked = session.scalar(
            select(SignalAlert.id).where(SignalAlert.evidence_expiry_id == receipt.id)
        )
        assert marked is not None
        stored = session.get(PositiveEvidenceExpiry, (env.auth.scope.tenant_id, receipt.id))
        assert stored is not None and stored.review_kind == "signal"
    alerts_live = fetch(env.auth.client, "/api/v1/alerts", kind="signal")["items"]
    with transaction(env.auth.engine) as session:
        hidden_ids = {
            str(item)
            for item in session.scalars(
                select(SignalAlert.id).where(SignalAlert.evidence_expiry_id == receipt.id)
            )
        }
    assert hidden_ids and not hidden_ids & {item["id"] for item in alerts_live}

    # After expiry a new group opens in the same bucket (DNS replay with a new key).
    if family == "dns":
        later = dns_support.send(
            env,
            dns_support.body(
                [dns_support.row_for(9, "later.vendor-lab.test", ts=dns_support.BASE_TS + 130)]
            ),
        )
        assert later.status_code == 200
        with transaction(env.auth.engine) as session:
            live = session.scalars(
                select(SignalIncident).where(SignalIncident.evidence_expiry_id.is_(None))
            ).all()
            assert len(live) == 1 and live[0].id != incident
            assert (
                session.scalar(
                    select(func.count())
                    .select_from(SignalAlert)
                    .where(SignalAlert.evidence_expiry_id == receipt.id)
                )
                == 1
            )

    with recovery.snapshot(env.auth.engine) as reference:
        record = recovery.capture_record(reference)
    saved = None
    if family == "dns":
        with transaction(env.auth.engine) as session:
            saved = (
                session.execute(
                    select(DnsObservation.__table__).where(
                        DnsObservation.id.in_(
                            select(PositiveEvidenceExpiryObservation.evidence_ref_id)
                        )
                    )
                )
                .mappings()
                .first()
            )
    plan, _ = erase(env, receipt.id)
    after = counts(env)
    assert (
        after["signal_alert_evidence"] < before_counts["signal_alert_evidence"] or family == "dns"
    )
    with transaction(env.auth.engine) as session:
        assert (
            session.scalar(
                select(func.count())
                .select_from(SignalAlertEvidence)
                .join(SignalAlert, SignalAlert.id == SignalAlertEvidence.alert_id)
                .where(SignalAlert.evidence_expiry_id == receipt.id)
            )
            == 0
        )
        assert (
            session.scalar(select(func.count()).select_from(PositiveEvidenceExpiryObservation))
            == receipt.observation_count
        )
        survivors = session.scalar(
            select(func.count())
            .select_from(SignalAlert)
            .where(SignalAlert.evidence_expiry_id == receipt.id)
        )
        assert survivors == receipt.alert_count
    if family == "dns":
        assert after["dns_observations"] < before_counts["dns_observations"]
    with recovery.snapshot(env.auth.engine) as erased:
        assert recovery.capture_record(erased).version >= 10
        # The erased state is consistent with itself.
        with recovery.snapshot(env.auth.engine) as same:
            assert recovery.check_coverage(erased, same).positive_expiry_count == 1
    assert plan.phases

    # Damage: a restore cannot bring back a fenced observation or reopen the closed group.
    with recovery.snapshot(env.auth.engine) as reference:
        if family == "dns" and saved is not None:
            with transaction(env.auth.engine) as session:
                session.execute(insert(DnsObservation.__table__).values(dict(saved)))
            with recovery.snapshot(env.auth.engine) as resurrected:
                with pytest.raises(RecoveryBlocked):
                    recovery.check_coverage(reference, resurrected)
            with transaction(env.auth.engine) as session:
                session.execute(delete(DnsObservation).where(DnsObservation.id == saved["id"]))
        reopen = (
            update(SignalAlert)
            .where(SignalAlert.evidence_expiry_id == receipt.id)
            .values(evidence_expiry_id=None, expired_incident_id=None)
        )
        if family == "dns":
            # A live group already exists in the bucket, so the database itself refuses to reopen.
            with pytest.raises(IntegrityError):
                with transaction(env.auth.engine) as session:
                    session.execute(reopen)
        else:
            with transaction(env.auth.engine) as session:
                session.execute(reopen)
            with recovery.snapshot(env.auth.engine) as reopened:
                with pytest.raises(RecoveryBlocked):
                    recovery.check_coverage(reference, reopened)
    assert record


def test_migration_downgrade_refuses_after_a_signal_approval(sensor_env):
    env = sensor_env
    incident = seed(env, "dns")
    retire(env, incident)
    timing = eligible(env, incident)["timing"]
    with env.auth.engine.begin() as connection:
        command.downgrade(migration_config(connection), "0045_passive_identity")
        command.upgrade(migration_config(connection), "head")
        command.check(migration_config(connection))
    approve(env, incident, approval(timing))
    with pytest.raises(RuntimeError, match="Signal evidence retention history"):
        with env.auth.engine.begin() as connection:
            command.downgrade(migration_config(connection), "0045_passive_identity")
    with env.auth.engine.begin() as connection:
        assert (
            connection.scalar(
                __import__("sqlalchemy").text("SELECT version_num FROM alembic_version")
            )
            == MIGRATION_HEAD
        )
    assert UUID(str(incident))
