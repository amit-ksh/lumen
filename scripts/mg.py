"""Small cross-platform task interface; no shell interpolation or reset commands."""

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def env_value(name: str, default: str) -> str:
    """Per-worktree override from the process environment or the ignored .env file."""
    value = os.environ.get(name)
    if value is None:
        try:
            for line in (ROOT / ".env").read_text(encoding="utf-8").splitlines():
                key, separator, raw = line.partition("=")
                if separator and key.strip() == name:
                    value = raw.strip()
        except OSError:
            pass
    return value if value and value.isdigit() and 1024 <= int(value) <= 65535 else default


def main() -> int:
    tasks = (
        "doctor",
        "infra-up",
        "infra-down",
        "api",
        "web",
        "test",
        "test-db",
        "infra-test-up",
        "infra-test-down",
        "lint",
        "build",
        "db-migrate",
        "seed-demo",
        "seed-demo-scenario",
        "seed-qnx-lab",
        "qnx-demo",
        "zeek-replay",
        "zeek-verify",
        "pcap-source",
        "qnx-tap-import",
        "forwarder",
        "worker",
        "worker-follow",
        "ai-worker",
        "test-e2e",
        "test-app",
        "api-generate",
        "api-check",
        "secrets-rotate",
        "tenant-onboard",
        "tenant-suspend",
        "tenant-resume",
        "mfa-reseal",
        "lab-ca",
        "mtls-proxy",
        "audit-anchor",
        "audit-verify-anchor",
        "backup-offhost",
        "restore-drill",
        "appliance-update",
        "ai-eval",
    )
    parser = argparse.ArgumentParser(description="Lumen local tasks; volumes are preserved.")
    parser.add_argument("task", choices=tasks, nargs="?", default="doctor")
    parser.add_argument(
        "catalog_id",
        nargs="?",
        help="pcap-source: a reviewed catalog id (never a path); "
        "qnx-tap-import: a lab *.sanitized.pcap with its manifest",
    )
    rotation = parser.add_argument_group("secrets-rotate")
    rotation.add_argument("--dry-run", action="store_true")
    rotation.add_argument("--apply", action="store_true")
    rotation.add_argument("--retire", action="store_true")
    rotation.add_argument("--grace-hours", default="24")
    tenants = parser.add_argument_group("tenant-onboard, tenant-suspend, tenant-resume (local lab)")
    tenants.add_argument("--slug")
    tenants.add_argument("--name")
    tenants.add_argument("--admin-username", default="admin")
    anchors = parser.add_argument_group("audit-anchor, audit-verify-anchor (local lab)")
    anchors.add_argument("--tenant-slug")
    anchors.add_argument("--tenant-id")
    anchors.add_argument("--public-key-file")
    anchors.add_argument("--no-db", action="store_true")
    anchors.add_argument("--init-bucket", action="store_true")
    anchors.add_argument("--loop-seconds", default="0")
    backups = parser.add_argument_group("backup-offhost, restore-drill (local lab)")
    backups.add_argument("--init-bucket-backup", action="store_true")
    backups.add_argument(
        "--runs", default=None, help="restore-drill repeats (1); ai-eval runs per case (3)"
    )
    backups.add_argument("--backup-id")
    backups.add_argument("--report-file")
    evaluation = parser.add_argument_group("ai-eval (synthetic cases; no network for local/mock)")
    evaluation.add_argument(
        "--provider", choices=("local", "mock", "openai", "gemini"), default="local"
    )
    evaluation.add_argument("--mock-mode", default="ok")
    evaluation.add_argument("--confirm-egress", action="store_true")
    qnx = parser.add_argument_group("qnx-demo (QNX lab VM in WSL2; lab only)")
    qnx.add_argument(
        "--mode",
        choices=("normal", "new-peer", "new-port", "burst", "unapproved-name"),
        default="normal",
    )
    qnx.add_argument("--window", default="40", help="tap window seconds (10-55)")
    scenario = parser.add_argument_group("seed-demo-scenario (local lab only)")
    scenario.add_argument("--keepalive", action="store_true")
    scenario.add_argument(
        "--without-sensor-gap", action="store_true", help="do not wait for SYS-001"
    )
    updates = parser.add_argument_group("appliance-update (local lab; HA/fleet gated)")
    updates.add_argument("--verify", action="store_true")
    updates.add_argument("--rollback", action="store_true")
    updates.add_argument("--manifest")
    updates.add_argument("--bundle-dir")
    updates.add_argument("--appliance-root")
    args = parser.parse_args()
    if (
        args.task == "appliance-update"
        and (args.verify, args.apply, args.rollback).count(True) != 1
    ):
        parser.error("appliance-update requires exactly one of --verify, --apply, --rollback")
    if args.task.startswith("tenant-") and not args.slug:
        parser.error("tenant commands require --slug")
    if args.task == "tenant-onboard" and not args.name:
        parser.error("tenant-onboard requires --name")
    if (args.task in {"pcap-source", "qnx-tap-import"}) != (args.catalog_id is not None):
        parser.error(
            "pcap-source takes one reviewed catalog id and qnx-tap-import one sanitized lab "
            "pcap; other tasks take none"
        )
    local_uv = ROOT / ".tools" / "uv" / "bin" / ("uv.exe" if os.name == "nt" else "uv")
    uv = str(local_uv) if local_uv.exists() else "uv"
    compose = ["docker", "compose", "--env-file", ".env", "-f", "infra/compose/compose.yaml"]
    test_compose = ["docker", "compose", "--env-file", ".env.test", "-f", "infra/compose/test.yaml"]
    commands = {
        "worker-follow": [
            [
                uv,
                "run",
                "--locked",
                "--package",
                "lumen-api",
                "python",
                "-m",
                "lumen_api.detection",
                "--follow",
            ]
        ],
        "ai-worker": [
            [
                uv,
                "run",
                "--locked",
                "--package",
                "lumen-api",
                "python",
                "-m",
                "lumen_api.ai.worker",
                "--follow",
            ]
        ],
        "worker": [
            [
                uv,
                "run",
                "--locked",
                "--package",
                "lumen-api",
                "python",
                "-m",
                "lumen_api.detection",
            ]
        ],
        "forwarder": [
            [
                uv,
                "run",
                "--locked",
                "--package",
                "lumen-forwarder",
                "python",
                "-m",
                "lumen_forwarder",
            ]
        ],
        "zeek-verify": [
            [uv, "run", "--locked", "--all-packages", "python", "-m", "scripts.zeek_verify"]
        ],
        "pcap-source": [
            [
                uv,
                "run",
                "--locked",
                "--all-packages",
                "python",
                "-m",
                "scripts.pcap_source",
                str(args.catalog_id),
            ]
        ],
        "qnx-tap-import": [
            [
                uv,
                "run",
                "--locked",
                "--all-packages",
                "python",
                "-m",
                "scripts.qnx_tap_import",
                str(args.catalog_id),
            ]
        ],
        "zeek-replay": [
            [uv, "run", "--locked", "--all-packages", "python", "-m", "scripts.zeek_verify"]
        ],
        "api-generate": [
            [uv, "run", "--locked", "--all-packages", "python", "scripts/export_openapi.py"],
            ["pnpm", "exec", "node", "scripts/generate_client.mjs"],
        ],
        "api-check": [
            [
                uv,
                "run",
                "--locked",
                "--all-packages",
                "python",
                "scripts/export_openapi.py",
                "--check",
            ],
            ["pnpm", "exec", "node", "scripts/generate_client.mjs", "--check"],
        ],
        "secrets-rotate": [
            [
                sys.executable,
                "scripts/secrets_rotate.py",
                "--apply" if args.apply else "--dry-run",
                *(["--retire"] if args.retire else []),
                "--grace-hours",
                args.grace_hours,
            ]
        ],
        **{
            f"tenant-{verb}": [
                [
                    uv,
                    "run",
                    "--locked",
                    "--package",
                    "lumen-api",
                    "python",
                    "-m",
                    "lumen_api.tenancy",
                    verb,
                    "--slug",
                    str(args.slug),
                    *(
                        ["--name", str(args.name), "--admin-username", args.admin_username]
                        if verb == "onboard"
                        else []
                    ),
                ]
            ]
            for verb in ("onboard", "suspend", "resume")
        },
        "mfa-reseal": [
            [
                uv,
                "run",
                "--locked",
                "--package",
                "lumen-api",
                "python",
                "-m",
                "lumen_api.mfa.reseal",
            ]
        ],
        "lab-ca": [
            [uv, "run", "--locked", "--package", "lumen-api", "python", "scripts/lab_ca.py"]
        ],
        "mtls-proxy": [[sys.executable, "scripts/mtls_proxy.py"]],
        "audit-anchor": [
            [
                uv,
                "run",
                "--locked",
                "--package",
                "lumen-api",
                "python",
                "-m",
                "lumen_api.anchoring.cli",
                "anchor",
                *(["--tenant-slug", args.tenant_slug] if args.tenant_slug else []),
                *(["--init-bucket"] if args.init_bucket else []),
                "--loop-seconds",
                args.loop_seconds,
            ]
        ],
        "audit-verify-anchor": [
            [
                uv,
                "run",
                "--locked",
                "--package",
                "lumen-api",
                "python",
                "-m",
                "lumen_api.anchoring.cli",
                "verify",
                *(["--tenant-slug", args.tenant_slug] if args.tenant_slug else []),
                *(["--tenant-id", args.tenant_id] if args.tenant_id else []),
                *(["--public-key-file", args.public_key_file] if args.public_key_file else []),
                *(["--no-db"] if args.no_db else []),
            ]
        ],
        **{
            task: [
                [
                    uv,
                    "run",
                    "--locked",
                    "--package",
                    "lumen-api",
                    "python",
                    "-m",
                    "lumen_api.backup.cli",
                    verb,
                    *(["--init-bucket"] if verb == "backup" and args.init_bucket_backup else []),
                    *(["--runs", args.runs or "1"] if verb == "drill" else []),
                    *(["--backup-id", args.backup_id] if args.backup_id else []),
                    *(["--report-file", args.report_file] if args.report_file else []),
                ]
            ]
            for task, verb in (("backup-offhost", "backup"), ("restore-drill", "drill"))
        },
        "appliance-update": [
            [
                uv,
                "run",
                "--locked",
                "--package",
                "lumen-api",
                "python",
                "-m",
                "lumen_api.appliance.cli",
                "verify" if args.verify else "rollback" if args.rollback else "apply",
                *(["--manifest", args.manifest] if args.manifest else []),
                *(["--bundle-dir", args.bundle_dir] if args.bundle_dir else []),
                *(["--appliance-root", args.appliance_root] if args.appliance_root else []),
                *(["--public-key-file", args.public_key_file] if args.public_key_file else []),
            ]
        ],
        "ai-eval": [
            [
                uv,
                "run",
                "--locked",
                "--package",
                "lumen-api",
                "python",
                "apps/api/tests/ai_eval/runner.py",
                "--provider",
                args.provider,
                "--runs",
                args.runs or "3",
                "--mock-mode",
                args.mock_mode,
                *(["--confirm-egress"] if args.confirm_egress else []),
            ]
        ],
        "doctor": [[sys.executable, "scripts/doctor.py"]],
        "infra-up": [compose + ["up", "-d", "--wait"]],
        "infra-down": [compose + ["stop"]],
        "infra-test-up": [
            [sys.executable, "scripts/bootstrap_env.py", "--test"],
            test_compose + ["up", "-d", "--wait"],
        ],
        "infra-test-down": [test_compose + ["stop"]],
        "db-migrate": [
            [
                uv,
                "run",
                "--locked",
                "--package",
                "lumen-api",
                "alembic",
                "-c",
                "apps/api/alembic.ini",
                "upgrade",
                "head",
            ]
        ],
        "api": [
            [
                uv,
                "run",
                "--locked",
                "--package",
                "lumen-api",
                "uvicorn",
                "lumen_api.main:app",
                "--host",
                "127.0.0.1",
                "--port",
                env_value("LUMEN_API_PORT", "8000"),
                "--no-proxy-headers",
                "--no-access-log",
            ]
        ],
        "web": [["pnpm", "dev"]],
        "seed-demo": [
            [
                uv,
                "run",
                "--locked",
                "--package",
                "lumen-api",
                "python",
                "-m",
                "lumen_api.demo",
            ]
        ],
        "qnx-demo": [
            [
                uv,
                "run",
                "--locked",
                "--all-packages",
                "python",
                "-m",
                "scripts.qnx_demo",
                "--mode",
                args.mode,
                "--window",
                args.window,
                "--api-port",
                env_value("LUMEN_API_PORT", "8000"),
            ]
        ],
        "seed-qnx-lab": [
            [
                uv,
                "run",
                "--locked",
                "--package",
                "lumen-api",
                "python",
                "-m",
                "lumen_api.demo.qnx_lab",
            ]
        ],
        "seed-demo-scenario": [
            [
                uv,
                "run",
                "--locked",
                "--all-packages",
                "python",
                "-m",
                "scripts.demo_scenario",
                *(["--keepalive"] if args.keepalive else []),
                *(["--without-sensor-gap"] if args.without_sensor_gap else []),
            ]
        ],
        "test": [[uv, "run", "--locked", "--all-packages", "pytest", "-m", "not capacity"]],
        "test-db": [
            [
                uv,
                "run",
                "--locked",
                "--all-packages",
                "pytest",
                "--require-postgres",
                "-m",
                "not capacity",
            ]
        ],
        "lint": [
            [
                uv,
                "run",
                "--locked",
                "ruff",
                "check",
                "apps/api",
                "apps/forwarder",
                "packages/contracts",
                "packages/runtime",
                "scripts",
                "tests",
            ],
            [
                uv,
                "run",
                "--locked",
                "ruff",
                "format",
                "--check",
                "apps/api",
                "apps/forwarder",
                "packages/contracts",
                "packages/runtime",
                "scripts",
                "tests",
            ],
            [
                uv,
                "run",
                "--locked",
                "mypy",
                "apps/api/src",
                "apps/forwarder/src",
                "packages/contracts/src",
                "packages/runtime/src",
                "scripts",
            ],
            ["pnpm", "lint"],
            ["pnpm", "typecheck"],
        ],
        "build": [["pnpm", "build"]],
        "test-e2e": [["pnpm", "test:ui"]],
        "test-app": [[uv, "run", "--locked", "--all-packages", "python", "-m", "scripts.app_e2e"]],
    }
    if args.task == "secrets-rotate" and args.apply == args.dry_run:
        print("error: choose exactly one of --dry-run or --apply")
        return 2
    if args.task == "web":
        try:
            from lumen_api.settings import local_settings

            port = local_settings(ROOT).development_web_port
        except (ImportError, OSError, ValueError):
            print("error: local_web_configuration_invalid")
            return 1
        commands["web"] = [["pnpm", "dev", "--port", str(port)]]
    for command in commands[args.task]:
        executable = shutil.which(command[0])
        if executable is None:
            print("error: required_tool_missing")
            print('help: "Run python scripts/doctor.py and follow the environment guide."')
            return 1
        try:
            result = subprocess.run(
                [executable, *command[1:]],
                cwd=ROOT,
                check=False,
                env={**os.environ, "LUMEN_API_PORT": env_value("LUMEN_API_PORT", "8000")},
            )
        except OSError:
            print("error: task_start_failed")
            return 1
        if result.returncode:
            return result.returncode
    return 0


if __name__ == "__main__":
    sys.exit(main())
