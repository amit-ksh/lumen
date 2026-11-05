"""Runtime entry point. Offline schema generation imports the configuration-free factory."""

from fastapi import FastAPI
from sqlalchemy.engine import Engine

from mediguard_api.factory import create_app as configured_app
from mediguard_api.settings import Settings, get_settings


def create_app(settings: Settings | None = None, *, engine: Engine | None = None) -> FastAPI:
    return configured_app(settings or get_settings(), engine=engine)


app = create_app()
