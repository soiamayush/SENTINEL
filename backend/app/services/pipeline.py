"""Frame -> Incident orchestration.

Holds a small in-memory map of last-seen gray frames per camera so the motion
detector has a baseline. Persists the resulting Incident and broadcasts it
to any connected WebSocket clients.
"""

from __future__ import annotations

import asyncio
from dataclasses import asdict

import numpy as np
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Incident
from app.schemas import IncidentOut
from app.services import vision, llm
from app.websocket_manager import broadcaster

_prev_gray: dict[str, np.ndarray] = {}
_pipeline_lock = asyncio.Lock()


async def process_frame(
    *,
    image_bytes: bytes,
    camera_id: str,
    source: str,
    session: AsyncSession,
    include_annotated: bool = True,
) -> IncidentOut:
    bgr = vision.decode_image(image_bytes)

    async with _pipeline_lock:
        prev = _prev_gray.get(camera_id)
        analysis = vision.analyse_frame(bgr, prev_gray=prev)
        _prev_gray[camera_id] = vision.to_gray_cache(bgr)

    assessment = await llm.assess(analysis, camera_id=camera_id)

    incident = Incident(
        source=source,
        camera_id=camera_id,
        width=analysis.width,
        height=analysis.height,
        faces_detected=analysis.faces_detected,
        motion_score=analysis.motion_score,
        brightness=analysis.brightness,
        sharpness=analysis.sharpness,
        edge_density=analysis.edge_density,
        threat_level=assessment.threat_level,
        summary=assessment.summary,
        recommendation=assessment.recommendation,
        llm_provider=assessment.provider,
        detections=[asdict(d) for d in analysis.detections],
        annotated_image=(
            f"data:image/png;base64,{analysis.annotated_png_b64}" if include_annotated else None
        ),
    )
    session.add(incident)
    await session.commit()
    await session.refresh(incident)

    out = IncidentOut.model_validate(incident)
    await broadcaster.publish(out.model_dump(mode="json"))
    return out
