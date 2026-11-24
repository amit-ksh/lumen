"""Collect trusted retained-row and erasure progress evidence for recovery."""

from dataclasses import dataclass
from uuid import UUID

from sqlalchemy.orm import Session

from mediguard_api.errors import ApiError
from mediguard_api.retention import positive_erasure
from mediguard_api.retention.positive_erasure_progress import journal_operations, verify_stage
from mediguard_api.retention.recovery_record import RecoveryBlocked

MISMATCH = "positive_evidence_erasure_progress_mismatch"
LEGACY = "positive_evidence_erasure_progress_record_required"


@dataclass(frozen=True)
class PositiveErasureEvidence:
    authorizations: dict[UUID, tuple[object, ...]]
    progress: dict[UUID, tuple[object, ...]]
    retained_expiry_digests: dict[UUID, str]
    detectors: dict[UUID, str]


def erasure_evidence(session: Session, tenant: UUID) -> PositiveErasureEvidence:
    journaled = journal_operations(session, tenant)
    pairs = positive_erasure.authorization_pairs(session, tenant)
    if journaled - {row.id for row, _ in pairs}:
        raise RecoveryBlocked(MISMATCH)

    result = PositiveErasureEvidence({}, {}, {}, {})
    for row, audit in pairs:
        try:
            stage = verify_stage(session, row, audit)
        except ApiError:
            raise RecoveryBlocked(
                MISMATCH if row.id in journaled else positive_erasure.MISMATCH
            ) from None
        receipt, journal = stage.receipt, stage.journal
        result.authorizations[row.id] = (
            row.id,
            receipt.expiry_id,
            audit.id,
            audit.sequence,
            audit.entry_hash,
        )
        if journal.seal is None:
            continue
        assert journal.latest_audit is not None
        result.progress[row.id] = (
            row.id,
            receipt.expiry_id,
            journal.step,
            journal.phase,
            *journal.latest_audit,
        )
        if receipt.expiry_id in result.retained_expiry_digests or (
            stage.scope.kind == "network"
            and any(case.id in result.detectors for case in journal.seal.cases)
        ):
            raise RecoveryBlocked(MISMATCH)
        result.retained_expiry_digests[receipt.expiry_id] = receipt.retained_sha256
        if stage.scope.kind == "network":
            result.detectors.update({case.id: case.detector_sha256 for case in journal.seal.cases})
    if result.progress.keys() != journaled:
        raise RecoveryBlocked(MISMATCH)
    return result
