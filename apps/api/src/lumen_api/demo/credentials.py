"""`show-demo-credentials`: print the synthetic demo sign-in values on explicit request.

Only the lab-container opt-in or a repository checkout can run it, the file is read through the
private-file reader, and nothing is logged. Passwords are lab-only values generated at first start.
"""

import json
import sys
from pathlib import Path

from lumen_api.demo.private_files import PrivateFileError, read_private

TENANT_SLUG = "synthetic-lab"
RELATIVE = Path("data/generated/local-demo/credentials.json")


def main() -> int:
    try:
        value = json.loads(read_private(Path.cwd().resolve() / RELATIVE))
        passwords = {str(role): str(secret) for role, secret in value["passwords"].items()}
    except (OSError, ValueError, KeyError, AttributeError, PrivateFileError):
        print("error: demo_credentials_unavailable")
        print("help: wait for the seed job to finish (docker compose ps), then run this again.")
        return 1
    print("Synthetic lab sign-in (lab-only values; not real accounts)")
    print(f"workspace: {TENANT_SLUG}")
    for role in ("admin", "analyst", "viewer"):
        if role in passwords:
            print(f"username: {role}  password: {passwords[role]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
