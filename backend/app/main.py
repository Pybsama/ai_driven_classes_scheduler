"""API composition root: configuration, error mapping and routers only."""

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.routers import constraints, roster, runs, school
from app.core.config import settings
from app.core.errors import AppError
from app.worker.queue import get_queue

log = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_: FastAPI):
    queue = get_queue()
    try:
        queue.recover()
    except Exception:
        # The API should still start so /health can report; requests will surface the error.
        log.exception("Could not recover queued solver runs (is the database migrated?)")
    yield
    queue.shutdown()


app = FastAPI(title="AI-Driven Class Scheduler API", version="1.0.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in settings.cors_origins.split(",") if o.strip()],
    allow_methods=["*"],
    allow_headers=["Authorization", "Content-Type"],
    expose_headers=["Content-Disposition"],
)


@app.exception_handler(AppError)
async def app_error(_: Request, exc: AppError) -> JSONResponse:
    return JSONResponse(status_code=exc.status_code, content={"detail": exc.message, "errors": exc.details})


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "storage": settings.storage_backend, "worker": settings.worker_mode}


for module in (school, roster, constraints, runs):
    app.include_router(module.router)
