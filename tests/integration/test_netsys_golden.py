"""NET and SYS behavior must stay byte-identical across the signal-alert migration (ADR-0060).

The golden file was recorded on schema 0043, before any signal table existed. The test crawls the
unified alert and incident reads, evidence, failure snapshots, members, the minimized evidence
bundle, the deterministic assistance draft, the incident CSV and the dashboard totals for real NET
and SYS records and compares them with that recording after replacing random identifiers by their
order of first appearance. Re-record only with `MG_RECORD_GOLDEN=1` and an explanation in the ADR.
"""

import json
import os
import re
from pathlib import Path
from uuid import NAMESPACE_URL, uuid4, uuid5

import pytest
from mediguard_api.db import Base
from sqlalchemy import event

from tests.integration.auth_support import mutation_headers, signin
from tests.integration.test_investigation_reads import ALERTS, INCIDENTS, fetch
from tests.integration.test_investigation_workflow import create, write

pytestmark = pytest.mark.postgres


@pytest.fixture(autouse=True)
def deterministic_defaults():
    """Give default-generated primary keys a stable order so tied records compare exactly."""
    counter = iter(range(1, 10**7))

    def assign(mapper, connection, target):
        if "id" in mapper.columns and getattr(target, "id", 1) is None:
            target.id = uuid5(NAMESPACE_URL, f"mediguard-golden-{next(counter)}")

    event.listen(Base, "before_insert", assign, propagate=True)
    try:
        yield
    finally:
        event.remove(Base, "before_insert", assign)


GOLDEN = Path(__file__).parent / "golden" / "netsys_0043.json"
UUID_RE = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
REF_RE = re.compile(
    r"^(case|alert|event|match|window|episode|source|sensor|segment|device|address|fixture|"
    r"mapping|mapping_revision|baseline|baseline_revision|heartbeat):[a-f0-9]{64}$"
)
INLINE_REF_RE = re.compile(
    r"(case|alert|event|match|window|episode|source|sensor|segment|device|address|fixture|"
    r"mapping|mapping_revision|baseline|baseline_revision|heartbeat):[a-f0-9]{64}"
)
OPAQUE_KEYS = {"facts_sha256", "content_sha256", "next_cursor", "prepared_at", "export_id"}
# Fields added by the signal family. They must be absent or zero for a NET/SYS-only workspace.
SIGNAL_TOTALS = ("signal",)


class Normalizer:
    def __init__(self) -> None:
        self.names: dict[str, str] = {}

    def name(self, value: str, prefix: str) -> str:
        return self.names.setdefault(value, f"{prefix}{len(self.names) + 1}")

    def text(self, value: str) -> str:
        value = INLINE_REF_RE.sub(
            lambda match: match.group(1) + ":" + self.name(match.group(0), "R"), value
        )
        return UUID_RE.sub(lambda match: self.name(match.group(0), "U"), value)

    def mask(self, value: object, key: str | None = None) -> object:
        if isinstance(value, dict):
            return {name: self.mask(item, name) for name, item in value.items()}
        if isinstance(value, list):
            return [self.mask(item, key) for item in value]
        if isinstance(value, str):
            if key in OPAQUE_KEYS or REF_RE.match(value):
                return "?"
            return UUID_RE.sub(lambda match: self.names.get(match.group(0), "?"), value)
        return value

    def walk(self, value: object, key: str | None = None) -> object:
        if isinstance(value, dict):
            return {name: self.walk(item, name) for name, item in value.items()}
        if isinstance(value, list):
            # Equal-time records are ordered by random identifiers; compare them by content.
            if all(isinstance(item, dict) for item in value):
                value = sorted(value, key=lambda item: json.dumps(self.mask(item), sort_keys=True))
            return [self.walk(item, key) for item in value]
        if isinstance(value, str):
            if key in OPAQUE_KEYS:
                return "<opaque>" if value else value
            if key in {"draft", "summary"} and chr(10) in value:
                # The draft joins per-alert text in an order tied to random identifiers.
                masked = (INLINE_REF_RE.sub("?", line) for line in value.splitlines())
                return chr(10).join(sorted(masked))
            if REF_RE.match(value):
                prefix = value.split(":", 1)[0]
                return f"{prefix}:" + self.name(value, "R")
            return self.text(value)
        return value


def without_signal_totals(summary: dict[str, object]) -> dict[str, object]:
    result = json.loads(json.dumps(summary))
    for group in ("alerts", "incidents"):
        for name in SIGNAL_TOTALS:
            assert result[group].pop(name, "0") == "0"
    return result


