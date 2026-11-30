"""Heartbeat loop for the containerised demo: a sensor heartbeat every 60 seconds.

The Overview calls sensor contact recent for 180 seconds, so without this the demo would look
silent a few minutes after seeding. It sends the same heartbeat as the real forwarder and nothing
else: no capture, no events. Output carries only status codes.
"""

import json
import os
import sys
import time
from pathlib import Path
from uuid import uuid4

import httpx

ROOT = Path.cwd().resolve()
API = os.environ.get("LUMEN_DEMO_API", "http://api:8000")


def main() -> int:
    try:
        token = str(
            json.loads((ROOT / "data/generated/local-demo/credentials.json").read_text("utf-8"))[
                "sensor_token"
            ]
        )
    except (OSError, ValueError, KeyError):
        print("error: demo_credentials_unavailable")
        return 1
    with httpx.Client(base_url=API, timeout=10.0, trust_env=False) as client:
        while True:
            try:
                response = client.post(
                    "/api/v1/sensor/heartbeat",
                    headers={"Authorization": "Bearer " + token},
                    json={"heartbeat_id": str(uuid4())},
                )
                print("heartbeat", response.status_code, flush=True)
            except httpx.HTTPError:
                print("heartbeat unreachable", flush=True)
            time.sleep(60)


if __name__ == "__main__":
    sys.exit(main())
