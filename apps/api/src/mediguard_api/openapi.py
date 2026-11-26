"""Reviewed browser eligibility derived from the actual authorization dependency tree."""

from collections.abc import Iterator
from typing import Any

from fastapi import APIRouter
from fastapi.dependencies.models import Dependant
from fastapi.routing import APIRoute

from mediguard_api.ai.workflow import prepare_assistance, prepare_poll
from mediguard_api.auth.dependencies import authenticated

# Pre-session routes the browser client may call (ADR-0052): no cookie, Origin-checked.
PUBLIC_BROWSER_ROUTES = {
    ("/api/v1/auth/login", "POST"),
    ("/api/v1/auth/mfa/verify", "POST"),
    ("/api/v1/auth/mfa/challenge/enrollment", "POST"),
    ("/api/v1/auth/mfa/challenge/enrollment/confirm", "POST"),
    ("/api/v1/auth/oidc/start", "POST"),
    ("/api/v1/auth/oidc/providers", "GET"),
}
# Browser-navigation callbacks: authenticated by single-use state plus a binding cookie.
PUBLIC_REDIRECT_PATHS = {"/api/v1/auth/oidc/callback"}
SESSION_ESTABLISHING = {
    "/api/v1/auth/login",
    "/api/v1/auth/me",
    "/api/v1/auth/rotate-session",
    "/api/v1/auth/mfa/verify",
    "/api/v1/auth/mfa/challenge/enrollment/confirm",
}


def dependencies(root: Dependant) -> Iterator[Any]:
    yield root.call
    for dependency in root.dependencies:
        yield from dependencies(dependency)


def mark_client_operations(router: APIRouter) -> None:
    for route in router.routes:
        if not isinstance(route, APIRoute) or not route.include_in_schema:
            continue
        cookie = any(
            call in (authenticated, prepare_assistance, prepare_poll)
            for call in dependencies(route.dependant)
        )
        methods = route.methods or {"GET"}
        public = any(
            route.path == path and methods == {method} for path, method in PUBLIC_BROWSER_ROUTES
        )
        browser = cookie or public
        effect = (
            "clear"
            if route.path == "/api/v1/auth/logout"
            else "establish"
            if route.path in SESSION_ESTABLISHING
            else "none"
        )
        route.openapi_extra = {
            **(route.openapi_extra or {}),
            "x-mediguard-client": {
                "browser": browser,
                "csrf": cookie and not methods.issubset({"GET", "HEAD", "OPTIONS"}),
                "session": effect if browser else "none",
            },
        }
