"""Process/dependency smoke endpoints; domain API is not implemented yet."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Literal

from fastapi import FastAPI
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from mediguard_api.db import MIGRATION_HEAD, database_engine
from mediguard_api.settings import get_settings


class Health(BaseModel):
    status: Literal["ok", "not_ready"]
    stage: Literal["schema"] = "schema"


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    app.state.engine = (
        database_engine(settings.database_url.get_secret_value()) if settings.database_url else None
    )
    yield
    if app.state.engine is not None:
        app.state.engine.dispose()


app = FastAPI(title="MediGuard API", version="0.0.0", lifespan=lifespan)


@app.get("/health/live", response_model=Health)
def live() -> Health:
    return Health(status="ok")


@app.get("/health/ready", response_model=Health, responses={503: {"model": Health}})
def ready() -> Health | JSONResponse:
    engine = app.state.engine
    if engine is None:
        return JSONResponse(status_code=503, content=Health(status="not_ready").model_dump())
    try:
        with engine.connect() as connection:
            heads = list(
                connection.execute(text("SELECT version_num FROM alembic_version")).scalars()
            )
            if heads != [MIGRATION_HEAD]:
                return JSONResponse(
                    status_code=503, content=Health(status="not_ready").model_dump()
                )
    except SQLAlchemyError:
        return JSONResponse(status_code=503, content=Health(status="not_ready").model_dump())
    return Health(status="ok")
