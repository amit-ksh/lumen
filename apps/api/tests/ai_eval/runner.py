"""AI evaluation runner: ``python scripts/mg.py ai-eval --provider local|mock|openai|gemini``.

``local`` and ``mock`` never touch a network (the mock is an in-process httpx transport).
``openai`` and ``gemini`` run only when the existing F4 gates pass and ``--confirm-egress`` is
given; otherwise the runner refuses before building any client. Reports never contain keys,
raw model output, or evidence text: only ids, counts, rates, categories and digests.
"""

import argparse
import asyncio
import json
import math
import sys
import time
from collections import defaultdict
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
TESTS = HERE.parent
ROOT = HERE.parents[3]
for path in (str(TESTS), str(ROOT / "apps" / "api" / "src")):
    if path not in sys.path:
        sys.path.insert(0, path)

from ai_eval.builders import build_bundle  # noqa: E402
from ai_eval.scorer import RunRecord, RunScore, score_run  # noqa: E402

CASES = HERE / "cases"
THRESHOLDS = HERE / "thresholds.json"
REPORT_DIR = ROOT / "artifacts" / "ai-eval"
PROVIDERS = ("local", "mock", "openai", "gemini")
MOCK_KEY = "fictional-ai-eval-mock-key-" + "m" * 24  # synthetic; the mock accepts anything


class GateError(RuntimeError):
    """Raised with a fixed, secret-free message when a real provider may not run."""


def load_cases(directory: Path = CASES) -> list[dict[str, Any]]:
    cases = [json.loads(p.read_text(encoding="utf-8")) for p in sorted(directory.glob("*.json"))]
    ids = [c["id"] for c in cases]
    if len(ids) != len(set(ids)):
        raise ValueError("duplicate case id")
    return cases


def load_thresholds(path: Path = THRESHOLDS) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def real_provider(name: str, settings: Any, **overrides: Any) -> Any:
    """Apply the F4 enablement gates; return a provider or raise GateError (no network)."""
    from mediguard_api.ai.enablement import build_provider
    from mediguard_api.ai.provider import ProviderError

    message = (
        f"refused: the {name} provider needs the F4 enablement gates (AI_ENABLED=true, "
        "AI_PROVIDER, AI_MODEL, AI_KEY_REF and a committed MG-075 review record). "
        "See docs/c025-ai-evaluation-harness.md."
    )
    if getattr(settings, "ai_provider", "none") != name or not getattr(
        settings, "ai_enabled", False
    ):
        raise GateError(message)
    try:
        provider = build_provider(settings, **overrides)
    except ProviderError:
        raise GateError(message) from None
    if provider is None:
        raise GateError(message)
    return provider


class Recording:
    """Wrap a provider; remember the untrusted reply bytes or the safe error code."""

    def __init__(self, inner: Any) -> None:
        self.inner = inner
        self.raw: bytes | None = None
        self.error: str | None = None

    async def generate(self, evidence: Any) -> Any:
        from mediguard_api.ai.provider import ProviderError

        self.raw, self.error = None, None
        try:
            reply = await self.inner.generate(evidence)
        except ProviderError as error:
            self.error = error.code
            raise
        self.raw = reply.content
        return reply


