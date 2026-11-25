"""Use a supplied transaction for tests; never print the database URL."""

from alembic import context
from mediguard_api.ai.models import AiAssistanceJob  # noqa: F401
from mediguard_api.anchoring.models import AuditAnchor  # noqa: F401
from mediguard_api.audit.epoch_models import AuditEpochSeal  # noqa: F401
from mediguard_api.audit.models import AuditEvent, AuditHead  # noqa: F401
from mediguard_api.auth.models import User  # noqa: F401
from mediguard_api.baselines.models import (  # noqa: F401
    Baseline,
    BaselineDomain,
    BaselinePeer,
    BaselineRevision,
    BaselineService,
)
from mediguard_api.db import Base, database_engine
from mediguard_api.demo.models import DemoSeedRun  # noqa: F401
from mediguard_api.detection.gap_models import (  # noqa: F401
    HeartbeatGapJob,
    SensorGapAlert,
    SensorGapEpisode,
    SensorGapIncident,
    SensorGapTimer,
    SensorVisibilityClock,
)
from mediguard_api.detection.models import (  # noqa: F401
    AlertMatch,
    IncidentAlert,
    NetworkAlert,
    NetworkIncident,
    RuleDefinition,
    RuleEvaluation,
    RuleTask,
)
from mediguard_api.detection.temporal_models import (  # noqa: F401
    FailureWindowAnchor,
    FailureWindowSnapshot,
    FailureWindowWitness,
    SourceWindowClock,
    WindowAdmission,
)
from mediguard_api.dns.models import DnsObservation  # noqa: F401
from mediguard_api.identity.models import (  # noqa: F401
    DeviceHardwareBinding,
    DeviceHardwareBindingRevision,
    IdentityObservation,
    IdentityRuleEvaluation,
)
from mediguard_api.imports.models import (  # noqa: F401
    BindingSuggestion,
    ExternalAssetAttribute,
    ImportBatch,
)
from mediguard_api.ingestion.models import (  # noqa: F401
    EvaluationJob,
    EventIdentityCandidate,
    IngestBatch,
    IngestResult,
    NetworkEvent,
)
from mediguard_api.inventory.models import CaptureSegment, Device, DeviceMapping, MappingRevision  # noqa: F401
from mediguard_api.investigations.models import (  # noqa: F401
    InvestigationHandle,
    InvestigationHistory,
    InvestigationNote,
    InvestigationReceipt,
    ManualIncident,
    ManualIncidentAlert,
)
from mediguard_api.mfa.models import (  # noqa: F401
    LoginChallenge,
    MfaRecoveryCode,
    UserMfaFactor,
)
from mediguard_api.oidc.models import TenantOidcProvider, UserExternalIdentity  # noqa: F401
from mediguard_api.retention.models import RetentionPolicyRevision, RetentionRun  # noqa: F401
from mediguard_api.saved_filters.models import SavedFilter  # noqa: F401
from mediguard_api.sensors.certificate_models import SensorCertificate  # noqa: F401
from mediguard_api.sensors.models import Sensor, SensorCredential, SensorHeartbeat  # noqa: F401
from mediguard_api.settings import get_settings
from mediguard_api.signals.models import (  # noqa: F401
    SignalAlert,
    SignalAlertEvidence,
    SignalIncident,
    SignalIncidentAlert,
)
from mediguard_api.sources.models import SourceCompletion, SourceSession  # noqa: F401
from mediguard_api.tenancy.models import Tenant, TenantLifecycleEvent  # noqa: F401
from mediguard_api.workspace.models import WorkspaceSettings  # noqa: F401
from sqlalchemy.engine import Connection

config = context.config


def migrate(connection: Connection) -> None:
    context.configure(connection=connection, target_metadata=Base.metadata, compare_type=True)
    with context.begin_transaction():
        context.run_migrations()


if context.is_offline_mode():
    raise RuntimeError("Offline migrations require a separately reviewed SQL export workflow")
elif config.attributes.get("connection") is not None:
    migrate(config.attributes["connection"])
else:
    settings = get_settings()
    if settings.database_url is None:
        raise RuntimeError("Database configuration is required")
    engine = database_engine(settings.database_url.get_secret_value())
    try:
        with engine.connect() as connection:
            migrate(connection)
    finally:
        engine.dispose()
