"""Bounded Argon2id work with no password/hash logging."""

import secrets
from collections.abc import Iterator
from contextlib import contextmanager
from threading import BoundedSemaphore

from argon2 import PasswordHasher, extract_parameters
from argon2.exceptions import InvalidHashError, VerificationError
from argon2.low_level import Type

from mediguard_api.errors import ApiError


class Passwords:
    def __init__(self) -> None:
        self.hasher = PasswordHasher(
            time_cost=3, memory_cost=65_536, parallelism=4, hash_len=32, salt_len=16, type=Type.ID
        )
        self._slots = BoundedSemaphore(2)
        self._dummy = self.hasher.hash(secrets.token_urlsafe(32))

    @contextmanager
    def _work(self) -> Iterator[None]:
        if not self._slots.acquire(blocking=False):
            raise ApiError(429, "password_work_busy", "Please retry shortly", retry_after=1)
        try:
            yield
        finally:
            self._slots.release()

    def hash(self, value: str) -> str:
        if not 12 <= len(value) <= 512 or len(value.encode("utf-8")) > 2048:
            raise ValueError("Password length is outside the supported bounds")
        with self._work():
            return self.hasher.hash(value)

    def verify(self, value: str, encoded: str | None) -> bool:
        target = encoded or self._dummy
        try:
            parameters = extract_parameters(target)
            if (
                parameters.type is not Type.ID
                or parameters.memory_cost > 262_144
                or parameters.time_cost > 5
                or parameters.parallelism > 8
                or parameters.hash_len > 64
                or parameters.salt_len > 64
            ):
                target = self._dummy
                encoded = None
        except (InvalidHashError, ValueError):
            target = self._dummy
            encoded = None
        with self._work():
            try:
                valid = self.hasher.verify(target, value)
            except (VerificationError, InvalidHashError, ValueError):
                return False
        return bool(encoded is not None and valid)

    def needs_rehash(self, encoded: str) -> bool:
        return self.hasher.check_needs_rehash(encoded)
