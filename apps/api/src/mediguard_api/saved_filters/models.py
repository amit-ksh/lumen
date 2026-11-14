from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Integer,
    String,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from mediguard_api.db import Base


class SavedFilter(Base):
    __tablename__ = "saved_filters"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "owner_id"],
            ["users.tenant_id", "users.id"],
            name="fk_saved_filters_tenant_owner",
            ondelete="RESTRICT",
        ),
        UniqueConstraint(
            "tenant_id", "owner_id", "resource", "name", name="uq_saved_filters_owner_resource_name"
        ),
        CheckConstraint("version BETWEEN 1 AND 2147483647", name="version_range"),
        CheckConstraint("schema_version = 1", name="schema_version"),
        CheckConstraint("resource IN ('events', 'alerts', 'incidents')", name="resource"),
        CheckConstraint(
            "length(name) BETWEEN 1 AND 64 AND name = btrim(name) AND name !~ "
            "'[[:cntrl:]]' AND name = normalize(name, NFC)",
            name="name_format",
        ),
        CheckConstraint(
            "jsonb_typeof(filters) = 'object' AND octet_length(filters::text) <= 4096",
            name="filters_bound",
        ),
        CheckConstraint(
            "CASE WHEN resource = 'events' THEN filters - ARRAY['device_id','sensor_id',"
            "'capture_segment_id','source_session_id','origin_ip','responder_ip',"
            "'transport','identity_status','time_quality','observed_from',"
            "'observed_until','origin_port','responder_port']::text[] = '{}'::jsonb "
            "WHEN resource = 'alerts' THEN filters - ARRAY['kind','rule_id','severity',"
            "'device_id','sensor_id','created_from','created_until']::text[] = "
            "'{}'::jsonb ELSE filters - ARRAY['kind','rule_id','severity','device_id',"
            "'sensor_id','created_from','created_until','status']::text[] = '{}'::jsonb "
            "END",
            name="filter_keys",
        ),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True)
    tenant_id: Mapped[UUID] = mapped_column(ForeignKey("tenants.id", ondelete="RESTRICT"))
    owner_id: Mapped[UUID] = mapped_column()
    resource: Mapped[str] = mapped_column(String(16))
    name: Mapped[str] = mapped_column(String(64))
    schema_version: Mapped[int] = mapped_column(Integer)
    version: Mapped[int] = mapped_column(Integer)
    filters: Mapped[dict[str, object]] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
