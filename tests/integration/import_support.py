"""Shared helpers for synthetic CMMS/NAC/LLDP import tests (F11)."""

from uuid import UUID

from mediguard_api.db import transaction
from sqlalchemy import text

from tests.integration.auth_support import mutation_headers, signin
from tests.integration.identity_support import BOUND_MAC, STATIC_ADDRESS, configure

IMPORTS = "/api/v1/imports"
SUGGESTIONS = "/api/v1/binding-suggestions"
CMMS_HEADER = "asset_tag,model,location_label\n"
NAC_HEADER = "mac,ip,segment,posture\n"
LLDP_HEADER = "asset_tag,neighbor_chassis,neighbor_port\n"


def cmms(*rows: tuple[str, str, str]) -> str:
    return CMMS_HEADER + "".join(",".join(row) + "\n" for row in rows)


def nac(env, mac: str = BOUND_MAC, ip: str = STATIC_ADDRESS, posture: str = "compliant") -> str:
    return NAC_HEADER + f"{mac},{ip},{env.segment['slug']},{posture}\n"


def lldp(*rows: tuple[str, str, str]) -> str:
    return LLDP_HEADER + "".join(",".join(row) + "\n" for row in rows)


def upload(env, kind: str, content: str, fmt: str = "csv"):
    return env.auth.client.post(
        IMPORTS,
        headers=mutation_headers(env.info),
        json={"kind": kind, "format": fmt, "content": content},
    )


def apply(env, batch_id: str):
    return env.auth.client.post(f"{IMPORTS}/{batch_id}/apply", headers=mutation_headers(env.info))


def as_user(env, name: str, tenant: str = "lab-a") -> dict:
    env.info = signin(env.auth, name, tenant=tenant)
    return env.info


def device_attributes(env, device_id: UUID):
    return env.auth.client.get(f"/api/v1/devices/{device_id}/external-attributes")


def device_with_tag(env, tag: str = "ID-1", *, bind: bool = False) -> UUID:
    return configure(env, bind=bind, tag=tag)


def table_count(env, table: str) -> int:
    with transaction(env.auth.engine) as session:
        return session.scalar(
            text(f"SELECT count(*) FROM {table} WHERE tenant_id = :tenant"),
            {"tenant": env.auth.scope.tenant_id},
        )
