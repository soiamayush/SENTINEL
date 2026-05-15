"""Tests for the /api/video endpoint.

Generates a tiny synthetic video on the fly so we don't depend on test
fixtures on disk. Polls the job until completion and asserts that
incidents were created.
"""

from __future__ import annotations

import asyncio
import os
import tempfile

import cv2
import numpy as np
import pytest


def _make_synthetic_video(path: str, fps: int = 10, seconds: int = 2) -> None:
    fourcc = cv2.VideoWriter_fourcc(*"mp4v")
    writer = cv2.VideoWriter(path, fourcc, fps, (320, 240))
    assert writer.isOpened(), "Could not open VideoWriter (mp4v codec missing?)"
    for i in range(fps * seconds):
        frame = np.full((240, 320, 3), 30 + (i * 7) % 200, dtype=np.uint8)
        cv2.rectangle(frame, (20 + i, 20), (120 + i, 200), (200, 200, 200), -1)
        writer.write(frame)
    writer.release()


@pytest.mark.asyncio
async def test_video_upload_processes_frames(client):
    tmpdir = tempfile.mkdtemp()
    video_path = os.path.join(tmpdir, "clip.mp4")
    try:
        _make_synthetic_video(video_path, fps=10, seconds=2)
        with open(video_path, "rb") as f:
            data = f.read()
    finally:
        # File closed; we can safely keep the temp dir for the duration of the test
        pass

    files = {"file": ("clip.mp4", data, "video/mp4")}
    form = {
        "camera_id": "CAM-VID-TEST",
        "source": "pytest",
        "sample_every_seconds": "0.3",
        "max_frames": "5",
    }
    resp = await client.post("/api/video", files=files, data=form)
    assert resp.status_code == 202, resp.text
    job_id = resp.json()["job_id"]

    # Poll for up to ~15s for completion
    final = None
    for _ in range(75):
        await asyncio.sleep(0.2)
        s = await client.get(f"/api/video/{job_id}")
        assert s.status_code == 200
        body = s.json()
        if body["status"] in ("completed", "failed"):
            final = body
            break

    assert final is not None, "Video job did not finish in time"
    assert final["status"] == "completed", f"Job failed: {final.get('error')}"
    assert final["processed_frames"] >= 1
    assert final["camera_id"] == "CAM-VID-TEST"

    # Verify incidents landed in the DB
    listed = await client.get("/api/incidents?limit=20&camera_id=CAM-VID-TEST")
    assert listed.status_code == 200
    body = listed.json()
    assert body["total"] >= 1
    assert any(i["camera_id"] == "CAM-VID-TEST" for i in body["items"])


@pytest.mark.asyncio
async def test_video_rejects_non_video(client):
    resp = await client.post(
        "/api/video",
        files={"file": ("x.txt", b"hello", "text/plain")},
    )
    assert resp.status_code == 400


@pytest.mark.asyncio
async def test_video_job_404(client):
    resp = await client.get("/api/video/does-not-exist")
    assert resp.status_code == 404
