"""Reviewed browser eligibility derived from the actual authorization dependency tree."""

from collections.abc import Iterator
from typing import Any

from fastapi import APIRouter
from fastapi.dependencies.models import Dependant
from fastapi.routing import APIRoute

from mediguard_api.ai.workflow import prepare_assistance
from mediguard_api.auth.dependencies import authenticated


def dependencies(root: Dependant) -> Iterator[Any]:
    yield root.call
    for dependency in root.dependencies:
        yield from dependencies(dependency)


def mark_client_operations(router: APIRouter) -> None:
    for route in router.routes:
        if not isinstance(route, APIRoute) or not route.include_in_schema:
            continue
        cookie = any(
            call in (authenticated, prepare_assistance) for call in dependencies(route.dependant)
        )
        methods = route.methods or {"GET"}
        login = route.path == "/api/v1/auth/login" and methods == {"POST"}
        browser = cookie or login
        effect = (
            "clear"
            if route.path == "/api/v1/auth/logout"
            else "establish"
            if route.path
            in {"/api/v1/auth/login", "/api/v1/auth/me", "/api/v1/auth/rotate-session"}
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
