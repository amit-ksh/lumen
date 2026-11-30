"""Demo scenario seed for the local lab (`mg.py seed-demo-scenario`).

Populates the screens the original seed leaves empty so a product video can be recorded. Local
lab only and synthetic only: it refuses any configuration that is not the development lab, uses
the real API, the real forwarder and the real detection worker wherever the product allows it,
and never resets, rewrites or deletes anything. Every step first reads the current state and
writes only what is missing, so a second run changes nothing and operator edits survive.

The baseline and binding APIs refuse back-dated starts, so the DNS and
identity fixtures cannot keep their November source times; for those two fixtures only the
`ts` field is re-based (and compressed) to just after the configuration was approved, and every
other field is the reviewed row verbatim. The NET fixtures keep their reviewed source times.
The volume fixture adds events. For NET-004, use `seed-qnx-lab` and a fresh `qnx-demo --mode burst`
window after the volume limit is published.
"""

import argparse
import json
import math
import os
import subprocess
import sys
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import NAMESPACE_URL, uuid4, uuid5

import httpx

ROOT = Path(__file__).resolve().parents[1]
NAMESPACE = uuid5(NAMESPACE_URL, "https://lumen.invalid/demo-scenario/v1")
SCENARIO_NOTICE = "Synthetic lab data only. Alerts are investigative signals, not findings."

TENANT = "synthetic-lab"
SEGMENT_SLUG = "lab-segment-a"
SENSOR_SLUG = "fixture-sensor-01"
PM_TAG, PUMP_TAG, HUB_TAG = "DEV-PM-01", "DEV-IP-01", "DEV-HUB-01"
HUB_ADDRESS = "192.0.2.21"
HUB_MAC = "02:00:5e:10:00:01"
NAC_MAC = "02:00:5e:d0:00:12"
APPROVED_SUFFIX = "corp.example.test"
NET_FIXTURES = (
    "metadata-v1-normal",
    "metadata-v1-new-peer",
    "metadata-v1-failures",
    "metadata-v1-volume",
)
INVESTIGATION_TITLE = "Demo: DNS name outside the approved suffix (synthetic)"
EXPECTED_RULES = ("NET-001", "NET-002", "NET-003", "SYS-001", "DNS-001", "ID-001", "ID-002")
SECOND_TENANT_SLUG = "demo-isolation-b"
SECOND_TENANT_NAME = "Synthetic Isolation Lab B"
WAIT_FOR_WORKER_SECONDS = 90
GAP_RULE = "SYS-001"


def rules_to_expect(without_sensor_gap: bool) -> tuple[str, ...]:
    """SYS-001 needs a heartbeat gap above 180 s; a running heartbeat loop leaves nothing to say."""
    return tuple(rule for rule in EXPECTED_RULES if not (without_sensor_gap and rule == GAP_RULE))


