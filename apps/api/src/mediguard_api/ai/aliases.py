"""Opaque evidence aliases bound to an authenticated tenant and typed case."""

import json
from collections.abc import Callable
from uuid import UUID

from mediguard_api.auth.proofs import SessionProofs
from mediguard_api.investigations.registry import IncidentKind

TAGS = frozenset(
    {
        "case",
        "alert",
        "event",
        "match",
        "window",
        "episode",
        "source",
        "sensor",
        "segment",
        "device",
        "address",
        "fixture",
        "mapping",
        "mapping_revision",
        "baseline",
        "baseline_revision",
        "heartbeat",
    }
)


def scoped_aliases(
    proofs: SessionProofs, tenant_id: UUID, case_kind: IncidentKind, case_id: UUID
) -> Callable[[str, UUID | str], str]:
    if (
        not isinstance(tenant_id, UUID)
        or not isinstance(case_id, UUID)
        or case_kind not in {"network", "sensor", "manual", "signal"}
    ):
        raise ValueError("Invalid evidence scope")

    def reference(tag: str, identity: UUID | str) -> str:
        if tag not in TAGS:
            raise ValueError("Unknown evidence reference type")
        if tag in {"case", "alert", "address", "fixture"}:
            if not isinstance(identity, str) or not 1 <= len(identity) <= 128:
                raise ValueError("Invalid textual evidence identity")
        elif not isinstance(identity, UUID):
            raise ValueError("Invalid record evidence identity")
        if tag == "case" and identity != f"{case_kind}:{case_id}":
            raise ValueError("Foreign evidence case")
        if tag == "alert" and (
            not isinstance(identity, str)
            or not identity.startswith(("network:", "sensor:", "signal:"))
        ):
            raise ValueError("Alert kind is required")
        content = json.dumps(
            [str(tenant_id), case_kind, str(case_id), tag, str(identity)],
            ensure_ascii=False,
            separators=(",", ":"),
            allow_nan=False,
        ).encode("utf-8")
        return tag + ":" + proofs.evidence_reference(content)

    return reference
