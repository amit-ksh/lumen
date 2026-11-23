import secrets
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from mediguard_api.auth.proofs import SessionProofs
from mediguard_api.main import create_app
from mediguard_api.secretstore import KeyRing
from mediguard_api.sensors.proofs import SensorProofs
from mediguard_api.settings import Settings

NOW = datetime(2026, 11, 20, 12, 0, tzinfo=UTC)


class Clock:
    def __init__(self) -> None:
        self.now = NOW

    def __call__(self) -> datetime:
        return self.now


def test_keyring_grace_and_redaction() -> None:
    clock = Clock()
    ring = KeyRing("c" * 40, "p" * 40, NOW + timedelta(hours=1), clock=clock)
    assert ring.keys() == (b"c" * 40, b"p" * 40)
    clock.now = NOW + timedelta(hours=1)
    assert ring.keys() == (b"c" * 40,)
    assert "c" * 40 not in repr(ring) + str(ring)
    for args in [
        ("short",),
        ("c" * 40, "p" * 40),
        ("c" * 40, "c" * 40, NOW),
        ("c" * 40, "p" * 40, datetime(2030, 1, 1)),
        ("c" * 40, "tiny", NOW),
    ]:
        with pytest.raises(ValueError):
            KeyRing(*args)  # type: ignore[arg-type]


def test_sensor_token_survives_pepper_rotation_then_retirement_refuses() -> None:
    clock = Clock()
    old = secrets.token_hex(32)
    new = secrets.token_hex(32)
    tenant, sensor, credential = uuid4(), uuid4(), uuid4()
    before = SensorProofs(old)
    token = before.issue(tenant, sensor, credential)
    stored, key_id = before.stored_hash(token), before.key_id

    rotated = SensorProofs(new, old, NOW + timedelta(hours=24), clock=clock)
    assert rotated.locate(token) is not None
    assert (
        rotated.key_status(key_id) == "previous" and rotated.key_status(rotated.key_id) == "current"
    )
    assert rotated.verify_stored(token, key_id, stored)
    assert not rotated.verify_stored(token, key_id, "0" * 64)
    assert not rotated.verify_stored(token, None, stored)
    fresh = rotated.issue(tenant, sensor, credential)
    assert rotated.verify_stored(fresh, rotated.key_id, rotated.stored_hash(fresh))
    assert before.locate(fresh) is None  # the old pepper alone never learns new tokens

    clock.now = NOW + timedelta(hours=24)  # grace over
    assert rotated.locate(token) is None
    assert rotated.key_status(key_id) == "retired"
    assert not rotated.verify_stored(token, key_id, stored)
    assert SensorProofs(new).locate(token) is None  # configuration with no previous key


def test_session_secret_rotation_grace_and_retirement() -> None:
    clock = Clock()
    old, new = secrets.token_urlsafe(48), secrets.token_urlsafe(48)
    tenant, session = uuid4(), uuid4()
    before = SessionProofs(old)
    token = before.issue(tenant, session)
    stored, csrf = before.stored_hash(token), before.csrf(token)

    rotated = SessionProofs(new, old, NOW + timedelta(hours=1), clock=clock)
    assert rotated.locate(token) is not None and rotated.matches_stored(token, stored)
    assert rotated.check_csrf(token, csrf)
    fresh = rotated.issue(tenant, session)
    assert rotated.matches_stored(fresh, rotated.stored_hash(fresh))
    assert rotated.stored_hash_candidates(token)[1] == stored

    clock.now = NOW + timedelta(hours=2)
    assert rotated.locate(token) is None
    assert not rotated.matches_stored(token, stored)
    assert not rotated.check_csrf(token, csrf)
    assert rotated.locate(fresh) is not None


def test_health_and_openapi_do_not_expose_secrets() -> None:
    pepper, session, previous = (secrets.token_hex(32) for _ in range(3))
    settings = Settings(
        _env_file=None,
        app_env="test",
        session_secret=session,
        sensor_token_pepper=pepper,
        sensor_token_pepper_previous=previous,
        sensor_token_pepper_previous_until=datetime.now(UTC) + timedelta(hours=1),
        api_allowed_hosts=["testserver"],
    )
    app = create_app(settings)
    with TestClient(app) as client:
        text = ""
        for path in ["/health/live", "/health/ready", "/openapi.json"]:
            text += client.get(path).text
    for value in (pepper, session, previous):
        assert value not in text and value not in repr(app.state.sensor_proofs)