class ScenarioError(Exception):
    """A step failed; the code is fixed text, never a response body or a secret."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


@dataclass(frozen=True)
class StepResult:
    name: str
    status: str  # done | unchanged | skipped | refused
    detail: str = ""


@dataclass
class Effects:
    """Side effects outside the HTTP API; injected so tests can run without subprocesses."""

    forward_net: Callable[[str], str]
    drain_worker: Callable[[], None]
    onboard_tenant: Callable[[str, str], str]
    anchor: Callable[[], tuple[str, str]]
    sleep: Callable[[float], None] = time.sleep
    now: Callable[[], float] = time.time


@dataclass
class SecondTenant:
    slug: str
    name: str
    credentials: Callable[[], tuple[str, str] | None]


@dataclass
class Context:
    origin: str  # the browser origin the API expects on mutations
    tenant: str
    passwords: Mapping[str, str] = field(repr=False)
    sensor_token: str = field(repr=False)
    make_client: Callable[[], httpx.Client] = field(repr=False, default=httpx.Client)
    effects: Effects | None = None
    second: SecondTenant | None = None
    segment_slug: str = SEGMENT_SLUG
    sensor_slug: str = SENSOR_SLUG
    expected_rules: tuple[str, ...] = EXPECTED_RULES


class Api:
    """One signed-in session. Reads and writes raise ScenarioError with fixed codes."""

    def __init__(self, client: httpx.Client, origin: str) -> None:
        self.client = client
        self.origin = origin
        self.csrf = ""
        self.user: dict[str, Any] = {}

    def login(self, tenant: str, username: str, password: str) -> None:
        response = self.client.post(
            "/api/v1/auth/login",
            headers={"Origin": self.origin},
            json={"tenant_slug": tenant, "username": username, "password": password},
        )
        if response.status_code != 200:
            raise ScenarioError(f"login_failed_{username}")
        body = response.json()
        if "csrf_token" not in body:
            raise ScenarioError("second_step_required")
        self.csrf = str(body["csrf_token"])
        self.user = dict(body["user"])

    def _call(self, method: str, path: str, **kwargs: Any) -> httpx.Response:
        headers = {"Origin": self.origin, "X-CSRF-Token": self.csrf}
        for attempt in range(3):
            response = self.client.request(method, path, headers=headers, **kwargs)
            if response.status_code != 429 or attempt == 2:
                return response
            wait = min(65, max(1, int(response.headers.get("Retry-After", "5"))))
            time.sleep(wait)
        return response  # pragma: no cover

    def get(self, path: str, **params: Any) -> Any:
        response = self._call("GET", path, params=params or None)
        if response.status_code != 200:
            raise ScenarioError(f"read_failed_{response.status_code}")
        return response.json()

    def get_status(self, path: str) -> int:
        return self._call("GET", path).status_code

    def write(self, method: str, path: str, body: Any, *, params: Any = None) -> Any:
        response = self._call(method, path, json=body, params=params)
        if response.status_code >= 300:
            code = "write_failed"
            try:
                code = str(response.json()["error"]["code"])
            except (ValueError, KeyError, TypeError):
                pass
            raise ScenarioError(f"{code}_{response.status_code}")
        return response.json()

    def items(self, path: str, **params: Any) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        after: Any = None
        for _ in range(20):
            page = self.get(path, **params, **({"after": after} if after else {}))
            out.extend(page["items"])
            after = page.get("next_cursor")
            if not after:
                return out
        raise ScenarioError("too_many_pages")


def _op(*parts: str) -> str:
    return str(uuid5(NAMESPACE, ":".join(parts)))


def refuse_non_lab(settings: Any, api_port: int) -> None:
    """Fail closed before any request: only the development lab on loopback is accepted."""
    from lumen_api.tenancy.operator import OperatorError, validate_lab

    try:
        validate_lab(settings)
    except OperatorError:
        raise ScenarioError("lab_configuration_required") from None
    origin = getattr(settings, "web_origin", "")
    if (
        not getattr(settings, "demo_mode", False)
        or not 1024 <= api_port <= 65535
        or not str(origin).startswith(("http://127.0.0.1:", "http://localhost:"))
    ):
        raise ScenarioError("lab_configuration_required")


# ------------------------------------------------------------------ lookups


def _by(items: list[dict[str, Any]], key: str, value: str) -> dict[str, Any]:
    found = next((item for item in items if item.get(key) == value), None)
    if found is None:
        raise ScenarioError(f"missing_{value}")
    return found


@dataclass
class Lab:
    segment_id: str
    sensor_id: str
    pm: dict[str, Any]
    pump: dict[str, Any]


def locate(admin: Api, ctx: Context) -> Lab:
    segment = _by(admin.items("/api/v1/capture-segments"), "slug", ctx.segment_slug)
    sensor = _by(admin.items("/api/v1/sensors"), "slug", ctx.sensor_slug)
    devices = admin.items("/api/v1/devices")
    return Lab(
        segment["id"],
        sensor["id"],
        _by(devices, "asset_tag", PM_TAG),
        _by(devices, "asset_tag", PUMP_TAG),
    )


def sensor_health(admin: Api, sensor_id: str) -> str:
    sensor = _by(admin.items("/api/v1/sensors"), "id", sensor_id)
    return str(sensor["health"]["state"])


# ------------------------------------------------------------------ steps


def step_heartbeat(admin: Api, ctx: Context, lab: Lab) -> StepResult:
    """A recent heartbeat keeps the Overview honest; skipped while contact is already recent."""
    if sensor_health(admin, lab.sensor_id) == "recent":
        return StepResult("heartbeat", "unchanged", "contact already recent")
    with ctx.make_client() as machine:
        response = machine.post(
            "/api/v1/sensor/heartbeat",
            headers={"Authorization": "Bearer " + ctx.sensor_token},
            json={"heartbeat_id": str(uuid4())},
        )
    if response.status_code != 200:
        raise ScenarioError(f"heartbeat_failed_{response.status_code}")
    return StepResult("heartbeat", "done", "one synthetic heartbeat")


def _retained_events(admin: Api) -> int:
    return int(admin.get("/api/v1/dashboard/summary")["events"]["retained"])


def step_net(admin: Api, ctx: Context) -> StepResult:
    assert ctx.effects is not None
    before = _retained_events(admin)
    outcomes = [
        f"{item.removeprefix('metadata-v1-')}:{ctx.effects.forward_net(item)}"
        for item in NET_FIXTURES
    ]
    ctx.effects.drain_worker()
    added = _retained_events(admin) - before
    status = "done" if added else "unchanged"
    return StepResult("net fixtures", status, f"{', '.join(outcomes)}; {added} new event(s)")


def _current_baseline(admin: Api, device_id: str, segment_id: str) -> dict[str, Any]:
    return dict(admin.get(f"/api/v1/devices/{device_id}/baseline", capture_segment_id=segment_id))


def _revision_with_suffix(admin: Api, device_id: str, segment_id: str) -> dict[str, Any] | None:
    """The earliest revision that approves the suffix, wherever it sits in the history."""
    path = f"/api/v1/devices/{device_id}/baseline/revisions"
    revisions: list[dict[str, Any]] = []
    after: Any = None
    for _ in range(20):
        page = admin.get(
            path, capture_segment_id=segment_id, **({"after_version": after} if after else {})
        )
        revisions.extend(page["items"])
        after = page.get("next_version")
        if not after:
            break
    for revision in sorted(revisions, key=lambda item: item["version"]):
        detail = admin.get(
            f"/api/v1/baselines/{revision['baseline_id']}/revisions/{revision['id']}"
        )
        if any(item["suffix"] == APPROVED_SUFFIX for item in detail["approved_domains"]):
            return dict(detail)
    return None


def _publish_domain_baseline(admin: Api, lab: Lab) -> tuple[dict[str, Any], bool]:
    """Approve the fictional suffix once; an existing approval is never redone."""
    existing = _revision_with_suffix(admin, lab.pm["id"], lab.segment_id)
    if existing is not None:
        return existing, False
    current = _current_baseline(admin, lab.pm["id"], lab.segment_id)
    selected = current["selected"]
    domains = [item["suffix"] for item in selected["approved_domains"]] if selected else []
    services = []
    for s in (selected or {}).get("services", []):
        item = {
            k: s[k]
            for k in ("peer_address", "transport", "port", "service")
            if s.get(k) is not None
        }
        services.append(item)
    body: dict[str, Any] = {
        "expected_version": current["published_version"],
        "rationale": "Synthetic demo: approve one fictional corporate domain suffix",
        "peers": [
            {"address": p["address"], **({"label": p["label"]} if p.get("label") else {})}
            for p in (selected or {}).get("peers", [])
        ],
        "services": services,
        "approved_domains": sorted({*domains, APPROVED_SUFFIX}),
    }
    admin.write(
        "POST",
        f"/api/v1/devices/{lab.pm['id']}/baseline/revisions",
        body,
        params={"capture_segment_id": lab.segment_id},
    )
    published = _revision_with_suffix(admin, lab.pm["id"], lab.segment_id)
    if published is None:
        raise ScenarioError("baseline_publish_unverified")
    return published, True


def _epoch(value: str) -> float:
    return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(UTC).timestamp()


def _rebase(raw: str, ts: int) -> str:
    record = json.loads(raw)
    record["ts"] = ts
    return json.dumps(record, separators=(",", ":"))


def _send(
    admin: Api, ctx: Context, path: str, batch: str, rows: list[dict[str, str]]
) -> dict[str, Any]:
    with ctx.make_client() as machine:
        response = machine.post(
            path,
            headers={"Authorization": "Bearer " + ctx.sensor_token},
            json={"batch_id": _op("batch", batch), "records": rows},
        )
    if response.status_code != 200:
        code = "ingest_refused"
        try:
            code = str(response.json()["error"]["code"])
        except (ValueError, KeyError, TypeError):
            pass
        raise ScenarioError(f"{code}_{response.status_code}")
    return dict(response.json())


def _alerts(api: Api, **params: Any) -> list[dict[str, Any]]:
    return api.items("/api/v1/alerts", limit=100, **params)


def _opt_in(admin: Api, family: str, sensor_id: str) -> bool:
    """Enable the off-by-default switch and this sensor's opt-in; True when anything changed."""
    changed = False
    settings = admin.get(f"/api/v1/{family}/settings")
    if not settings["enabled"]:
        admin.write(
            "PATCH",
            f"/api/v1/{family}/settings",
            {"workspace_version": settings["workspace_version"], "enabled": True},
        )
        changed = True
        settings = admin.get(f"/api/v1/{family}/settings")
    entry = _by(settings["sensors"], "sensor_id", sensor_id)
    if not entry["opted_in"]:
        admin.write(
            "PATCH",
            f"/api/v1/{family}/sensors/{sensor_id}",
            {"version": entry["version"], "opted_in": True},
        )
        changed = True
    return changed


