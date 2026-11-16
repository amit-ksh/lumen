"""The running datastore must match the reviewed security-patched official pin."""

import re
from pathlib import Path

import pytest
import yaml
from sqlalchemy import text

pytestmark = pytest.mark.postgres
ROOT = Path(__file__).resolve().parents[2]


def test_actual_postgres_runtime_matches_all_pins_and_security_floor(pg_engine):
    with pg_engine.connect() as connection:
        actual = int(connection.scalar(text("SHOW server_version_num")))
    assert 180007 <= actual < 190000, "PostgreSQL18.7-or-later security patch required"
    files = {
        "developer": ("infra/compose/compose.yaml", ("services", "db", "image")),
        "test": ("infra/compose/test.yaml", ("services", "db-test", "image")),
        "CI": (
            ".github/workflows/quality.yml",
            ("jobs", "bootstrap", "services", "postgres", "image"),
        ),
    }
    images = []
    for name, keys in files.values():
        value = yaml.safe_load((ROOT / name).read_text(encoding="utf-8"))
        for key in keys:
            value = value[key]
        images.append(value)
    assert len(set(images)) == 1, "Developer, test and CI PostgreSQL pins must agree"
    version = re.fullmatch(r"postgres:18\.([0-9]+)@sha256:[a-f0-9]{64}", images[0])
    assert version is not None, "Official PostgreSQL18 image must be digest pinned"
    assert actual == 180000 + int(version[1]), "Running PostgreSQL does not match the intended pin"
