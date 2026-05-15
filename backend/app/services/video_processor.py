"""Server-side video ingest.

Walks an uploaded video file with OpenCV, samples frames at a configurable
interval, and pushes each sampled frame through the standard
`pipeline.process_frame` so it becomes an Incident *and* a WebSocket event.

The dashboard therefore "plays" the analysis live as the server chews
through the file.

OpenCV's VideoCapture is blocking, so all decode work runs in the default
thread pool via `run_in_executor`. Between frames the coroutine yields so
other requests are not starved.
"""

from __future__ import annotations

import asyncio
import logging
import tempfile
from dataclasses import dataclass
from pathlib import Path

import cv2

from app.db import SessionLocal
from app.services.pipeline import process_frame

logger = logging.getLogger(__name__)


@dataclass
class VideoJob:
    job_id: str
    status: str = "pending"  # pending | running | completed | failed
    processed_frames: int = 0
    total_frames: int = 0
    fps: float = 0.0
    duration_seconds: float = 0.0
    sample_every_seconds: float = 0.0
    camera_id: str = ""
    error: str | None = None


# In-memory job registry. Move to Redis for multi-worker deployments.
JOBS: dict[str, VideoJob] = {}


def _encode_jpeg(frame) -> bytes | None:
    ok, buf = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 85])
    return buf.tobytes() if ok else None


async def run_video_job(
    *,
    job: VideoJob,
    video_bytes: bytes,
    camera_id: str,
    source: str,
    sample_every_seconds: float,
    max_frames: int,
    suffix: str,
) -> None:
    """Background coroutine that drives one video through the pipeline."""

    job.status = "running"
    job.camera_id = camera_id
    job.sample_every_seconds = sample_every_seconds

    tmp_path: str | None = None
    cap: cv2.VideoCapture | None = None
    loop = asyncio.get_running_loop()

    try:
        with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as tmp:
            tmp.write(video_bytes)
            tmp_path = tmp.name

        def _open() -> tuple[cv2.VideoCapture, float, int]:
            c = cv2.VideoCapture(tmp_path)
            if not c.isOpened():
                c.release()
                raise ValueError("Could not open video file (unsupported codec?)")
            fps = float(c.get(cv2.CAP_PROP_FPS)) or 25.0
            total = int(c.get(cv2.CAP_PROP_FRAME_COUNT))
            return c, fps, total

        cap, fps, total = await loop.run_in_executor(None, _open)
        job.fps = round(fps, 2)
        job.total_frames = total
        job.duration_seconds = round(total / fps, 2) if fps > 0 else 0.0

        frame_step = max(1, int(round(fps * sample_every_seconds)))

        def _grab_then_read():
            for _ in range(frame_step - 1):
                if not cap.grab():
                    return None
            ok, frame = cap.read()
            if not ok or frame is None:
                return None
            return _encode_jpeg(frame)

        while job.processed_frames < max_frames:
            jpeg = await loop.run_in_executor(None, _grab_then_read)
            if jpeg is None:
                break

            try:
                async with SessionLocal() as session:
                    await process_frame(
                        image_bytes=jpeg,
                        camera_id=camera_id,
                        source=source,
                        session=session,
                        include_annotated=True,
                    )
            except Exception as e:  # noqa: BLE001
                logger.warning("video frame %d failed: %s", job.processed_frames, e)

            job.processed_frames += 1
            await asyncio.sleep(0)  # yield to other requests

        job.status = "completed"
    except Exception as e:  # noqa: BLE001
        logger.exception("video job %s failed", job.job_id)
        job.status = "failed"
        job.error = str(e)
    finally:
        if cap is not None:
            await loop.run_in_executor(None, cap.release)
        if tmp_path:
            try:
                Path(tmp_path).unlink(missing_ok=True)
            except Exception:  # noqa: BLE001
                pass