def step_dns(admin: Api, ctx: Context, lab: Lab) -> tuple[StepResult, int]:
    """Returns the result and the epoch second by which the fixture clock must have passed."""
    changed = _opt_in(admin, "dns", lab.sensor_id)
    revision, published = _publish_domain_baseline(admin, lab)
    changed = changed or published
    base = math.floor(_epoch(revision["effective_from"])) + 1
    return StepResult(
        "dns enrichment", "done" if changed else "unchanged", "approved suffix published"
    ), base


def send_dns(admin: Api, ctx: Context, base: int) -> StepResult:
    from lumen_contracts.dns_catalog import reviewed_dns_input

    accepted = duplicate = 0
    offset = 0
    for fixture in ("dns-v1-positive", "dns-v1-near-misses"):
        _, rows = reviewed_dns_input(fixture)
        records = []
        for key, raw, _parsed in rows:
            records.append(
                {"stable_record_key": key + "-demo1", "zeek_json": _rebase(raw, base + offset)}
            )
            offset += 2
        receipt = _send(admin, ctx, "/api/v1/ingest/zeek/dns", fixture, records)
        accepted += receipt["accepted_count"]
        duplicate += receipt["duplicate_count"]
    return StepResult(
        "dns fixtures",
        "done" if accepted else "unchanged",
        f"accepted {accepted}, duplicate {duplicate}",
    )


