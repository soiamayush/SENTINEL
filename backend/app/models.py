"""ORM models. A single `Incident` table captures every analysed frame."""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import JSON, DateTime, Float, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Incident(Base):
    __tablename__ = "incidents"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, index=True)
    source: Mapped[str] = mapped_column(String(64), default="upload", index=True)
    camera_id: Mapped[str] = mapped_column(String(64), default="CAM-01", index=True)

    width: Mapped[int] = mapped_column(Integer)
    height: Mapped[int] = mapped_column(Integer)

    faces_detected: Mapped[int] = mapped_column(Integer, default=0)
    motion_score: Mapped[float] = mapped_column(Float, default=0.0)
    brightness: Mapped[float] = mapped_column(Float, default=0.0)
    sharpness: Mapped[float] = mapped_column(Float, default=0.0)
    edge_density: Mapped[float] = mapped_column(Float, default=0.0)

    threat_level: Mapped[str] = mapped_column(String(16), default="info", index=True)
    summary: Mapped[str] = mapped_column(Text, default="")
    recommendation: Mapped[str] = mapped_column(Text, default="")
    llm_provider: Mapped[str] = mapped_column(String(32), default="rules")

    detections: Mapped[list] = mapped_column(JSON, default=list)
    annotated_image: Mapped[str | None] = mapped_column(Text, nullable=True)
