"""FastAPI application entrypoint for GSTRecon local backend."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager

import uvicorn
from fastapi import Depends, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api import (
    businesses,
    dashboard,
    discrepancies,
    invoices,
    jobs,
    reconciliation,
    reports,
    settings as settings_api,
    statements,
    system,
    transactions,
)
from app.api.deps import require_local_auth
from app.core.config import APP_NAME, APP_VERSION, settings
from app.core.logging_config import setup_logging
from app.database.migrations import run_migrations
from app.database.session import dispose_engine, init_engine
from app.workers.job_queue import job_manager

logger = logging.getLogger("gstrecon.main")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    settings.ensure_directories()
    setup_logging(settings.logs_dir)
    engine = init_engine(settings.db_path)
    run_migrations(engine)
    job_manager.recover_interrupted_jobs()
    logger.info("%s v%s backend started on %s:%s", APP_NAME, APP_VERSION, settings.host, settings.port)
    try:
        yield
    finally:
        logger.info("Shutting down %s backend...", APP_NAME)
        job_manager.shutdown(wait=False)
        dispose_engine()


def create_app() -> FastAPI:
    app = FastAPI(
        title=f"{APP_NAME} Local API",
        version=APP_VERSION,
        description="Offline-first Automated Invoice & GST Reconciliation local backend service.",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.allowed_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
        allow_headers=["Content-Type", "X-GSTRecon-Token", "Accept"],
    )

    @app.middleware("http")
    async def add_security_headers(request: Request, call_next):
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        # Allow PDF preview iframe strictly from same local origin
        if request.url.path.endswith("/file"):
            response.headers["X-Frame-Options"] = "SAMEORIGIN"
        else:
            response.headers["X-Frame-Options"] = "DENY"
        return response

    @app.exception_handler(Exception)
    async def safe_global_exception_handler(_request: Request, exc: Exception):
        logger.exception("Unhandled backend exception: %s", exc)
        return JSONResponse(
            status_code=500,
            content={"detail": "An unexpected internal error occurred. Check local logs for details."},
        )

    auth_deps = [Depends(require_local_auth)]
    api_prefix = "/api/v1"

    app.include_router(system.router, prefix=api_prefix)
    app.include_router(businesses.router, prefix=api_prefix, dependencies=auth_deps)
    app.include_router(invoices.router, prefix=api_prefix, dependencies=auth_deps)
    app.include_router(statements.router, prefix=api_prefix, dependencies=auth_deps)
    app.include_router(transactions.router, prefix=api_prefix, dependencies=auth_deps)
    app.include_router(reconciliation.router, prefix=api_prefix, dependencies=auth_deps)
    app.include_router(discrepancies.router, prefix=api_prefix, dependencies=auth_deps)
    app.include_router(dashboard.router, prefix=api_prefix, dependencies=auth_deps)
    app.include_router(jobs.router, prefix=api_prefix, dependencies=auth_deps)
    app.include_router(reports.router, prefix=api_prefix, dependencies=auth_deps)
    app.include_router(settings_api.router, prefix=api_prefix, dependencies=auth_deps)

    return app


app = create_app()


if __name__ == "__main__":
    # Enforce localhost-only binding for desktop security
    bind_host = settings.host if settings.host in ("127.0.0.1", "localhost", "::1") else "127.0.0.1"
    uvicorn.run(app, host=bind_host, port=settings.port, log_level="info")