def step_identity(admin: Api, ctx: Context, lab: Lab) -> tuple[StepResult, int]:
    changed = _opt_in(admin, "identity", lab.sensor_id)
    devices = admin.items("/api/v1/devices")
    hub = next((item for item in devices if item["asset_tag"] == HUB_TAG), None)
    if hub is None:
        hub = admin.write(
            "POST",
            "/api/v1/devices",
            {
                "asset_tag": HUB_TAG,
                "name": "Telemetry Hub Demo",
                "profile": "other",
                "description": "Fictional passive identity demo device; no clinical simulation",
            },
        )
        changed = True
    resolution = admin.get(
        "/api/v1/identity/resolution",
        capture_segment_id=lab.segment_id,
        address=HUB_ADDRESS,
        at=datetime.now(UTC).isoformat().replace("+00:00", "Z"),
    )
    if resolution.get("device_id") != hub["id"]:
        admin.write(
            "POST",
            "/api/v1/device-mappings",
            {
                "device_id": hub["id"],
                "capture_segment_id": lab.segment_id,
                "address": HUB_ADDRESS,
                "identity_confidence": "high",
                "rationale": "Synthetic demo: static address for the passive identity scenario",
            },
        )
        changed = True
    bindings = [b for b in admin.items("/api/v1/device-bindings") if b["device_id"] == hub["id"]]
    binding = next((b for b in bindings if b["mac"] == HUB_MAC), None)
    if binding is None:
        binding = admin.write(
            "POST",
            "/api/v1/device-bindings",
            {
                "device_id": hub["id"],
                "capture_segment_id": lab.segment_id,
                "mac": HUB_MAC,
                "rationale": "Synthetic demo: administrator-approved hardware binding",
            },
        )
        changed = True
    history = admin.get(f"/api/v1/device-bindings/{binding['id']}/revisions")["items"]
    base = math.floor(_epoch(min(item["effective_from"] for item in history))) + 1
    return StepResult(
        "passive identity", "done" if changed else "unchanged", "opt-in, one binding"
    ), base


