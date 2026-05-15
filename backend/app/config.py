"""Runtime configuration loaded from environment variables.

Keeping all knobs centralised here makes it easy to swap SQLite for Postgres,
disable the LLM, or tighten CORS in a production deployment.
"""

from __future__ import annotations

from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "Sentinel Vision"
    api_prefix: str = "/api"
    cors_origins: list[str] = Field(
        default_factory=lambda: [
            "http://localhost:5173",
            "http://127.0.0.1:5173",
        ]
    )

    # Async SQLAlchemy URL. Swap to postgresql+asyncpg://... in prod.
    database_url: str = "sqlite+aiosqlite:///./sentinel.db"

    # LLM integration (Google Gemini). Provide GEMINI_API_KEY to enable;
    # otherwise a deterministic rule-based generator is used so the portal
    # still works fully offline.
    gemini_api_key: str | None = None
    gemini_base_url: str = "https://generativelanguage.googleapis.com/v1beta"
    gemini_model: str = "gemini-2.5-flash"
    llm_timeout_seconds: float = 15.0

    # Vision tuning
    max_image_side: int = 1600
    motion_min_area: int = 2500

    # Optional: directory of built frontend assets to serve from FastAPI.
    # If unset, the app auto-detects ../frontend/dist relative to the repo.
    static_dir: str | None = None


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
