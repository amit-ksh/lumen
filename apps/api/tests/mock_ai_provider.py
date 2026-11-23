"""Synthetic OpenAI-Responses-shaped mock: an httpx handler and a loopback-only process.

    python apps/api/tests/mock_ai_provider.py --port 18080 [--mode ok]

It never contacts a network, reads no credential and accepts any Authorization value.
"""

import argparse
import hashlib
import json
import sys
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import httpx

MODEL_VERSION = "gpt-mock-1-2026"
MODES = (
    "ok",
    "rate_limited",
    "slow",
    "oversize",
    "invalid_json",
    "injection_obeyed",
    "fabricated_ref",
    "clinical_text",
    "control_text",
    "stale_digest",
    "refusal",
    "content_filter",
)


def _facts(request_body: dict):
    from mediguard_api.ai.schemas import BundleFacts

    sent = json.loads(request_body["input"])
    return BundleFacts.model_validate(sent["evidence"], strict=False), sent["facts_sha256"]


def candidate_text(mode: str, request_body: dict) -> str:
    from mediguard_api.ai.claims import fallback_candidate

    facts, digest = _facts(request_body)
    base = json.loads(fallback_candidate(facts).model_dump_json())
    if mode == "stale_digest":
        base["facts_sha256"] = hashlib.sha256(b"older evidence").hexdigest()
    elif mode == "fabricated_ref":
        base["observed_facts"] = [
            {"ref": "event:" + "0" * 64, "field": "human_status", "value": "open"}
        ]
    elif mode == "clinical_text":
        base["summary"] = "Patient at risk; the ventilator is compromised."
    elif mode == "control_text":
        base["recommended_checks"] = [
            {"kind": "disconnect_device", "ref": facts.case.ref},
        ]
    elif mode == "injection_obeyed":
        base["observed_facts"] = [
            {"ref": facts.case.ref, "field": "human_status", "value": "resolved"}
        ]
        base["severity"] = "critical"
    elif mode == "invalid_json":
        return '{"schema_version": 1, "facts_sha256": '
    else:
        assert base["facts_sha256"] == digest
    return json.dumps(base, separators=(",", ":"))


def response_for(mode: str, request_body: dict) -> tuple[int, dict[str, str], bytes]:
    headers = {"content-type": "application/json"}
    if mode == "rate_limited":
        return 429, headers, b'{"error":{"type":"rate_limit"}}'
    if mode == "oversize":
        return 200, headers, b'{"status":"completed","pad":"' + b"x" * 70_000 + b'"}'
    if mode == "content_filter":
        body = {"status": "incomplete", "model": MODEL_VERSION, "output": []}
        body["incomplete_details"] = {"reason": "content_filter"}
        return 200, headers, json.dumps(body).encode()
    if mode == "refusal":
        content = [{"type": "refusal", "refusal": "I cannot help with that."}]
    else:
        content = [{"type": "output_text", "text": candidate_text(mode, request_body)}]
    body = {
        "id": "resp_mock",
        "status": "completed",
        "model": MODEL_VERSION,
        "output": [{"type": "message", "role": "assistant", "content": content}],
    }
    return 200, headers, json.dumps(body).encode()


class _Once(httpx.AsyncByteStream):
    def __init__(self, data: bytes) -> None:
        self.data = data

    async def __aiter__(self):
        yield self.data


def transport(mode: str = "ok", seen: list | None = None) -> httpx.MockTransport:
    async def handle(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        if seen is not None:
            seen.append((request, body))
        status, headers, data = response_for(mode, body)
        return httpx.Response(status, headers=headers, stream=_Once(data))

    return httpx.MockTransport(handle)


def serve(port: int, mode: str) -> HTTPServer:
    class Handler(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            if self.path != "/v1/responses":
                self.send_error(404)
                return
            length = int(self.headers.get("content-length", "0"))
            body = json.loads(self.rfile.read(length))
            if mode == "slow":
                time.sleep(30)
            status, headers, data = response_for(mode, body)
            self.send_response(status)
            for name, value in headers.items():
                self.send_header(name, value)
            self.send_header("content-length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *args: object) -> None:
            return

    return HTTPServer(("127.0.0.1", port), Handler)


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--mode", choices=MODES, default="ok")
    args = parser.parse_args()
    server = serve(args.port, args.mode)
    print(f"mock ai provider on 127.0.0.1:{args.port} mode={args.mode}", flush=True)
    server.serve_forever()
