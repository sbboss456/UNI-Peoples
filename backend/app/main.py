"""FastAPI application entry point for University Student Networking & Outreach Agent."""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings
from app.db.database import init_db
from app.routers import configs, dashboard, exports, integrations, leads, privacy, research, universities


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="University Student Networking & Outreach Agent API",
        version="0.1.0",
        description="Privacy-by-design public student discovery, verification, scoring, deduplication, and outreach drafting API.",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(dashboard.router)
    app.include_router(universities.router)
    app.include_router(configs.router)
    app.include_router(research.router)
    app.include_router(leads.router)
    app.include_router(exports.router)
    app.include_router(integrations.router)
    app.include_router(privacy.router)

    @app.get("/api/health")
    def health() -> dict[str, str]:
        return {"status": "ok", "service": "uni-outreach-agent"}

    return app


app = create_app()