def crawl(env, info) -> dict[str, object]:
    client = env.auth.client
    normal = Normalizer()
    captured: dict[str, object] = {}

    def record(label: str, value: object) -> None:
        captured[label] = normal.walk(value)

    alerts = fetch(client, ALERTS)
    incidents = fetch(client, INCIDENTS)
    for item in alerts["items"]:
        normal.names[item["id"]] = f"alert-{item['kind']}-{item['rule_id']}"
    for item in incidents["items"]:
        normal.names[item["id"]] = f"incident-{item['kind']}-{item['title'][:12]}"
    # Order by recorded facts, not random identifiers, so equal-time ties compare stably.
    alerts["items"].sort(key=lambda item: (item["created_at"], item["kind"], item["rule_id"]))
    incidents["items"].sort(key=lambda item: (item["created_at"], item["kind"], item["title"]))
    record("alerts", alerts)
    record("incidents", incidents)
    for item in alerts["items"]:
        base = ALERTS + "/" + item["id"]
        query = "?kind=" + item["kind"]
        for suffix in ("", "/evidence", "/failure-snapshots", "/incidents"):
            response = client.get(base + suffix + query)
            record(
                f"alert:{item['kind']}:{item['rule_id']}:{suffix}",
                [response.status_code, response.json()],
            )
    for item in incidents["items"]:
        base = INCIDENTS + "/" + item["id"]
        query = "?kind=" + item["kind"]
        for suffix in ("", "/alerts", "/evidence-bundle"):
            response = client.get(base + suffix + query)
            record(
                f"incident:{item['kind']}:{item['title']}:{suffix}",
                [response.status_code, response.json()],
            )
        assisted = client.post(
            base + "/assistance", params={"kind": item["kind"]}, headers=mutation_headers(info)
        )
        record(
            f"assistance:{item['kind']}:{item['title']}", [assisted.status_code, assisted.json()]
        )
    requested = [{"kind": row["kind"], "id": row["id"]} for row in incidents["items"]]
    exported = client.post(
        "/api/v1/exports",
        json={"resource": "incidents", "records": requested},
        headers=mutation_headers(info),
    )
    assert exported.status_code == 200, exported.text
    csv_text = exported.json()["csv_content"]
    # Sort data rows by their recorded facts so equal-time ties compare stably.
    lines = csv_text.split("\r\n")
    captured["csv"] = normal.text("\r\n".join([lines[0], *sorted(lines[1:])]))
    summary = client.get("/api/v1/dashboard/summary")
    assert summary.status_code == 200
    record("summary", without_signal_totals(summary.json()))
    return captured


def attach_all(env, info) -> None:
    manual = create(env, info)
    for version, item in enumerate(fetch(env.auth.client, ALERTS)["items"], start=1):
        response = write(
            env,
            info,
            INCIDENTS + "/" + manual["incident_id"] + "/alerts",
            {
                "operation_id": str(uuid4()),
                "expected_version": version,
                "rationale": "Attach reviewed synthetic metadata for the golden comparison.",
                "alert_kind": item["kind"],
                "alert_id": item["id"],
            },
            kind="manual",
        )
        assert response.status_code == 200, response.text


def differences(left: object, right: object, path: str = "") -> list[str]:
    if isinstance(left, dict) and isinstance(right, dict):
        found = [f"{path}/{key}: only on one side" for key in left.keys() ^ right.keys()]
        for key in left.keys() & right.keys():
            found.extend(differences(left[key], right[key], f"{path}/{key}"))
        return found
    if isinstance(left, list) and isinstance(right, list) and len(left) == len(right):
        return [
            line
            for index, (a, b) in enumerate(zip(left, right, strict=True))
            for line in differences(a, b, f"{path}[{index}]")
        ]
    if left == right:
        return []
    if isinstance(left, str) and isinstance(right, str):
        import difflib

        delta = "|".join(difflib.unified_diff(right.splitlines(), left.splitlines(), lineterm=""))
        return [f"{path}: {delta[:2500]}"]
    return [f"{path}: {str(left)[:100]} != {str(right)[:100]}"]


def check(name: str, observed: dict[str, object]) -> None:
    stored = json.loads(GOLDEN.read_text()) if GOLDEN.exists() else {}
    if os.environ.get("MG_RECORD_GOLDEN") == "1":
        stored[name] = observed
        GOLDEN.parent.mkdir(exist_ok=True)
        GOLDEN.write_text(json.dumps(stored, indent=1, sort_keys=True) + "\n")
        return
    assert name in stored, "golden recording is missing"
    current = json.loads(json.dumps(observed, sort_keys=True))
    found = differences(current, stored[name])
    assert not found, found[:3]


def test_net_peer_and_sys_gap_reads_are_byte_identical_to_the_0043_recording(sensor_env):
    from tests.integration.test_investigation_reads import prepare

    env = sensor_env
    prepare(env)
    info = signin(env.auth)
    attach_all(env, info)
    check("peer_and_gap", crawl(env, info))


def test_net003_snapshots_and_sys_gap_reads_are_byte_identical_to_the_0043_recording(sensor_env):
    from datetime import timedelta

    from tests.integration.test_failure_windows import accept, drain, prepare, records
    from tests.integration.test_sensor_gaps import drain as gap_drain

    env = sensor_env
    source = prepare(env)
    accept(env, source, records("failures"))
    drain(env)
    env.auth.clock.now += timedelta(seconds=181)
    gap_drain(env)
    info = signin(env.auth)
    attach_all(env, info)
    check("failure_windows_and_gap", crawl(env, info))


PINNED_COMPONENTS = (
    "NetworkAlertView",
    "SensorAlertView",
    "NetworkIncidentView",
    "SensorIncidentView",
    "NetworkEvidence",
    "SensorEvidence",
    "EvidenceFact",
    "SensorEpisodeView",
    "FailureSnapshotView",
    "ConnectionVolume",
)


def component_digests() -> dict[str, str]:
    import hashlib

    from scripts import export_openapi

    components = json.loads(export_openapi.schema_bytes())["components"]["schemas"]
    return {
        name: hashlib.sha256(
            json.dumps(components[name], sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest()
        for name in PINNED_COMPONENTS
    }


def test_net_and_sys_openapi_components_are_unchanged_by_the_signal_family():
    observed = component_digests()
    stored = json.loads(GOLDEN.read_text()) if GOLDEN.exists() else {}
    if os.environ.get("MG_RECORD_GOLDEN") == "1":
        stored["_pinned_components"] = observed
        GOLDEN.write_text(json.dumps(stored, indent=1, sort_keys=True) + "\n")
        return
    assert stored["_pinned_components"] == observed
