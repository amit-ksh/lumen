FROM ghcr.io/astral-sh/uv:0.13.7@sha256:96f40d3904aad8d0bd010539001d36c8e2188b981e1334471a90c4a1d93bb490 AS uv
FROM python:3.13.18-slim-trixie@sha256:e48f59cdba69a3cbd9ed2cf0f348d90d45a8d350d98134cf1070bc106ee9ed90
COPY --from=uv /uv /usr/local/bin/uv
WORKDIR /workspace
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_PYTHON_DOWNLOADS=never \
    UV_LINK_MODE=copy \
    APP_ENV=test \
    AI_ENABLED=false \
    PATH=/workspace/.venv/bin:$PATH
COPY pyproject.toml uv.lock .python-version AGENTS.md ./
COPY apps/api/ apps/api/
COPY apps/forwarder/ apps/forwarder/
COPY packages/contracts/ packages/contracts/
COPY packages/runtime/ packages/runtime/
COPY scripts/ scripts/
COPY tests/ tests/
COPY data/fixtures/ data/fixtures/
COPY infra/zeek/ infra/zeek/
RUN test ! -e .env && test ! -e .git && test ! -e data/generated && test ! -e artifacts
RUN /usr/local/bin/python -c "import sys; assert sys.version_info[:3] == (3, 13, 18)" \
    && uv sync --locked --all-packages --python /usr/local/bin/python --no-cache
USER 65534:65534
CMD ["python", "-m", "pytest", "packages/contracts/tests/test_fixture_catalog.py", "tests/integration/test_pipeline_capacity.py", "tests/integration/test_forwarder_storage.py", "--require-postgres", "-q", "-s", "-p", "no:cacheprovider"]
