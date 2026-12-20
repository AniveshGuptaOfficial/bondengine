"""FastAPI application for the BondEngine web calculator."""

from __future__ import annotations

import asyncio
import contextlib
import logging
import os
import sys
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
SRC = REPO_ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from bondengine.validation import BondEngineError

from .keepalive import (
    keepalive_interval_seconds,
    resolve_keepalive_url,
    run_keepalive,
)
from .schemas import (
    CalculateRequest,
    CalculateResponse,
    HealthResponse,
    ScheduleRequest,
    ScheduleResponse,
)
from .service import calculate, schedule

logger = logging.getLogger(__name__)
VERSION = "1.0.0"

DEV_ORIGINS = [
    "http://localhost:5173",
    "http://127.0.0.1:5173",
    "http://localhost:4173",
    "http://127.0.0.1:4173",
]


def _resolve_frontend_dir(static_dir: Path | None) -> Path | None:
    if static_dir is None:
        configured = os.environ.get("BONDENGINE_STATIC_DIR")
        candidate = (
            Path(configured)
            if configured
            else REPO_ROOT / "web" / "frontend" / "dist"
        )
    else:
        candidate = static_dir
    candidate = candidate.resolve()
    if not (candidate / "index.html").is_file():
        return None
    return candidate


@asynccontextmanager
async def _lifespan(app: FastAPI) -> AsyncIterator[None]:
    keepalive_url = resolve_keepalive_url()
    keepalive_task: asyncio.Task[None] | None = None
    stop_event = asyncio.Event()
    if keepalive_url is not None:
        interval = keepalive_interval_seconds()
        logger.info(
            "Render keep-alive enabled for %s every %ss",
            keepalive_url,
            interval,
        )
        keepalive_task = asyncio.create_task(
            run_keepalive(
                keepalive_url,
                interval_seconds=interval,
                stop_event=stop_event,
            ),
            name="bondengine-keepalive",
        )
    try:
        yield
    finally:
        if keepalive_task is not None:
            stop_event.set()
            keepalive_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await keepalive_task


def create_app(static_dir: Path | None = None) -> FastAPI:
    """Create the API app, optionally serving a built frontend bundle."""
    app = FastAPI(
        title="BondEngine API",
        version=VERSION,
        lifespan=_lifespan,
        description=(
            "High-precision fixed-rate bond pricing, yield solving, risk, "
            "schedules, and chart-ready series."
        ),
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=DEV_ORIGINS,
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    frontend_dir = _resolve_frontend_dir(static_dir)
    if frontend_dir is not None:
        assets_dir = frontend_dir / "assets"
        if assets_dir.is_dir():
            app.mount(
                "/assets",
                StaticFiles(directory=assets_dir),
                name="assets",
            )

    @app.exception_handler(BondEngineError)
    async def bond_engine_error_handler(
        request: Request, exc: BondEngineError
    ) -> JSONResponse:
        return JSONResponse(status_code=400, content={"detail": str(exc)})

    @app.exception_handler(ValueError)
    async def value_error_handler(
        request: Request, exc: ValueError
    ) -> JSONResponse:
        return JSONResponse(status_code=400, content={"detail": str(exc)})

    @app.exception_handler(TypeError)
    async def type_error_handler(
        request: Request, exc: TypeError
    ) -> JSONResponse:
        return JSONResponse(status_code=400, content={"detail": str(exc)})

    @app.get("/", include_in_schema=False, response_model=None)
    def root() -> FileResponse | dict[str, str]:
        if frontend_dir is not None:
            return FileResponse(frontend_dir / "index.html")
        return {
            "name": "BondEngine API",
            "version": VERSION,
            "docs": "/docs",
            "health": "/api/v1/health",
        }

    @app.get("/api/v1/health", response_model=HealthResponse)
    def health() -> HealthResponse:
        return HealthResponse(status="ok", version=VERSION)

    @app.post("/api/v1/calculate", response_model=CalculateResponse)
    def calculate_bond(request: CalculateRequest) -> CalculateResponse:
        return calculate(request)

    @app.post("/api/v1/schedule", response_model=ScheduleResponse)
    def calculate_schedule(
        request: ScheduleRequest,
    ) -> ScheduleResponse:
        return schedule(request)

    if frontend_dir is not None:

        @app.get("/{full_path:path}", include_in_schema=False)
        def frontend(full_path: str) -> FileResponse:
            if (
                full_path == "api"
                or full_path.startswith("api/")
                or full_path in {"docs", "redoc", "openapi.json"}
                or full_path.startswith(("docs/", "redoc/"))
            ):
                raise HTTPException(status_code=404, detail="Not Found")

            candidate = (frontend_dir / full_path).resolve()
            if (
                candidate.is_relative_to(frontend_dir)
                and candidate.is_file()
            ):
                return FileResponse(candidate)

            if "." in Path(full_path).name:
                raise HTTPException(status_code=404, detail="Not Found")

            return FileResponse(frontend_dir / "index.html")

    return app


app = create_app()
