import base64
import secrets
from uuid import uuid4

import pytest
from argon2 import PasswordHasher, extract_parameters
from argon2.low_level import Type
from mediguard_api.auth.passwords import Passwords
from mediguard_api.auth.proofs import SessionProofs
from mediguard_api.errors import ApiError


def test_session_proofs_bind_routing_secret_and_csrf_domains() -> None:
    proof = SessionProofs(secrets.token_hex(32))
    tenant, session = uuid4(), uuid4()
    first, second = proof.issue(tenant, session), proof.issue(tenant, session)
    assert first != second
    assert proof.locate(first).tenant_id == tenant
    assert proof.locate(first).session_id == session
    assert proof.stored_hash(first) != proof.stored_hash(second)
    assert proof.check_csrf(first, proof.csrf(first))
    assert not proof.check_csrf(second, proof.csrf(first))
    data = bytearray(base64.urlsafe_b64decode(first[3:]))
    data[:16] = uuid4().bytes
    altered = "v1." + base64.urlsafe_b64encode(data).decode()
    assert proof.locate(altered) is None
    assert SessionProofs(secrets.token_hex(32)).locate(first) is None


@pytest.mark.parametrize("value", ["", "untrusted", "v1." + "A" * 129, "v1." + "☃" * 128])
def test_malformed_cookie_is_rejected(value: str) -> None:
    assert SessionProofs(secrets.token_hex(32)).locate(value) is None


def test_argon2id_profile_verification_and_rehash() -> None:
    passwords = Passwords()
    value = secrets.token_urlsafe(24)
    encoded = passwords.hash(value)
    parameters = extract_parameters(encoded)
    assert parameters.type is Type.ID
    assert parameters.memory_cost == 65_536 and parameters.time_cost == 3
    assert passwords.verify(value, encoded)
    assert not passwords.verify(value + "wrong", encoded)
    assert not passwords.verify(value, None)
    assert not passwords.verify(value, "malformed-hash")
    legacy = PasswordHasher(time_cost=1, memory_cost=8192, parallelism=1).hash(value)
    assert passwords.verify(value, legacy) and passwords.needs_rehash(legacy)


def test_excessive_hash_parameters_use_dummy_without_expensive_work(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    passwords = Passwords()
    value = secrets.token_urlsafe(24)
    encoded = passwords.hash(value).replace("m=65536", "m=99999999")
    observed = []

    def verify(self, target, supplied):
        observed.append(target)
        return False

    monkeypatch.setattr(PasswordHasher, "verify", verify)
    assert not passwords.verify(value, encoded)
    assert len(observed) == 1 and "m=99999999" not in observed[0]


def test_expensive_password_work_has_a_concurrency_budget() -> None:
    passwords = Passwords()
    assert passwords._slots.acquire(blocking=False)
    assert passwords._slots.acquire(blocking=False)
    try:
        with pytest.raises(ApiError) as error:
            passwords.hash(secrets.token_urlsafe(24))
        assert error.value.status == 429
    finally:
        passwords._slots.release()
        passwords._slots.release()
