"""Quick end-to-end check against a running backend.

Generates a synthetic frame, posts it as an incident, fetches stats,
and prints a summary. Useful for manual verification.
"""

from __future__ import annotations

import io
import sys

import cv2
import numpy as np
import httpx

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8765"


def synthetic_frame() -> bytes:
    img = np.full((360, 640, 3), 60, dtype=np.uint8)
    cv2.rectangle(img, (40, 40), (600, 320), (90, 90, 90), -1)
    cv2.circle(img, (200, 180), 50, (200, 200, 200), -1)
    cv2.circle(img, (420, 180), 50, (200, 200, 200), -1)
    ok, buf = cv2.imencode(".jpg", img)
    assert ok
    return buf.tobytes()


def main() -> int:
    health = httpx.get(f"{BASE}/health", timeout=10).json()
    print("health:", health)

    payload = synthetic_frame()
    files = {"file": ("scene.jpg", io.BytesIO(payload), "image/jpeg")}
    data = {"camera_id": "CAM-SMOKE", "source": "smoke", "include_annotated": "true"}
    resp = httpx.post(f"{BASE}/api/incidents", files=files, data=data, timeout=30)
    resp.raise_for_status()
    incident = resp.json()
    print(
        "incident:",
        {
            "id": incident["id"],
            "camera_id": incident["camera_id"],
            "threat_level": incident["threat_level"],
            "summary": incident["summary"],
            "recommendation": incident["recommendation"],
            "faces": incident["faces_detected"],
            "motion": incident["motion_score"],
            "annotated": bool(incident["annotated_image"]),
            "provider": incident["llm_provider"],
        },
    )

    stats = httpx.get(f"{BASE}/api/incidents/stats", timeout=10).json()
    print("stats:", stats)
    return 0


if __name__ == "__main__":
    sys.exit(main())
