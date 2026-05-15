"""FastAPI entrypoint for the Sentinel Vision portal."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.config import get_settings
from app.db import init_db
from app.routers import incidents, video, ws

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

settings = get_settings()


@asynccontextmanager
async def lifespan(_: FastAPI):
    await init_db()
    yield


app = FastAPI(
    title=settings.app_name,
    description=(
        "AI-driven surveillance operations portal. Ingests frames, runs an OpenCV "
        "pipeline (faces, motion, scene metrics), passes the structured signals to "
        "an LLM (or rule-based fallback) for a threat assessment, persists every "
        "incident, and streams updates to dashboards over WebSocket."
    ),
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(incidents.router, prefix=settings.api_prefix)
app.include_router(video.router, prefix=settings.api_prefix)
app.include_router(ws.router)


@app.get("/health", tags=["meta"])
def health() -> dict:
    return {
        "status": "ok",
        "app": settings.app_name,
        "llm_enabled": bool(settings.gemini_api_key),
        "llm_model": settings.gemini_model if settings.gemini_api_key else "rules",
    }


def _resolve_static_dir() -> Path | None:
    if settings.static_dir:
        p = Path(settings.static_dir)
        return p if p.is_dir() else None
    candidate = Path(__file__).resolve().parent.parent.parent / "frontend" / "dist"
    return candidate if candidate.is_dir() else None


_static = _resolve_static_dir()
if _static is not None:
    app.mount("/", StaticFiles(directory=_static, html=True), name="frontend")
