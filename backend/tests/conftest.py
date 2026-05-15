"""Test fixtures: isolated SQLite per test session + ASGI client."""

from __future__ import annotations

import os
import sys
from pathlib import Path

# Use an in-memory-like, isolated DB before app imports.
os.environ.setdefault("DATABASE_URL", "sqlite+aiosqlite:///./test_sentinel.db")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from app.db import engine, init_db
from app.main import app


@pytest_asyncio.fixture(scope="session", autouse=True)
async def _setup_db():
    db_path = Path("test_sentinel.db")
    if db_path.exists():
        db_path.unlink()
    await init_db()
    yield
    await engine.dispose()
    if db_path.exists():
        try:
            db_path.unlink()
        except PermissionError:
            pass


@pytest_asyncio.fixture
async def client() -> AsyncClient:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as c:
        yield c


@pytest.fixture
def sample_jpeg() -> bytes:
    import cv2
    import numpy as np

    img = np.zeros((240, 320, 3), dtype=np.uint8)
    cv2.rectangle(img, (40, 40), (280, 200), (180, 180, 180), -1)
    cv2.circle(img, (160, 120), 40, (50, 50, 50), -1)
    ok, buf = cv2.imencode(".jpg", img)
    assert ok
    return buf.tobytes()
