"""Incident ingestion + retrieval REST endpoints."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_session
from app.models import Incident
from app.schemas import IncidentListOut, IncidentOut, StatsOut
from app.services.pipeline import process_frame

router = APIRouter(prefix="/incidents", tags=["incidents"])


@router.post("", response_model=IncidentOut, status_code=201)
async def ingest_incident(
    file: UploadFile = File(...),
    camera_id: str = Form("CAM-01"),
    source: str = Form("upload"),
    include_annotated: bool = Form(True),
    session: AsyncSession = Depends(get_session),
) -> IncidentOut:
    if not file.content_type or not file.content_type.startswith("image/"):
        raise HTTPException(status_code=400, detail="Expected an image/* upload")
    data = await file.read()
    if not data:
        raise HTTPException(status_code=400, detail="Empty file")
    try:
        return await process_frame(
            image_bytes=data,
            camera_id=camera_id.strip() or "CAM-01",
            source=source.strip() or "upload",
            session=session,
            include_annotated=include_annotated,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e


@router.get("", response_model=IncidentListOut)
async def list_incidents(
    limit: int = Query(20, ge=1, le=200),
    offset: int = Query(0, ge=0),
    level: str | None = Query(None, description="Filter by threat_level"),
    camera_id: str | None = Query(None),
    session: AsyncSession = Depends(get_session),
) -> IncidentListOut:
    stmt = select(Incident).order_by(Incident.id.desc())
    count_stmt = select(func.count(Incident.id))
    if level:
        stmt = stmt.where(Incident.threat_level == level)
        count_stmt = count_stmt.where(Incident.threat_level == level)
    if camera_id:
        stmt = stmt.where(Incident.camera_id == camera_id)
        count_stmt = count_stmt.where(Incident.camera_id == camera_id)
    stmt = stmt.limit(limit).offset(offset)

    rows = (await session.execute(stmt)).scalars().all()
    total = (await session.execute(count_stmt)).scalar_one()
    # Don't ship annotated image blobs in list payloads.
    items = [IncidentOut.model_validate(r).model_copy(update={"annotated_image": None}) for r in rows]
    return IncidentListOut(items=items, total=total)


@router.get("/stats", response_model=StatsOut)
async def stats(session: AsyncSession = Depends(get_session)) -> StatsOut:
    total = (await session.execute(select(func.count(Incident.id)))).scalar_one()

    by_level_rows = (
        await session.execute(
            select(Incident.threat_level, func.count(Incident.id)).group_by(Incident.threat_level)
        )
    ).all()
    by_level = {lvl: int(cnt) for lvl, cnt in by_level_rows}

    since = datetime.now(timezone.utc) - timedelta(hours=24)
    last_24h = (
        await session.execute(
            select(func.count(Incident.id)).where(Incident.created_at >= since)
        )
    ).scalar_one()

    avg_motion = (
        await session.execute(select(func.avg(Incident.motion_score)))
    ).scalar_one() or 0.0

    cameras = (
        await session.execute(select(Incident.camera_id).distinct().order_by(Incident.camera_id))
    ).scalars().all()

    return StatsOut(
        total=int(total),
        by_level=by_level,
        last_24h=int(last_24h),
        avg_motion=round(float(avg_motion), 4),
        cameras=list(cameras),
    )


@router.get("/{incident_id}", response_model=IncidentOut)
async def get_incident(
    incident_id: int, session: AsyncSession = Depends(get_session)
) -> IncidentOut:
    row = await session.get(Incident, incident_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Incident not found")
    return IncidentOut.model_validate(row)


@router.delete("", status_code=200)
async def clear_incidents(
    camera_id: str | None = Query(None, description="Optional: only clear this camera"),
    session: AsyncSession = Depends(get_session),
) -> dict:
    stmt = delete(Incident)
    if camera_id:
        stmt = stmt.where(Incident.camera_id == camera_id)
    result = await session.execute(stmt)
    await session.commit()
    return {"deleted": int(result.rowcount or 0)}


@router.delete("/{incident_id}", status_code=200)
async def delete_incident(
    incident_id: int, session: AsyncSession = Depends(get_session)
) -> dict:
    row = await session.get(Incident, incident_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Incident not found")
    await session.delete(row)
    await session.commit()
    return {"deleted": incident_id}
