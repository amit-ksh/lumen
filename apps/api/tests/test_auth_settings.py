import secrets

import pytest
from mediguard_api.settings import Settings
from pydantic import ValidationError


@pytest.mark.parametrize(
    "changes",
    [
        {"web_origin": "https://example.test/path"},
        # pragma: allowlist nextline secret -- rejected synthetic URL credential
        {"web_origin": "https://user:untrusted-sentinel@example.test"},
        {"web_origin": "null"},
        {"api_allowed_hosts": ["*"]},
        {"web_origin": "https://remote.test", "session_cookie_secure": False},
        {"app_env": "production", "web_origin": "http://remote.test"},
        {"session_ttl_seconds": 0},
    ],
)
def test_unsafe_auth_configuration_rejected_without_values(changes: dict) -> None:
    with pytest.raises(ValidationError) as error:
        Settings(_env_file=None, **changes)
    assert "untrusted-sentinel" not in str(error.value)


def test_config_validation_does_not_echo_short_secret() -> None:
    value = secrets.token_hex(8)
    with pytest.raises(ValidationError) as error:
        Settings(_env_file=None, session_secret=value)
    assert value not in str(error.value)
