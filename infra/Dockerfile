FROM python:3.12-slim AS build
COPY --from=ghcr.io/astral-sh/uv:0.10.12 /uv /usr/local/bin/uv
WORKDIR /app
ENV UV_PYTHON_DOWNLOADS=never UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy
COPY pyproject.toml uv.lock .python-version ./
RUN uv sync --locked --no-dev

FROM python:3.12-slim
WORKDIR /app
ENV PATH="/app/.venv/bin:${PATH}" PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
RUN useradd --create-home --uid 10001 countersign
COPY --from=build /app/.venv .venv
COPY alembic.ini ./
COPY packages packages
COPY integrations integrations
COPY infra infra
COPY tools tools
COPY apps/api apps/api
COPY apps/worker apps/worker
COPY apps/shopper_agent apps/shopper_agent
USER countersign
CMD ["sh", "infra/start-api.sh"]