def send_identity(admin: Api, ctx: Context, base: int) -> StepResult:
    from lumen_contracts.identity_catalog import reviewed_identity_input

    _, rows = reviewed_identity_input("identity-v1-positive")
    records = [
        {"stable_record_key": key + "-demo1", "zeek_json": _rebase(raw, base + index * 2)}
        for index, (key, raw, _parsed) in enumerate(rows)
    ]
    receipt = _send(admin, ctx, "/api/v1/ingest/zeek/identity", "identity-v1-positive", records)
    return StepResult(
        "identity fixtures",
        "done" if receipt["accepted_count"] else "unchanged",
        f"accepted {receipt['accepted_count']}, duplicate {receipt['duplicate_count']}",
    )


def wait_for_clock(ctx: Context, newest_ts: int) -> None:
    assert ctx.effects is not None
    remaining = newest_ts + 1 - ctx.effects.now()
    if remaining > 0:
        ctx.effects.sleep(remaining)


def step_imports(admin: Api, ctx: Context) -> StepResult:
    cmms = (
        "asset_tag,model,location_label\n"
        f"{PM_TAG},Demo Monitor M1,Lab bay 1\n"
        f"{PUMP_TAG},Demo Pump P2,Lab bay 2\n"
    )
    nac = f"mac,ip,segment,posture\n{NAC_MAC},192.0.2.12,{ctx.segment_slug},compliant\n"
    changed = False
    for kind, content in (("cmms_assets", cmms), ("nac_endpoints", nac)):
        preview = admin.write(
            "POST", "/api/v1/imports", {"kind": kind, "format": "csv", "content": content}
        )
        if preview["status"] != "applied":
            admin.write("POST", f"/api/v1/imports/{preview['id']}/apply", None)
            changed = True
    suggestions = admin.items("/api/v1/binding-suggestions")
    pending = sum(1 for item in suggestions if item["status"] == "pending")
    return StepResult(
        "cmms/nac import", "done" if changed else "unchanged", f"{pending} pending suggestion(s)"
    )


