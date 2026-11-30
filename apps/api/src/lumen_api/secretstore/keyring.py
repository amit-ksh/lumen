"""Current plus one previous key with an explicit grace deadline."""

from collections.abc import Callable
from datetime import UTC, datetime

MIN_KEY_BYTES = 32


class KeyRing:
    """Never exposes key material through repr, str or errors."""

    def __init__(
        self,
        current: str,
        previous: str | None = None,
        previous_until: datetime | None = None,
        *,
        clock: Callable[[], datetime] | None = None,
        label: str = "Key",
    ) -> None:
        if len(current.encode("utf-8")) < MIN_KEY_BYTES:
            raise ValueError(f"{label} is missing or too short")
        if (previous is None) != (previous_until is None):
            raise ValueError(f"{label} previous key and grace deadline must be set together")
        if previous is not None:
            if len(previous.encode("utf-8")) < MIN_KEY_BYTES:
                raise ValueError(f"{label} previous key is too short")
            if previous == current:
                raise ValueError(f"{label} previous key must differ from the current key")
        if previous_until is not None and previous_until.tzinfo is None:
            raise ValueError(f"{label} grace deadline must include a time zone")
        self._current = current.encode("utf-8")
        self._previous = previous.encode("utf-8") if previous is not None else None
        self._until = previous_until
        self._clock = clock or (lambda: datetime.now(UTC))

    @property
    def current(self) -> bytes:
        return self._current

    @property
    def previous_active(self) -> bool:
        return (
            self._previous is not None and self._until is not None and self._clock() < self._until
        )

    def keys(self) -> tuple[bytes, ...]:
        """Current key first; the previous key only inside its grace period."""
        if self.previous_active and self._previous is not None:
            return (self._current, self._previous)
        return (self._current,)

    def __repr__(self) -> str:
        return "KeyRing(<redacted>)"

    __str__ = __repr__
