"""Helpers for the cross-tenant sweep (F5): operations come from the generated OpenAPI list.

Nothing here is hand-listed per endpoint except how a path parameter name maps to the tables
that hold tenant A's rows; an unmapped parameter name makes the sweep fail loudly.
"""

import re
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any
from uuid import uuid4

from mediguard_api.openapi import PUBLIC_BROWSER_ROUTES, PUBLIC_REDIRECT_PATHS
from sqlalchemy import text
from sqlalchemy.engine import Engine

PATH_TABLES: dict[str, tuple[str, ...]] = {
    "user_id": ("users",),
    "segment_id": ("capture_segments",),
    "device_id": ("devices",),
    "mapping_id": ("device_mappings",),
    "sensor_id": ("sensors",),
    "certificate_id": ("sensor_certificates",),
    "baseline_id": ("baselines",),
    "revision_id": (
        "baseline_revisions",
        "mapping_revisions",
        "device_hardware_binding_revisions",
        "retention_policy_revisions",
    ),
    "batch_id": ("import_batches",),
    "suggestion_id": ("binding_suggestions",),
    "binding_id": ("device_hardware_bindings",),
    "filter_id": ("saved_filters",),
    "incident_id": (
        "network_incidents",
        "sensor_gap_incidents",
        "manual_incidents",
        "signal_incidents",
    ),
    "alert_id": ("network_alerts", "sensor_gap_alerts", "signal_alerts"),
    "event_id": ("network_events", "audit_events"),
    "observation_id": ("dns_observations", "passive_identity_observations"),
    "source_id": ("source_sessions",),
    "run_id": (
        "retention_runs",
        "session_retention_runs",
        "credential_retention_runs",
        "heartbeat_retention_runs",
        "dns_retention_runs",
        "identity_retention_runs",
        "saved_filter_retention_runs",
    ),
    "operation_id": (
        "retention_configuration_approvals",
        "retention_configuration_erasures",
        "positive_evidence_expiries",
        "positive_evidence_erasure_runs",
        "investigation_hold_revisions",
        "investigation_retirements",
        "saved_filter_expiries",
    ),
    "expiry_id": ("positive_evidence_expiries",),
    "identity_id": ("devices", "device_hardware_bindings", "device_mappings"),
    "provider_id": ("tenant_oidc_providers",),
    "external_identity_id": ("user_external_identities",),
}
SESSION_ENTRY_PATHS = ("/api/v1/auth/logout", "/api/v1/auth/rotate-session")
ENUM_PATH_PARAMS = {"kind"}
TOKEN_LIKE = re.compile(r"^[a-z]")


def operations(spec: dict[str, Any]) -> Iterator[tuple[str, str, dict[str, Any]]]:
    for path, item in spec["paths"].items():
        for method, operation in item.items():
            if (
                operation.get("x-mediguard-client", {}).get("browser")
                and path not in SESSION_ENTRY_PATHS
                # Pre-session routes (login, MFA challenge, OIDC start) carry no tenant authority.
                and path not in {public for public, _ in PUBLIC_BROWSER_ROUTES}
            ):
                yield method.upper(), path, operation


def sensor_operations(spec: dict[str, Any]) -> list[tuple[str, str]]:
    """Token-authenticated operations: identity comes only from the bearer credential."""
    return sorted(
        (method.upper(), path)
        for path, item in spec["paths"].items()
        for method, operation in item.items()
        if not path.startswith("/health")
        and path not in PUBLIC_REDIRECT_PATHS
        and not operation.get("x-mediguard-client", {}).get("browser")
    )


def resolve(spec: dict[str, Any], schema: dict[str, Any]) -> dict[str, Any]:
    while "$ref" in schema:
        node: Any = spec
        for part in schema["$ref"].removeprefix("#/").split("/"):
            node = node[part]
        schema = node
    return schema


