FROM python:3.12-slim AS build
COPY --from=ghcr.io/astral-sh/uv:0.10.12 /uv /usr/local/bin/uv
WORKDIR /app
ENV UV_PYTHON_DOWNLOADS=never
COPY pyproject.toml .python-version ./
RUN uv sync --no-dev

FROM python:3.12-slim
WORKDIR /app
ENV PATH="/app/.venv/bin:${PATH}" PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
RUN useradd --create-home --uid 10001 countersign
COPY --from=build /app/.venv .venv
COPY apps/api apps/api
COPY apps/worker apps/worker
COPY packages packages
COPY infra infra
COPY alembic.ini ./
USER countersign
CMD ["sh", "infra/start-api.sh"]
