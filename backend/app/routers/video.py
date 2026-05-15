"""Video file ingest endpoints.

`POST /api/video` accepts a single video file, kicks off an async job that
samples frames and feeds them to the standard incident pipeline (so each
frame becomes both a persisted Incident and a live WebSocket event), and
returns a job id immediately. `GET /api/video/{job_id}` polls its status.
"""

from __future__ import annotations

import asyncio
from pathlib import Path
from uuid import uuid4

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from pydantic import BaseModel

from app.services.video_processor import JOBS, VideoJob, run_video_job

router = APIRouter(prefix="/video", tags=["video"])

_MAX_VIDEO_BYTES = 200 * 1024 * 1024  # 200 MB
_ALLOWED_SUFFIXES = {".mp4", ".mov", ".webm", ".avi", ".mkv", ".m4v"}


class VideoJobOut(BaseModel):
    job_id: str
    status: str
    message: str


class VideoJobStatusOut(BaseModel):
    job_id: str
    status: str
    camera_id: str
    processed_frames: int
    total_frames: int
    fps: float
    duration_seconds: float
    sample_every_seconds: float
    error: str | None = None


@router.post("", response_model=VideoJobOut, status_code=202)
async def upload_video(
    file: UploadFile = File(...),
    camera_id: str = Form("CAM-VIDEO"),
    source: str = Form("video-upload"),
    sample_every_seconds: float = Form(1.0, ge=0.1, le=10.0),
    max_frames: int = Form(60, ge=1, le=500),
) -> VideoJobOut:
    if not file.content_type or not file.content_type.startswith("video/"):
        raise HTTPException(status_code=400, detail="Expected a video/* upload")

    raw_suffix = Path(file.filename or "video.mp4").suffix.lower()
    suffix = raw_suffix if raw_suffix in _ALLOWED_SUFFIXES else ".mp4"

    data = await file.read()
    if not data:
        raise HTTPException(status_code=400, detail="Empty file")
    if len(data) > _MAX_VIDEO_BYTES:
        raise HTTPException(status_code=413, detail="Video too large (max 200 MB)")

    job = VideoJob(job_id=uuid4().hex[:12])
    JOBS[job.job_id] = job

    asyncio.create_task(
        run_video_job(
            job=job,
            video_bytes=data,
            camera_id=camera_id.strip() or "CAM-VIDEO",
            source=source.strip() or "video-upload",
            sample_every_seconds=sample_every_seconds,
            max_frames=max_frames,
            suffix=suffix,
        )
    )

    return VideoJobOut(
        job_id=job.job_id,
        status="running",
        message=(
            f"Sampling 1 frame every {sample_every_seconds}s, "
            f"up to {max_frames} frames. Watch the dashboard live."
        ),
    )


@router.get("/{job_id}", response_model=VideoJobStatusOut)
async def get_job_status(job_id: str) -> VideoJobStatusOut:
    job = JOBS.get(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")
    return VideoJobStatusOut(
        job_id=job.job_id,
        status=job.status,
        camera_id=job.camera_id,
        processed_frames=job.processed_frames,
        total_frames=job.total_frames,
        fps=job.fps,
        duration_seconds=job.duration_seconds,
        sample_every_seconds=job.sample_every_seconds,
        error=job.error,
    )
