from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

type Sessions = async_sessionmaker[AsyncSession]


def build_engine(database_url: str, *, pool_size: int = 5) -> AsyncEngine:
    url = make_url(database_url)
    if url.get_backend_name() not in {"postgres", "postgresql"}:
        raise ValueError("Countersign requires a Postgres database URL")
    # Hosted session URLs use libpq's sslmode query parameter. asyncpg uses ssl.
    if sslmode := url.query.get("sslmode"):
        url = url.difference_update_query(["sslmode"]).update_query_dict({"ssl": sslmode})
    return create_async_engine(
        url.set(drivername="postgresql+asyncpg"),
        connect_args={"timeout": 5, "command_timeout": 15},
        pool_pre_ping=True,
        pool_size=pool_size,
        max_overflow=5,
        pool_timeout=10,
        hide_parameters=True,
    )


def build_sessions(engine: AsyncEngine) -> Sessions:
    return async_sessionmaker(engine, expire_on_commit=False)
