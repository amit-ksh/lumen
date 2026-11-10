"""Failure diagnostics must not render even ephemeral synthetic credentials."""

import pytest

pytestmark = pytest.mark.postgres


def test_auth_environment_diagnostics_hide_password_and_hash(auth_env):
    rendered = repr(auth_env)
    if auth_env.passphrase in rendered or auth_env.encoded in rendered:
        pytest.fail(
            "Test environment diagnostics exposed private authentication fields", pytrace=False
        )
