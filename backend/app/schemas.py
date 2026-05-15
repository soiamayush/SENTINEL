"""Pydantic schemas for request validation and JSON responses."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

ThreatLevel = Literal["info", "low", "medium", "high", "critical"]


class Detection(BaseModel):
    label: str
    confidence: float = Field(ge=0.0, le=1.0)
    box: tuple[int, int, int, int]  # x, y, w, h


class SceneMetrics(BaseModel):
    width: int
    height: int
    faces_detected: int
    motion_score: float
    brightness: float
    sharpness: float
    edge_density: float


class ThreatAssessment(BaseModel):
    threat_level: ThreatLevel
    summary: str
    recommendation: str
    provider: str


class IncidentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    created_at: datetime
    source: str
    camera_id: str
    width: int
    height: int
    faces_detected: int
    motion_score: float
    brightness: float
    sharpness: float
    edge_density: float
    threat_level: ThreatLevel
    summary: str
    recommendation: str
    llm_provider: str
    detections: list[Detection]
    annotated_image: str | None = None


class IncidentListOut(BaseModel):
    items: list[IncidentOut]
    total: int


class StatsOut(BaseModel):
    total: int
    by_level: dict[str, int]
    last_24h: int
    avg_motion: float
    cameras: list[str]
