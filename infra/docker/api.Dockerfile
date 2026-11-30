# Lumen demo image: API, detection worker, migrations, seed jobs and heartbeat (one image, the
# command differs per service in infra/compose/demo.yaml). Synthetic lab demo only.
# Dependencies come from the locked set (`uv sync --locked`); no secrets are baked in and nothing
# here opens a capture interface. Base images are pinned by digest (same pins as the appliance).
FROM ghcr.io/astral-sh/uv:0.13.7@sha256:96f40d3904aad8d0bd010539001d36c8e2188b981e1334471a90c4a1d93bb490 AS uv
FROM python:3.13.18-slim-trixie@sha256:e48f59cdba69a3cbd9ed2cf0f348d90d45a8d350d98134cf1070bc106ee9ed90 AS build
COPY --from=uv /uv /usr/local/bin/uv
WORKDIR /app
ENV UV_PYTHON_DOWNLOADS=never UV_LINK_MODE=copy
COPY pyproject.toml uv.lock .python-version ./
COPY apps/api/ apps/api/
COPY apps/forwarder/ apps/forwarder/
COPY packages/contracts/ packages/contracts/
COPY packages/runtime/ packages/runtime/
RUN test ! -e .env \
    && uv sync --locked --all-packages --no-dev --no-editable --python /usr/local/bin/python --no-cache

FROM python:3.13.18-slim-trixie@sha256:e48f59cdba69a3cbd9ed2cf0f348d90d45a8d350d98134cf1070bc106ee9ed90
WORKDIR /app
COPY --from=build /app/.venv /app/.venv
COPY AGENTS.md uv.lock pyproject.toml ./
COPY apps/forwarder/pyproject.toml apps/forwarder/pyproject.toml
COPY apps/api/alembic.ini apps/api/alembic.ini
COPY apps/api/alembic/ apps/api/alembic/
COPY scripts/__init__.py scripts/demo_scenario.py scripts/demo_init_secrets.py scripts/demo_heartbeat.py scripts/
# Secrets and generated sign-in values live only in named volumes mounted at these two paths. The
# settings loader reads /app/.env, which links into the secrets volume (dangling until mounted).
RUN mkdir -p /run/lumen-secrets /app/data/generated \
    && chown 65532:65532 /run/lumen-secrets /app/data /app/data/generated \
    && ln -s /run/lumen-secrets/lab.env /app/.env
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH=/app/.venv/bin:$PATH \
    LUMEN_LAB_CONTAINER=lumen-demo \
    AI_ENABLED=false \
    DEMO_MODE=true \
    SESSION_COOKIE_SECURE=false \
    LOG_LEVEL=INFO
USER 65532:65532
EXPOSE 8000
CMD ["uvicorn", "lumen_api.main:app", "--host", "0.0.0.0", "--port", "8000", "--no-proxy-headers", "--no-access-log"]