def step_investigation(analyst: Api, admin: Api) -> StepResult:
    dns_alerts = _alerts(analyst, kind="signal", rule_id="DNS-001")
    if not dns_alerts:
        raise ScenarioError("no_dns_alert_to_investigate")
    alert_id = dns_alerts[0]["id"]
    existing = [
        i
        for i in analyst.items("/api/v1/incidents", kind="manual", limit=50)
        if i["title"] == INVESTIGATION_TITLE
    ]
    changed = False
    if existing:
        incident = existing[0]
    else:
        receipt = analyst.write(
            "POST",
            "/api/v1/incidents",
            {
                "operation_id": _op("incident", "create"),
                "title": INVESTIGATION_TITLE,
                "summary": "Synthetic demo case: review a DNS-001 signal and its evidence.",
            },
        )
        incident = {"id": receipt["incident_id"]}
        changed = True
    path = f"/api/v1/incidents/{incident['id']}"
    kind = {"kind": "manual"}

    def version() -> int:
        return int(analyst.get(path, **kind)["version"])

    attached = {a["id"] for a in analyst.items(path + "/alerts", **kind)}
    if alert_id not in attached:
        analyst.write(
            "POST",
            path + "/alerts",
            {
                "operation_id": _op("incident", "attach", alert_id),
                "expected_version": version(),
                "rationale": "Synthetic demo: attach the DNS-001 signal as evidence for review",
                "alert_kind": "signal",
                "alert_id": alert_id,
            },
            params=kind,
        )
        changed = True
    bodies = {n["body"] for n in analyst.items(path + "/notes", **kind)}
    notes = (
        "Synthetic note 1: opened from the DNS-001 signal; the name is not an approved suffix.",
        "Synthetic note 2: checked the original evidence. A signal to review, not a finding.",
    )
    for index, text in enumerate(notes, start=1):
        if text not in bodies:
            analyst.write(
                "POST",
                path + "/notes",
                {
                    "operation_id": _op("incident", "note", str(index)),
                    "expected_version": version(),
                    "body": text,
                    "body_format": "plain_text",
                },
                params=kind,
            )
            changed = True
    view = analyst.get(path, **kind)
    if view["assigned_user_id"] != analyst.user["id"]:
        analyst.write(
            "PATCH",
            path + "/assignment",
            {
                "operation_id": _op("incident", "assign"),
                "expected_version": view["version"],
                "rationale": "Synthetic demo: assign to the analyst on shift",
                "assigned_user_id": analyst.user["id"],
            },
            params=kind,
        )
        changed = True
    view = analyst.get(path, **kind)
    if view["status"] == "open":
        analyst.write(
            "PATCH",
            path + "/status",
            {
                "operation_id": _op("incident", "status"),
                "expected_version": view["version"],
                "rationale": "Synthetic demo: evidence review has started",
                "status": "under_review",
            },
            params=kind,
        )
        changed = True
    return StepResult(
        "investigation", "done" if changed else "unchanged", "notes, assignment, under review"
    )


def step_anchor(ctx: Context) -> StepResult:
    assert ctx.effects is not None
    status, detail = ctx.effects.anchor()
    return StepResult("audit anchor", status, detail)


def step_second_tenant(ctx: Context, admin: Api) -> StepResult:
    assert ctx.effects is not None
    if ctx.second is None:
        return StepResult("second tenant", "skipped", "not requested")
    outcome = ctx.effects.onboard_tenant(ctx.second.slug, ctx.second.name)
    credentials = ctx.second.credentials()
    if credentials is None:
        return StepResult(
            "second tenant", "skipped", f"onboard {outcome}; no credential bundle readable"
        )
    username, password = credentials
    other = Api(ctx.make_client(), ctx.origin)
    other.login(ctx.second.slug, username, password)
    seen = {
        "alerts": len(other.items("/api/v1/alerts", limit=100)),
        "devices": len(other.items("/api/v1/devices")),
        "incidents": len(other.items("/api/v1/incidents", kind="manual", limit=50)),
    }
    mine = admin.items("/api/v1/alerts", limit=1)
    foreign_status = (
        other.get_status(f"/api/v1/alerts/{mine[0]['id']}?kind={mine[0]['kind']}") if mine else 404
    )
    if any(seen.values()) or foreign_status not in (403, 404):
        raise ScenarioError("isolation_check_failed")
    status = "unchanged" if outcome == "already_onboarded" else "done"
    return StepResult("second tenant", status, f"{outcome}; sees 0 of the first tenant's records")


