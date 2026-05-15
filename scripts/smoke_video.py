"""End-to-end check for the video pipeline.

Generates a synthetic MP4 in memory, uploads it, polls until the job
completes, then prints the resulting incidents.
"""

from __future__ import annotations

import sys
import tempfile
import time
from pathlib import Path

import cv2
import httpx
import numpy as np

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8766"


def synthetic_video(fps: int = 10, seconds: int = 3) -> bytes:
    out = Path(tempfile.gettempdir()) / "sentinel_smoke.mp4"
    fourcc = cv2.VideoWriter_fourcc(*"mp4v")
    writer = cv2.VideoWriter(str(out), fourcc, fps, (320, 240))
    for i in range(fps * seconds):
        frame = np.full((240, 320, 3), 40 + (i * 5) % 180, dtype=np.uint8)
        cv2.rectangle(frame, (20 + i * 2, 40), (140 + i * 2, 200), (220, 220, 220), -1)
        cv2.circle(frame, (260 - i, 120), 25, (90, 90, 90), -1)
        writer.write(frame)
    writer.release()
    return out.read_bytes()


def main() -> int:
    print("health:", httpx.get(f"{BASE}/health", timeout=10).json())

    video = synthetic_video()
    print(f"synthetic video: {len(video)} bytes")

    files = {"file": ("clip.mp4", video, "video/mp4")}
    data = {
        "camera_id": "CAM-SMOKE-VID",
        "source": "smoke",
        "sample_every_seconds": "0.3",
        "max_frames": "6",
    }
    resp = httpx.post(f"{BASE}/api/video", files=files, data=data, timeout=30)
    resp.raise_for_status()
    job = resp.json()
    print("job ack:", job)

    deadline = time.time() + 20
    final = None
    while time.time() < deadline:
        time.sleep(0.5)
        s = httpx.get(f"{BASE}/api/video/{job['job_id']}", timeout=10).json()
        if s["status"] in ("completed", "failed"):
            final = s
            break
    print("job final:", final)

    listed = httpx.get(
        f"{BASE}/api/incidents?camera_id=CAM-SMOKE-VID&limit=10", timeout=10
    ).json()
    print(f"incidents for CAM-SMOKE-VID: total={listed['total']}")
    for inc in listed["items"][:3]:
        print(
            "  -",
            inc["id"],
            inc["threat_level"],
            inc["llm_provider"],
            "::",
            inc["summary"],
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
