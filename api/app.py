"""FastAPI application factory and ASGI entry point."""

from __future__ import annotations

import os
from contextlib import asynccontextmanager
from pathlib import Path
from typing import AsyncGenerator

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from api.auth import auth_router
from api.database import init_db
from api.routes import router

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "api" / "data"
DEFAULT_CORS_ORIGINS = (
    "http://localhost:5173",
    "http://127.0.0.1:5173",
)


def _allowed_origins() -> list[str]:
    configured = os.environ.get("WATTWISE_CORS_ORIGINS")
    if configured is None:
        return list(DEFAULT_CORS_ORIGINS)
    return [origin.strip() for origin in configured.split(",") if origin.strip()]


def create_app() -> FastAPI:
    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncGenerator[None, None]:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        init_db()
        yield

    application = FastAPI(
        title="WattWise AI API",
        version="2.0.0",
        description=(
            "Historical CEEW feeder analytics and authenticated, source-isolated "
            "personal energy data."
        ),
        lifespan=lifespan,
    )

    @application.get("/health", tags=["health"])
    def health() -> dict[str, str]:
        return {"status": "ok"}

    application.add_middleware(
        CORSMiddleware,
        allow_origins=_allowed_origins(),
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    application.include_router(auth_router)
    application.include_router(router)
    application.mount(
        "/reports/figures",
        StaticFiles(directory=ROOT / "reports" / "figures"),
        name="eda-figures",
    )
    return application


app = create_app()
