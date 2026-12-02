import os

from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine


def require_database_url() -> str:
    if url := os.environ.get("DATABASE_URL"):
        return url
    raise RuntimeError("Set DATABASE_URL before running a database command")


def build_engine(database_url: str) -> AsyncEngine:
    url = make_url(database_url)
    if url.get_backend_name() not in {"postgres", "postgresql"}:
        raise ValueError("CounterSign requires a Postgres database URL")
    # Supabase session URLs use libpq's sslmode query parameter. asyncpg uses ssl.
    if sslmode := url.query.get("sslmode"):
        url = url.difference_update_query(["sslmode"]).update_query_dict({"ssl": sslmode})
    return create_async_engine(
        url.set(drivername="postgresql+asyncpg"),
        connect_args={"timeout": 3, "command_timeout": 5},
        pool_pre_ping=True,
        pool_size=2,
        max_overflow=2,
        pool_timeout=3,
        hide_parameters=True,
    )
