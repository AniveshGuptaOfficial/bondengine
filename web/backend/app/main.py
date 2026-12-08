"""FastAPI application for the BondEngine web calculator."""

from __future__ import annotations

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
SRC = REPO_ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from bondengine.validation import BondEngineError

from .schemas import (
    CalculateRequest,
    CalculateResponse,
    HealthResponse,
    ScheduleRequest,
    ScheduleResponse,
)
from .service import calculate, schedule

VERSION = "1.0.0"

app = FastAPI(
    title="BondEngine API",
    version=VERSION,
    description=(
        "High-precision fixed-rate bond pricing, yield solving, risk, "
        "schedules, and chart-ready series."
    ),
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:4173",
        "http://127.0.0.1:4173",
    ],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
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


@app.get("/", include_in_schema=False)
def root() -> dict[str, str]:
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
