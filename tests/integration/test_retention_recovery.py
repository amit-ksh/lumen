"""Offline retention coverage against real PostgreSQL recovery points."""

from datetime import timedelta
from uuid import UUID

import pytest
from alembic import command
from mediguard_api.audit.models import AuditHead
from mediguard_api.audit.service import verify_chain
from mediguard_api.db import transaction
from mediguard_api.retention import recovery
from mediguard_api.retention.models import RetentionPolicyRevision, RetentionRun
from mediguard_api.sources.models import SourceSession

from tests.conftest import migration_config
from tests.integration.auth_support import signin
from tests.integration.test_detection_worker import drain
from tests.integration.test_retention_approval import approve, request
from tests.integration.test_retention_eligibility import mature_source as mature_source
from tests.integration.test_retention_purge import until_phase
from tests.integration.test_retention_source_guards import domain_snapshot
from tests.integration.test_retention_storage import policy_values
from tests.integration.test_retention_storage import source_storage as source_storage
from tests.integration.test_source_completion import complete, ready

pytestmark = pytest.mark.postgres


def test_older_point_containing_source_cannot_reopen_after_approval(mature_source):
    env, source, _ = mature_source
    signin(env.auth)
    with recovery.snapshot(env.auth.engine) as prior:
        with recovery.snapshot(env.auth.engine) as current:
            assert recovery.check_coverage(current, prior) == recovery.RecoveryCoverage(2, 0)
        approve(env, request(source))
        before = domain_snapshot(env)
        with recovery.snapshot(env.auth.engine) as current:
            with pytest.raises(recovery.RecoveryBlocked, match="missing_retention_fence"):
                recovery.check_coverage(current, prior)
        assert domain_snapshot(env) == before


def test_older_point_before_registration_cannot_reopen_after_approval(sensor_env):
    env = sensor_env
    with recovery.snapshot(env.auth.engine) as prior:
        source = ready(env)
        assert complete(env, source).status_code == 200
        with transaction(env.auth.engine) as session:
            session.add(RetentionPolicyRevision(**policy_values(env.auth)))
        assert drain(env)
        env.auth.clock.now += timedelta(days=30)
        signin(env.auth)
        approve(env, request(source))
        with recovery.snapshot(env.auth.engine) as current:
            with pytest.raises(recovery.RecoveryBlocked, match="missing_retention_fence"):
                recovery.check_coverage(current, prior)


def test_existing_fence_covers_authority_after_cleanup_progress(mature_source):
    env, source, _ = mature_source
    signin(env.auth)
    run = approve(env, request(source))
    with recovery.snapshot(env.auth.engine) as prior:
        until_phase(env, run, 9)
        before = domain_snapshot(env)
        with recovery.snapshot(env.auth.engine) as current:
            assert recovery.check_coverage(current, prior) == recovery.RecoveryCoverage(2, 1)
            with pytest.raises(recovery.RecoveryBlocked, match="audit_lineage_mismatch"):
                recovery.check_coverage(prior, current)
        assert domain_snapshot(env) == before


@pytest.mark.parametrize(
    "mutation, expected",
    [
        ("run_deleted", "approval_coverage_mismatch"),
        ("immutable_input", "retention_fence_mismatch"),
        ("audit_head", "audit_verification_failed"),
    ],
)
def test_recovery_refuses_inconsistent_approval_binding_or_audit(mature_source, mutation, expected):
    env, source, _ = mature_source
    signin(env.auth)
    run = approve(env, request(source))
    with recovery.snapshot(env.auth.engine) as reference:
        with transaction(env.auth.engine) as session:
            if mutation == "run_deleted":
                row = session.get(RetentionRun, (env.auth.scope.tenant_id, run.id))
                session.delete(row)
            elif mutation == "immutable_input":
                row = session.get(SourceSession, UUID(source["id"]))
                row.content_sha256 = "f" * 64
            else:
                row = session.get(AuditHead, env.auth.scope.tenant_id)
                row.last_hash = "f" * 64
        with recovery.snapshot(env.auth.engine) as candidate:
            with pytest.raises(recovery.RecoveryBlocked, match=expected):
                recovery.check_coverage(reference, candidate)


def test_snapshot_audit_mode_refuses_an_unlocked_read_committed_session(auth_env):
    with transaction(auth_env.engine) as session:
        with pytest.raises(ValueError, match="read-only repeatable-read snapshot"):
            verify_chain(session, auth_env.scope, read_only_snapshot=True)
        assert verify_chain(session, auth_env.scope).valid


def test_recovery_refuses_a_schema_without_the_current_fence_tables(auth_env):
    with auth_env.engine.begin() as connection:
        command.downgrade(migration_config(connection), "0020_note_formats")
    with pytest.raises(recovery.RecoveryBlocked, match="migration_required"):
        with recovery.snapshot(auth_env.engine):
            pytest.fail("A pre-retention schema must not enter the comparison")


def test_saved_record_detects_missing_fence_without_reference_session(mature_source):
    env, source, _ = mature_source
    signin(env.auth)
    with recovery.snapshot(env.auth.engine) as prior:
        run = approve(env, request(source))
        with recovery.snapshot(env.auth.engine) as current:
            record = recovery.capture_record(current)
        with pytest.raises(recovery.RecoveryBlocked, match="missing_retention_fence"):
            recovery.check_record(record, prior)
        with recovery.snapshot(env.auth.engine) as approved:
            until_phase(env, run, 9)
            with recovery.snapshot(env.auth.engine) as finished:
                after_cleanup = recovery.capture_record(finished)
                assert after_cleanup.canonical_bytes() != record.canonical_bytes()
                with pytest.raises(recovery.RecoveryBlocked, match="audit_lineage_mismatch"):
                    recovery.check_record(record, finished)
            assert recovery.check_record(after_cleanup, approved) == recovery.RecoveryCoverage(2, 1)


def test_saved_record_refuses_same_approval_with_altered_source_binding(mature_source):
    env, source, _ = mature_source
    signin(env.auth)
    approve(env, request(source))
    with recovery.snapshot(env.auth.engine) as reference:
        record = recovery.capture_record(reference)
    with transaction(env.auth.engine) as session:
        row = session.get(SourceSession, UUID(source["id"]))
        row.content_sha256 = "f" * 64
    with recovery.snapshot(env.auth.engine) as candidate:
        with pytest.raises(recovery.RecoveryBlocked, match="retention_fence_mismatch"):
            recovery.check_record(record, candidate)