@dataclass
class Forge:
    spec: dict[str, Any]
    ids: dict[str, list[str]]
    full: bool = False

    def pool(self, name: str) -> list[str]:
        return self.ids.get(name, [])

    def value(self, schema: dict[str, Any], name: str = "", depth: int = 0) -> Any:
        schema = resolve(self.spec, schema)
        if "const" in schema:
            return schema["const"]
        if "enum" in schema:
            return schema["enum"][0]
        for key in ("anyOf", "oneOf"):
            if key in schema:
                options = [o for o in schema[key] if resolve(self.spec, o).get("type") != "null"]
                return self.value(options[0], name, depth)
        if "allOf" in schema:
            return self.value(schema["allOf"][0], name, depth)
        kind = schema.get("type")
        fmt = schema.get("format")
        if kind == "string":
            if fmt == "uuid":
                pool = self.pool(name)
                return pool[0] if pool else str(uuid4())
            if fmt == "date-time":
                return "2026-11-05T12:00:00Z"
            if fmt == "date":
                return "2026-11-05"
            if fmt == "ipvanyaddress" or fmt == "ipv4":
                return "192.0.2.10"
            return self.text(schema, name)
        if kind == "integer":
            return int(max(schema.get("minimum", 1), 1))
        if kind == "number":
            return float(max(schema.get("minimum", 1), 1))
        if kind == "boolean":
            return False
        if kind == "array":
            count = schema.get("minItems", 0)
            return [self.value(schema.get("items", {}), name, depth + 1) for _ in range(count)]
        if kind == "object" or "properties" in schema:
            if depth > 6:
                return {}
            required = schema.get("required", [])
            return {
                key: self.value(prop, key, depth + 1)
                for key, prop in schema.get("properties", {}).items()
                if key in required or (self.full and depth < 2)
            }
        return "synthetic"

    @staticmethod
    def text(schema: dict[str, Any], name: str) -> str:
        pattern = schema.get("pattern")
        low, high = schema.get("minLength", 1), schema.get("maxLength", 64)
        candidates = [
            "synthetic text",
            "synthetic-text",
            "synthetic",
            "a" * max(low, 12),
            "v1." + "a" * 43,
            "192.0.2.10",
            "0" * 64,
        ]
        for candidate in candidates:
            if low <= len(candidate) <= high and (
                pattern is None or re.fullmatch(pattern, candidate)
            ):
                return candidate
        return "a" * max(low, 1)


def harvest(engine: Engine, tenant_id: Any, per_table: int = 3) -> dict[str, list[str]]:
    """Tenant A's real row ids by table, for the path parameters."""
    found: dict[str, list[str]] = {}
    tables = {t for tables in PATH_TABLES.values() for t in tables}
    with engine.connect() as connection:
        for table in sorted(tables):
            if not connection.execute(
                text(
                    "SELECT 1 FROM information_schema.columns "
                    "WHERE table_schema = current_schema() "
                    "AND table_name = :t AND column_name = 'id'"
                ),
                {"t": table},
            ).first():
                found[table] = []
                continue
            rows = connection.execute(
                text(f'SELECT id FROM "{table}" WHERE tenant_id = :t ORDER BY id LIMIT :n'),
                {"t": tenant_id, "n": per_table},
            ).scalars()
            found[table] = [str(row) for row in rows]
    return found


def tenant_tables(engine: Engine) -> list[str]:
    with engine.connect() as connection:
        return list(
            connection.execute(
                text(
                    "SELECT table_name FROM information_schema.columns "
                    "WHERE table_schema = current_schema() AND column_name = 'tenant_id' "
                    "ORDER BY table_name"
                )
            ).scalars()
        )


def tenant_digest(engine: Engine, tenant_id: Any) -> dict[str, tuple[int, str]]:
    """Row count and content digest of every table row owned by one tenant."""
    result: dict[str, tuple[int, str]] = {}
    with engine.connect() as connection:
        for table in [*tenant_tables(engine)]:
            count, digest = connection.execute(
                text(
                    "SELECT count(*), "
                    f"md5(coalesce(string_agg(t::text, ',' ORDER BY t::text), '')) "
                    f'FROM "{table}" t WHERE tenant_id = :t'
                ),
                {"t": tenant_id},
            ).one()
            result[table] = (count, digest)
        tenants = connection.execute(
            text(
                "SELECT count(*), md5(coalesce(string_agg(t::text, ','), '')) "
                "FROM tenants t WHERE id = :t"
            ),
            {"t": tenant_id},
        ).one()
        result["tenants"] = (tenants[0], tenants[1])
    return result


def all_row_ids(engine: Engine, tenant_id: Any) -> set[str]:
    """Every uuid in tenant A's rows' id column, for the response leak check."""
    found: set[str] = set()
    with engine.connect() as connection:
        for table in tenant_tables(engine):
            has_id = connection.execute(
                text(
                    "SELECT 1 FROM information_schema.columns "
                    "WHERE table_schema = current_schema() "
                    "AND table_name = :t AND column_name = 'id' AND data_type = 'uuid'"
                ),
                {"t": table},
            ).first()
            if has_id:
                found.update(
                    str(row)
                    for row in connection.execute(
                        text(f'SELECT id FROM "{table}" WHERE tenant_id = :t'), {"t": tenant_id}
                    ).scalars()
                )
    return found
