"""Build the optional external assistance provider; every other case yields no provider.

The only credential source is the explicit ``ai_key_ref`` resolved by the secret store.
Nothing here reads other environment variables, profiles, other repositories or stores.
"""

from pathlib import Path

import httpx

from mediguard_api.ai.provider import (
    READ_TIMEOUT_SECONDS,
    WORKER_DEADLINE_SECONDS,
    WORKER_READ_TIMEOUT_SECONDS,
    AssistProvider,
    ProviderError,
)
from mediguard_api.ai.review import ReviewError, verify_review
from mediguard_api.secretstore import SecretError, SecretResolver
from mediguard_api.settings import Settings


def build_provider(
    settings: Settings,
    *,
    resolver: SecretResolver | None = None,
    transport: httpx.AsyncBaseTransport | None = None,
    review_directory: Path | None = None,
    worker: bool = False,
) -> AssistProvider | None:
    """Return None for ``ai_provider == "none"`` without touching secrets or transports."""
    if settings.ai_provider == "none":
        return None
    try:
        if not settings.ai_enabled or not settings.ai_key_ref:
            raise ProviderError("invalid_configuration")
        verify_review(
            settings.ai_review_id,
            settings.ai_provider,
            settings.ai_model,
            directory=review_directory,
        )
        key = (resolver or SecretResolver()).resolve(settings.ai_key_ref)
    except (ReviewError, SecretError):
        raise ProviderError("invalid_configuration") from None
    assert settings.ai_model is not None
    deadline = WORKER_DEADLINE_SECONDS if worker else None
    read_timeout = WORKER_READ_TIMEOUT_SECONDS if worker else READ_TIMEOUT_SECONDS
    if settings.ai_provider == "gemini":
        from mediguard_api.ai.gemini import Gemini

        return Gemini(
            key,
            settings.ai_model,
            transport=transport,
            deadline=deadline,
            read_timeout=read_timeout,
        )
    from mediguard_api.ai.openai_responses import OpenAIResponses

    return OpenAIResponses(
        key, settings.ai_model, transport=transport, deadline=deadline, read_timeout=read_timeout
    )
