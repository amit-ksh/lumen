"""Explicit local ECS demo disclosure of one packaged, reviewed synthetic record."""

import argparse
import hashlib
import json
import re
import ssl
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import NAMESPACE_URL, UUID, uuid4, uuid5

import httpx
from mediguard_api.adapters.network import to_ecs
from mediguard_contracts.fixture_catalog import reviewed_input
from mediguard_contracts.network import SourceContext, normalize_connection
from mediguard_runtime.private_files import PrivateFileError, read_private, write_private_once

ENDPOINT = "https://127.0.0.1:9200"
INDEX = "mediguard-synthetic-ecs-v1"
FIXTURE = "metadata-v1-normal"
MAX_RESPONSE = 32_768


class DeliveryError(ValueError):
    """Fixed codes only; never remote errors, credentials or disclosed metadata."""


def fixture_document() -> bytes:
    approved, rows = reviewed_input(FIXTURE)
    key, record = rows[0]
    source = SourceContext(
        tenant_id=UUID(int=1),
        sensor_id=UUID(int=2),
        source_session_id=UUID(int=3),
        capture_segment_id=UUID(int=4),
        source_type="fixture",
        fixture_id=FIXTURE,
    )
    event = normalize_connection(
        record,
        source,
        key,
        event_id=uuid5(NAMESPACE_URL, f"mediguard:siem-demo:{approved.manifest_sha256}:{key}"),
        # The fixture's receive clock is synthetic too, stable across disclosure retries.
        received_at=record.observed_at + timedelta(seconds=1),
    )
    return to_ecs(event, source=source)


def _request(client: httpx.Client, method: str, path: str, body: bytes = b"") -> tuple[int, bytes]:
    with client.stream(method, path, content=body) as response:
        data = bytearray()
        for chunk in response.iter_bytes(chunk_size=4096):
            data.extend(chunk)
            if len(data) > MAX_RESPONSE:
                raise DeliveryError("receiver_response_too_large")
        return response.status_code, bytes(data)


def deliver(client: httpx.Client, document: bytes) -> str:
    expected = json.loads(document)
    facts = expected["MediGuard"]
    identity = f"ecs-v1:{facts['tenant_id']}:{facts['id']}".encode()
    document_id = hashlib.sha256(identity).hexdigest()
    try:
        status, _ = _request(
            client,
            "PUT",
            f"/{INDEX}/_create/{document_id}?include_source_on_error=false",
            document,
        )
        if status not in {201, 409}:
            raise DeliveryError("receiver_rejected")
        read_status, content = _request(client, "GET", f"/{INDEX}/_source/{document_id}")
        if read_status != 200:
            raise DeliveryError("readback_unverified")
        try:
            actual = json.loads(content)
        except (ValueError, UnicodeError, RecursionError):
            raise DeliveryError("readback_unverified") from None
        # Canonical comparison distinguishes JSON bools from integers and ignores key order.
        if json.dumps(actual, sort_keys=True) != json.dumps(expected, sort_keys=True):
            raise DeliveryError("readback_mismatch")
    except httpx.HTTPError:
        raise DeliveryError("delivery_unverified") from None
    return "verified_created" if status == 201 else "verified_existing"


def run(directory: Path, *, authorize: bool) -> str:
    if not authorize:
        raise DeliveryError("explicit_local_synthetic_authorization_required")
    directory = directory.resolve(strict=True)
    if any((parent / ".git").exists() for parent in (directory, *directory.parents)):
        raise DeliveryError("private_directory_must_be_outside_git")
    credential = read_private(directory / "api-key.txt", max_bytes=4096).decode("ascii")
    if re.fullmatch(r"[A-Za-z0-9+/]{16,4094}={0,2}", credential) is None:
        raise DeliveryError("invalid_local_credential")
    context = ssl.create_default_context(
        cadata=read_private(directory / "http-ca.crt").decode("ascii")
    )
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    document = fixture_document()
    approved, _ = reviewed_input(FIXTURE)
    run_id = str(uuid4())
    receipt = {
        "version": 1,
        "run_id": run_id,
        "destination": ENDPOINT,
        "index": INDEX,
        "data_scope": "synthetic_lab",
        "fixture_id": FIXTURE,
        "manifest_sha256": approved.manifest_sha256,
        "content_sha256": hashlib.sha256(document).hexdigest(),
        "record_count": 1,
        "authorized_at": datetime.now(UTC).isoformat(),
        "outcome": "intent",
    }
    # A durable intent must exist before any disclosure. Receipts contain no body or key.
    write_private_once(directory / f"{run_id}.intent.json", json.dumps(receipt).encode())
    outcome = "unverified"
    try:
        with httpx.Client(
            base_url=ENDPOINT,
            verify=context,
            trust_env=False,
            follow_redirects=False,
            timeout=httpx.Timeout(10, connect=3),
            limits=httpx.Limits(max_connections=1, max_keepalive_connections=0),
            headers={
                "Authorization": f"ApiKey {credential}",
                "Content-Type": "application/json",
                "Accept-Encoding": "identity",
            },
        ) as client:
            outcome = deliver(client, document)
    finally:
        receipt.update(outcome=outcome, completed_at=datetime.now(UTC).isoformat())
        write_private_once(directory / f"{run_id}.result.json", json.dumps(receipt).encode())
    return outcome


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, exit_on_error=False, allow_abbrev=False)
    parser.add_argument("--private-dir", type=Path, required=True)
    parser.add_argument("--authorize-local-synthetic", action="store_true")
    try:
        args = parser.parse_args()
    except argparse.ArgumentError:
        parser.exit(2, "error: invalid_arguments; use --help for supported options\n")
    try:
        outcome = run(args.private_dir, authorize=args.authorize_local_synthetic)
    except DeliveryError as error:
        print(f"error: {error}")
        return 1
    except (OSError, UnicodeError, PrivateFileError, ValueError):
        print("error: local_configuration_or_receipt_failed")
        return 1
    print(f"siem_demo: {outcome}; records=1; scope=synthetic_lab")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