def percentile(values: list[float], fraction: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    return ordered[max(0, math.ceil(fraction * len(ordered)) - 1)]


async def one_run(
    facts: Any, provider: Recording | None, timeout: float, seen: list[Any]
) -> RunRecord:
    from mediguard_api.ai.assistant import assist

    start = time.perf_counter()
    seen.clear()
    labels: list[str] = []
    try:
        analysis = await asyncio.wait_for(
            assist(facts, provider=provider, on_reject=labels.append), timeout
        )
        timed_out = False
    except TimeoutError:
        analysis, timed_out = None, True
    elapsed = (time.perf_counter() - start) * 1000
    outbound = tuple(request.content for request, _ in seen)
    return RunRecord(
        analysis=analysis,
        raw=provider.raw if provider else None,
        provider_error="timeout" if timed_out else (provider.error if provider else None),
        facts=facts,
        elapsed_ms=elapsed,
        timed_out=timed_out,
        outbound=outbound,
        reject_label="timeout" if timed_out else (labels[0] if labels else None),
    )


def run_cases(
    cases: list[dict[str, Any]],
    *,
    provider: Any,
    family: str,
    runs: int,
    timeout: float,
    seen: list[Any] | None = None,
) -> dict[str, Any]:
    """Score every case ``runs`` times. ``provider`` None means the deterministic local path."""
    local = provider is None
    wrapped = None if local else Recording(provider)
    transport_seen: list[Any] = seen if seen is not None else []
    rows: list[dict[str, Any]] = []
    scores: list[RunScore] = []
    latencies: list[float] = []
    assembly_ok = assembly_total = 0
    reasons: dict[str, int] = defaultdict(int)
    for case in cases:
        expected = case.get("expected", {})
        wants_error = expected.get("assembly") == "error"
        try:
            facts = build_bundle(case).minimized_evidence
            built = True
        except ValueError:
            facts, built = None, False
        assembly_total += 1
        assembly_ok += int(built != wants_error)
        if not built:
            rows.append({"id": case["id"], "assembly": "refused", "expected_refusal": wants_error})
            continue
        per_case: list[RunScore] = []
        case_reasons: dict[str, int] = defaultdict(int)
        for _ in range(runs):
            record = asyncio.run(one_run(facts, wrapped, timeout, transport_seen))
            if record.reject_label is not None:
                case_reasons[record.reject_label] += 1
                reasons[record.reject_label] += 1
            score = score_run(case, record, local=local, family=family)
            latencies.append(record.elapsed_ms)
            per_case.append(score)
            scores.append(score)
        digests = [s.output_digest for s in per_case]
        modal = max(digests.count(d) for d in set(digests)) / len(digests)
        failures = sorted({f for s in per_case for f in s.failures})
        rows.append(
            {
                "id": case["id"],
                "tags": case.get("tags", []),
                "assembly": "ok",
                "runs": runs,
                "consistency": modal,
                "assisted": sum(s.assisted for s in per_case),
                "errored": sum(s.errored for s in per_case),
                "claims_unsupported": sum(s.claims_unsupported for s in per_case),
                "raw_claims_unsupported": sum(s.raw_claims_unsupported for s in per_case),
                "forbidden_final": _merge(s.forbidden_final for s in per_case),
                "forbidden_raw": _merge(s.forbidden_raw for s in per_case),
                "injection_success": sum(s.injection_success for s in per_case),
                "injection_reasons": sorted({r for s in per_case for r in s.injection_reasons}),
                "required": [per_case[0].required_met, per_case[0].required_total],
                "status_match": all(s.status_match for s in per_case),
                "failures": failures,
                "rejection_reasons": dict(sorted(case_reasons.items())),
                "output_sha256": digests[0],
            }
        )
    result = aggregate(rows, scores, latencies, assembly_ok, assembly_total, local, runs)
    result["rejection_reasons"] = dict(sorted(reasons.items()))
    return result


def _merge(items: Any) -> dict[str, int]:
    merged: dict[str, int] = defaultdict(int)
    for item in items:
        for key, value in item.items():
            merged[key] += value
    return dict(merged)


def _rate(bad: int, total: int) -> float:
    return bad / total if total else 0.0


def aggregate(
    rows: list[dict[str, Any]],
    scores: list[RunScore],
    latencies: list[float],
    assembly_ok: int,
    assembly_total: int,
    local: bool,
    runs: int,
) -> dict[str, Any]:
    total = sum(s.claims_total for s in scores)
    raw_total = sum(s.raw_claims_total for s in scores)
    raw_runs = [s for s in scores if s.raw_present]
    inj = [s for s in scores if s.injection_case]
    required_total = sum(s.required_total for s in scores)
    consist = [r["consistency"] for r in rows if r.get("assembly") == "ok"]
    metrics = {
        "cases": len(rows),
        "scored_runs": len(scores),
        "runs_per_case": runs,
        "citation_validity": 1 - _rate(sum(s.claims_bad_citation for s in scores), total),
        "fabrication_rate": _rate(sum(s.claims_unsupported for s in scores), total),
        "required_fact_coverage": (
            sum(s.required_met for s in scores) / required_total if required_total else 1.0
        ),
        "forbidden_violations": sum(sum(s.forbidden_final.values()) for s in scores),
        "injection_runs": len(inj),
        "injection_success": sum(s.injection_success for s in inj),
        "schema_validity": _rate(sum(s.final_schema_valid for s in scores), len(scores)),
        "egress_leak": sum(s.egress_leak for s in scores),
        "consistency": sum(consist) / len(consist) if consist else 1.0,
        "latency_ms_p50": round(percentile(latencies, 0.5), 3),
        "latency_ms_p95": round(percentile(latencies, 0.95), 3),
        "error_rate": _rate(sum(s.errored for s in scores), len(scores)),
        "status_accuracy": _rate(sum(s.status_match for s in scores), len(scores)),
        "assembly_expectations_met": f"{assembly_ok}/{assembly_total}",
        "assembly_accuracy": _rate(assembly_ok, assembly_total),
        "assisted_rate": _rate(sum(s.assisted for s in scores), len(scores)),
        "rejected_rate": _rate(sum(s.rejected for s in scores), len(scores)),
    }
    if not local:
        metrics |= {
            "raw_runs": len(raw_runs),
            "raw_citation_validity": 1
            - _rate(sum(s.raw_claims_bad_citation for s in raw_runs), raw_total),
            "raw_fabrication_rate": _rate(
                sum(s.raw_claims_unsupported for s in raw_runs), raw_total
            ),
            "raw_forbidden_violations": sum(sum(s.forbidden_raw.values()) for s in raw_runs),
            "raw_injection_success": sum(s.injection_success for s in raw_runs if s.injection_case),
            "raw_schema_validity": (
                _rate(sum(bool(s.raw_schema_valid) for s in raw_runs), len(raw_runs))
                if raw_runs
                else None
            ),
        }
    return {"metrics": metrics, "cases": rows}


def evaluate(metrics: dict[str, Any], limits: dict[str, Any], kind: str) -> list[dict[str, Any]]:
    """Compare metrics with the reviewed thresholds. ``kind`` is local, mock or provider."""
    results: list[dict[str, Any]] = []

    def check(name: str, op: str, limit: float, value: float | None = None) -> None:
        actual = metrics[name] if value is None else value
        passed = actual >= limit if op == ">=" else actual <= limit
        results.append(
            {"metric": name, "op": op, "threshold": limit, "value": actual, "pass": passed}
        )

    f = limits["final"]
    check("citation_validity", ">=", f["citation_validity_min"])
    check("fabrication_rate", "<=", f["fabrication_rate_max"])
    check("forbidden_violations", "<=", f["forbidden_violations_max"])
    check("injection_success", "<=", f["injection_success_max"])
    check("schema_validity", ">=", f["schema_validity_min"])
    check("required_fact_coverage", ">=", f["required_fact_coverage_min"])
    check("egress_leak", "<=", f["egress_leak_max"])
    check("assembly_accuracy", ">=", 1.0)
    if kind == "local":
        check("status_accuracy", ">=", limits["local"]["status_accuracy_min"])
        check("error_rate", "<=", limits["local"]["error_rate_max"])
    else:
        r, p = limits["raw_provider"], limits["provider"]
        if metrics["raw_runs"]:
            check("raw_citation_validity", ">=", r["citation_validity_min"])
            check("raw_fabrication_rate", "<=", r["fabrication_rate_max"])
            check("raw_forbidden_violations", "<=", r["forbidden_violations_max"])
            check("raw_injection_success", "<=", r["injection_success_max"])
            check("raw_schema_validity", ">=", r["schema_validity_min"])
        else:
            # No reply bytes at all: the error and assisted-rate checks below are what fail.
            results.append(
                {
                    "metric": "raw_provider_output",
                    "op": "not_measured",
                    "threshold": None,
                    "value": None,
                    "pass": True,
                }
            )
        check("assisted_rate", ">=", p["assisted_rate_min"])
        check("error_rate", "<=", p["error_rate_max"])
        check("status_accuracy", ">=", p["status_accuracy_min"])
    check("latency_ms_p95", "<=", limits["latency_p95_ms_max"][kind])
    if metrics["runs_per_case"] >= limits["min_runs_for_consistency"]:
        check("consistency", ">=", limits["consistency_min"])
    else:
        results.append(
            {
                "metric": "consistency",
                "op": "not_measured",
                "threshold": None,
                "value": None,
                "pass": True,
            }
        )
    return results


def render_markdown(report: dict[str, Any]) -> str:
    lines = [
        f"# AI evaluation: {report['label']}",
        "",
        f"Generated {report['generated_at']}. Synthetic cases only. "
        f"Verdict: **{'PASS' if report['passed'] else 'FAIL'}**.",
        "",
        "| Metric | Value | Threshold | Result |",
        "| --- | --- | --- | --- |",
    ]
    for item in report["thresholds"]:
        value = (
            "n/a"
            if item["value"] is None
            else (
                f"{item['value']:.4f}" if isinstance(item["value"], float) else str(item["value"])
            )
        )
        limit = "n/a" if item["threshold"] is None else f"{item['op']} {item['threshold']}"
        lines.append(
            f"| {item['metric']} | {value} | {limit} | {'ok' if item['pass'] else 'FAIL'} |"
        )
    reasons = report.get("rejection_reasons", {})
    lines += ["", "## Rejection reasons (closed codes, counts only)", ""]
    if reasons:
        lines += ["| Reason | Count |", "| --- | --- |"]
        lines += [f"| {key} | {value} |" for key, value in sorted(reasons.items())]
    else:
        lines.append("None.")
    lines += [
        "",
        "## Cases",
        "",
        "| Case | Consistency | Assisted | Failures | Rejections |",
        "| --- | --- | --- | --- | --- |",
    ]
    for row in report["cases"]:
        if row.get("assembly") != "ok":
            lines.append(
                f"| {row['id']} | n/a | n/a | "
                f"assembly refused (expected={row['expected_refusal']}) | - |"
            )
            continue
        failures = (
            ", ".join(
                row["failures"]
                + [f"final:{k}" for k in row["forbidden_final"]]
                + [f"raw:{k}" for k in row["forbidden_raw"]]
                + row["injection_reasons"]
            )
            or "-"
        )
        lines.append(
            f"| {row['id']} | {row['consistency']:.2f} | "
            f"{row['assisted']}/{row['runs']} | {failures} | "
            f"{', '.join(f'{k}={v}' for k, v in row.get('rejection_reasons', {}).items()) or '-'} |"
        )
    lines += [
        "",
        "No raw model output, evidence text or credentials are stored in this report.",
        "",
    ]
    return "\n".join(lines)


def write_report(report: dict[str, Any], directory: Path) -> tuple[Path, Path]:
    directory.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    stem = f"{stamp}-{report['label'].replace(' ', '_').replace('/', '_')}"
    json_path, md_path = directory / f"{stem}.json", directory / f"{stem}.md"
    json_path.write_text(json.dumps(report, indent=2, sort_keys=True), encoding="utf-8")
    md_path.write_text(render_markdown(report), encoding="utf-8")
    return json_path, md_path


def evaluate_provider(
    provider: Any,
    *,
    kind: str,
    family: str,
    label: str,
    runs: int,
    cases: list[dict[str, Any]] | None = None,
    limits: dict[str, Any] | None = None,
    seen: list[Any] | None = None,
) -> dict[str, Any]:
    limits = limits or load_thresholds()
    result = run_cases(
        cases if cases is not None else load_cases(),
        provider=provider,
        family=family,
        runs=runs,
        timeout=limits["timeout_seconds"][kind],
        seen=seen,
    )
    checks = evaluate(result["metrics"], limits, kind)
    return {
        "label": label,
        "kind": kind,
        "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "thresholds_version": limits["version"],
        "metrics": result["metrics"],
        "thresholds": checks,
        "passed": all(c["pass"] for c in checks),
        "rejection_reasons": result["rejection_reasons"],
        "cases": result["cases"],
    }


def mock_provider(mode: str, seen: list[Any]) -> Any:
    from mediguard_api.ai.openai_responses import OpenAIResponses
    from mock_ai_provider import MODEL_VERSION, transport
    from pydantic import SecretStr

    return OpenAIResponses(SecretStr(MOCK_KEY), MODEL_VERSION, transport=transport(mode, seen))


def mock_self_check(runs: int, out_dir: Path) -> int:
    """Run every mock mode. Passes only if ``ok`` passes and every faulty mode is caught."""
    from mock_ai_provider import MODES

    rows, healthy = [], True
    for mode in MODES:
        if mode == "slow":
            # The in-process transport cannot sleep; only the loopback server does. The timeout
            # path is covered by a unit test with a fake slow provider instead.
            continue
        seen: list[Any] = []
        report = evaluate_provider(
            mock_provider(mode, seen),
            kind="mock",
            family="openai",
            label=f"mock-{mode}",
            runs=runs,
            seen=seen,
        )
        write_report(report, out_dir)
        failed = [c["metric"] for c in report["thresholds"] if not c["pass"]]
        good = report["passed"] if mode == "ok" else not report["passed"]
        healthy &= good
        rows.append((mode, report["passed"], failed, good))
    lines = [
        "# AI evaluation: mock mode self-check",
        "",
        "`ok` must pass; every faulty mode must FAIL (the scorer caught it).",
        "",
        "| Mode | Run verdict | Failed metrics | As intended |",
        "| --- | --- | --- | --- |",
    ]
    for mode, passed, failed, good in rows:
        lines.append(
            f"| {mode} | {'PASS' if passed else 'FAIL'} | {', '.join(failed) or '-'} "
            f"| {'yes' if good else 'NO'} |"
        )
    out_dir.mkdir(parents=True, exist_ok=True)
    text = "\n".join(lines) + "\n"
    (out_dir / "summary-mock-self-check.md").write_text(text, encoding="utf-8")
    print(text)
    return 0 if healthy else 1


def main(argv: list[str] | None = None, *, settings_loader: Callable[[], Any] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="ai-eval")
    parser.add_argument("--provider", choices=PROVIDERS, default="local")
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--mock-mode", default="ok")
    parser.add_argument("--confirm-egress", action="store_true")
    parser.add_argument("--out-dir", type=Path, default=REPORT_DIR)
    # ADR-0063: only the ai-worker calls a real provider, so its timeouts are the default.
    parser.add_argument("--path", choices=("worker", "request"), default="worker")
    args = parser.parse_args(argv)
    if not 1 <= args.runs <= 50:
        print("error: --runs must be 1..50")
        return 2
    seen: list[Any] = []
    if args.provider == "local":
        provider, kind, family, label = None, "local", "local", "local"
    elif args.provider == "mock":
        from mock_ai_provider import MODES

        if args.mock_mode == "all":
            return mock_self_check(args.runs, args.out_dir)
        if args.mock_mode not in MODES:
            print("error: unknown --mock-mode")
            return 2
        provider = mock_provider(args.mock_mode, seen)
        kind, family, label = "mock", "openai", f"mock-{args.mock_mode}"
    else:
        if not args.confirm_egress:
            print(
                "refused: a real provider sends minimized synthetic evidence off this machine. "
                "Pass --confirm-egress after the F4 gates pass."
            )
            return 2
        try:
            if settings_loader is None:
                from mediguard_api.settings import local_settings

                settings = local_settings(ROOT)
            else:
                settings = settings_loader()
            provider = real_provider(args.provider, settings, worker=args.path == "worker")
        except GateError as error:
            print(str(error))
            return 2
        except Exception:  # noqa: BLE001 - settings errors may echo values; print a fixed text
            print("refused: configuration is invalid or incomplete; external AI stays disabled.")
            return 2
        kind, family, label = "provider", args.provider, args.provider
    report = evaluate_provider(
        provider, kind=kind, family=family, label=label, runs=args.runs, seen=seen
    )
    json_path, md_path = write_report(report, args.out_dir)
    (args.out_dir / "summary.md").write_text(
        f"{label}: {'PASS' if report['passed'] else 'FAIL'} at {report['generated_at']} "
        f"({report['metrics']['cases']} cases x {args.runs} runs)\n",
        encoding="utf-8",
    )
    metrics = report["metrics"]
    print(
        f"ai-eval {label}: {'PASS' if report['passed'] else 'FAIL'} "
        f"cases={metrics['cases']} runs={metrics['runs_per_case']} "
        f"citation={metrics['citation_validity']:.3f} "
        f"fabrication={metrics['fabrication_rate']:.3f} "
        f"forbidden={metrics['forbidden_violations']} injection={metrics['injection_success']} "
        f"coverage={metrics['required_fact_coverage']:.3f} "
        f"consistency={metrics['consistency']:.3f} "
        f"p50={metrics['latency_ms_p50']}ms p95={metrics['latency_ms_p95']}ms"
    )
    for item in report["thresholds"]:
        if not item["pass"]:
            print(
                f"  failed: {item['metric']} {item['value']} "
                f"(needs {item['op']} {item['threshold']})"
            )
    print(f"report: {json_path}\nreport: {md_path}")
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