def wait_for_expected_alerts(admin: Api, ctx: Context) -> list[str]:
    assert ctx.effects is not None
    deadline = ctx.effects.now() + WAIT_FOR_WORKER_SECONDS
    while True:
        found = {a["rule_id"] for a in _alerts(admin)}
        missing = [rule for rule in ctx.expected_rules if rule not in found]
        if not missing or ctx.effects.now() >= deadline:
            return missing
        ctx.effects.sleep(3)


def run_scenario(ctx: Context) -> tuple[list[StepResult], list[str]]:
    """Run every step in order. Returns the results and the expected alert rules still missing."""
    assert ctx.effects is not None
    admin = Api(ctx.make_client(), ctx.origin)
    admin.login(ctx.tenant, "admin", ctx.passwords["admin"])
    analyst = Api(ctx.make_client(), ctx.origin)
    analyst.login(ctx.tenant, "analyst", ctx.passwords["analyst"])
    lab = locate(admin, ctx)
    results = [step_heartbeat(admin, ctx, lab), step_net(admin, ctx)]
    dns_result, dns_base = step_dns(admin, ctx, lab)
    identity_result, identity_base = step_identity(admin, ctx, lab)
    wait_for_clock(ctx, max(dns_base + 14, identity_base + 8))
    results += [
        dns_result,
        send_dns(admin, ctx, dns_base),
        identity_result,
        send_identity(admin, ctx, identity_base),
    ]
    ctx.effects.drain_worker()
    missing = wait_for_expected_alerts(admin, ctx)
    results.append(step_imports(admin, ctx))
    results.append(step_investigation(analyst, admin))
    results.append(step_second_tenant(ctx, admin))
    results.append(step_anchor(ctx))
    return results, missing


# ------------------------------------------------------------------ command line


def _run(command: list[str], *, timeout: int = 240) -> subprocess.CompletedProcess[str]:
    return subprocess.run(  # noqa: S603
        command, cwd=ROOT, check=False, capture_output=True, text=True, timeout=timeout
    )


def real_effects(api_port: int, anchor_endpoint: str | None) -> Effects:
    def forward_net(fixture: str) -> str:
        result = _run(
            [
                sys.executable,
                "-m",
                "lumen_forwarder",
                "--fixture",
                fixture,
                "--api-port",
                str(api_port),
            ]
        )
        return (
            "complete"
            if result.returncode == 0 and '"complete"' in result.stdout
            else f"exit{result.returncode}"
        )

    def drain_worker() -> None:
        _run([sys.executable, "-m", "lumen_api.detection"])

    def onboard(slug: str, name: str) -> str:
        result = _run(
            [
                sys.executable,
                "-m",
                "lumen_api.tenancy",
                "onboard",
                "--slug",
                slug,
                "--name",
                name,
            ]
        )
        text = result.stdout + result.stderr
        for code in ("already_onboarded", "created"):
            if code in text:
                return code
        raise ScenarioError("tenant_onboard_failed")

    def anchor() -> tuple[str, str]:
        if not anchor_endpoint:
            return "skipped", "audit anchor store not configured"
        try:
            httpx.get(
                anchor_endpoint.rstrip("/") + "/minio/health/live", timeout=3.0, trust_env=False
            ).raise_for_status()
        except httpx.HTTPError:
            return "skipped", "audit anchor store not reachable"
        result = _run(
            [
                sys.executable,
                "-m",
                "lumen_api.anchoring.cli",
                "anchor",
                "--tenant-slug",
                TENANT,
                "--init-bucket",
            ]
        )
        if result.returncode != 0:
            conflict = f"tenant={TENANT} status=refused code=anchor_object_conflict"
            if conflict in result.stdout.splitlines():
                return (
                    "refused",
                    "anchor_object_conflict. Set AUDIT_ANCHOR_BUCKET to a fresh lab bucket name.",
                )
            return "skipped", f"anchor command exit {result.returncode}"
        return "done", "chain head anchored (or unchanged)"

    return Effects(forward_net, drain_worker, onboard, anchor)


