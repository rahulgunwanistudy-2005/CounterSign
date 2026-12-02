import asyncio
import logging
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Literal

from fastapi import FastAPI
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy.exc import SQLAlchemyError

from apps.worker.main import run_worker
from packages.storage.database import build_engine
from packages.storage.outbox import probe_status


class Health(BaseModel):
    service: Literal["countersign-api"] = "countersign-api"
    status: Literal["ok"] = "ok"


class Readiness(BaseModel):
    status: Literal["ready", "unavailable"]
    worker_probe: Literal["missing", "pending", "processed", "unknown"]


def create_app(database_url: str | None, *, run_embedded_worker: bool = False) -> FastAPI:
    engine = build_engine(database_url) if database_url else None

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        stop = asyncio.Event()
        worker = None
        if run_embedded_worker and engine is not None:
            worker = asyncio.create_task(run_worker(engine, stop))
        try:
            yield
        finally:
            stop.set()
            try:
                if worker is not None:
                    await worker
            finally:
                if engine is not None:
                    await engine.dispose()

    app = FastAPI(title="CounterSign API", version="0.1.0", lifespan=lifespan)

    @app.get("/", include_in_schema=False)
    @app.get("/health")
    async def health() -> Health:
        return Health()

    @app.get("/ready", response_model=Readiness, responses={503: {"model": Readiness}})
    async def readiness() -> Readiness | JSONResponse:
        try:
            if engine is not None:
                return Readiness(status="ready", worker_probe=await probe_status(engine))
        except (SQLAlchemyError, OSError, TimeoutError) as exc:
            logging.getLogger(__name__).warning(
                "Database readiness failed (%s)", type(exc).__name__
            )
        body = Readiness(status="unavailable", worker_probe="unknown")
        return JSONResponse(status_code=503, content=body.model_dump())

    return app


def app_from_environment() -> FastAPI:
    return create_app(
        os.environ.get("DATABASE_URL"),
        run_embedded_worker=os.environ.get("RUN_EMBEDDED_WORKER") == "1",
    )