def _load_credentials() -> tuple[dict[str, str], str]:
    path = ROOT / "data/generated/local-demo/credentials.json"
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
        passwords = {str(k): str(v) for k, v in value["passwords"].items()}
        return passwords, str(value["sensor_token"])
    except (OSError, ValueError, KeyError):
        raise ScenarioError("demo_credentials_unavailable") from None


def _second_credentials(slug: str) -> Callable[[], tuple[str, str] | None]:
    def read() -> tuple[str, str] | None:
        path = ROOT / "data/generated/tenants" / slug / "credentials.json"
        try:
            value = json.loads(path.read_text(encoding="utf-8"))
            return str(value["admin_username"]), str(value["admin_password"])
        except (OSError, ValueError, KeyError):
            return None

    return read


def keepalive(ctx: Context, api_port: int) -> None:
    """Optional: a heartbeat every 60 seconds so the Overview keeps showing recent contact."""
    print("keepalive: heartbeat every 60 s; stop with Ctrl-C")
    with httpx.Client(base_url=f"http://127.0.0.1:{api_port}", trust_env=False) as client:
        try:
            while True:
                response = client.post(
                    "/api/v1/sensor/heartbeat",
                    headers={"Authorization": "Bearer " + ctx.sensor_token},
                    json={"heartbeat_id": str(uuid4())},
                )
                print("heartbeat", response.status_code, flush=True)
                time.sleep(60)
        except KeyboardInterrupt:
            print("keepalive stopped")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Seed the synthetic demo scenario (local lab only)."
    )
    parser.add_argument(
        "--keepalive", action="store_true", help="after seeding, send a heartbeat every 60 s"
    )
    parser.add_argument(
        "--without-sensor-gap",
        action="store_true",
        help="do not wait for a SYS-001 heartbeat gap during this seed run",
    )
    args = parser.parse_args(argv)
    try:
        from lumen_api.settings import Settings

        settings = Settings()
        port = int(os.environ.get("LUMEN_API_PORT", "8000"))
        for line in (ROOT / ".env").read_text(encoding="utf-8").splitlines():
            key, _, raw = line.partition("=")
            if (
                key.strip() == "LUMEN_API_PORT"
                and "LUMEN_API_PORT" not in os.environ
                and raw.strip().isdigit()
            ):
                port = int(raw.strip())
        refuse_non_lab(settings, port)
        passwords, token = _load_credentials()
        ctx = Context(
            origin=settings.web_origin,
            tenant=TENANT,
            passwords=passwords,
            sensor_token=token,
            make_client=lambda: httpx.Client(
                base_url=f"http://127.0.0.1:{port}", timeout=30.0, trust_env=False
            ),
            effects=real_effects(port, settings.audit_anchor_endpoint),
            expected_rules=rules_to_expect(args.without_sensor_gap),
            second=SecondTenant(
                SECOND_TENANT_SLUG, SECOND_TENANT_NAME, _second_credentials(SECOND_TENANT_SLUG)
            ),
        )
        print(SCENARIO_NOTICE)
        results, missing = run_scenario(ctx)
    except ScenarioError as error:
        print("error:", error.code)
        return 1
    except Exception:  # fixed text only; no request, header or credential is echoed
        print("error: scenario_halted")
        return 1
    for item in results:
        print(f"{item.status:9} {item.name}: {item.detail}")
    if missing:
        print("incomplete: no alert yet for " + ", ".join(missing))
    refused = any(item.status == "refused" for item in results)
    if refused:
        print("incomplete: audit anchor refused")
    if missing or refused:
        return 2
    print("complete: every expected alert family is present")
    if args.keepalive:
        keepalive(ctx, port)
    return 0


if __name__ == "__main__":
    sys.exit(main())
