"""Computer vision pipeline.

Designed to feel like the *front half* of a surveillance system: take a frame,
extract per-frame signals (faces, motion, brightness, sharpness, edges) and
produce both structured metrics and an annotated PNG (base64) for the UI.

Detection is deliberately classical / dependency-light so the demo runs on any
laptop without downloading model weights — the same pipeline shape extends to
YOLO / SSD / TensorRT inference behind the same interface.
"""

from __future__ import annotations

import base64
from dataclasses import dataclass

import cv2
import numpy as np

from app.config import get_settings

_settings = get_settings()
_face_cascade = cv2.CascadeClassifier(
    cv2.data.haarcascades + "haarcascade_frontalface_default.xml"
)


@dataclass(frozen=True)
class Detection:
    label: str
    confidence: float
    box: tuple[int, int, int, int]


@dataclass(frozen=True)
class FrameAnalysis:
    width: int
    height: int
    faces_detected: int
    motion_score: float
    brightness: float
    sharpness: float
    edge_density: float
    detections: list[Detection]
    annotated_png_b64: str


def decode_image(data: bytes) -> np.ndarray:
    arr = np.frombuffer(data, dtype=np.uint8)
    bgr = cv2.imdecode(arr, cv2.IMREAD_COLOR)
    if bgr is None:
        raise ValueError("Could not decode image bytes")

    h, w = bgr.shape[:2]
    longest = max(h, w)
    if longest > _settings.max_image_side:
        scale = _settings.max_image_side / longest
        bgr = cv2.resize(bgr, (int(w * scale), int(h * scale)), interpolation=cv2.INTER_AREA)
    return bgr


def _detect_faces(gray: np.ndarray) -> list[Detection]:
    if _face_cascade.empty():
        return []
    rects = _face_cascade.detectMultiScale(gray, scaleFactor=1.2, minNeighbors=5, minSize=(40, 40))
    out: list[Detection] = []
    for x, y, w, h in rects:
        out.append(Detection(label="face", confidence=0.85, box=(int(x), int(y), int(w), int(h))))
    return out


def _motion_score(gray: np.ndarray, prev_gray: np.ndarray | None) -> tuple[float, list[Detection]]:
    """Frame-difference motion: returns a 0–1 score and contour boxes >= min_area."""
    if prev_gray is None or prev_gray.shape != gray.shape:
        return 0.0, []
    diff = cv2.absdiff(gray, prev_gray)
    _, mask = cv2.threshold(diff, 25, 255, cv2.THRESH_BINARY)
    mask = cv2.dilate(mask, np.ones((5, 5), np.uint8), iterations=2)
    score = float(mask.mean()) / 255.0

    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    boxes: list[Detection] = []
    for c in contours:
        area = cv2.contourArea(c)
        if area < _settings.motion_min_area:
            continue
        x, y, w, h = cv2.boundingRect(c)
        conf = float(min(1.0, area / (gray.size * 0.05)))
        boxes.append(Detection(label="motion", confidence=round(conf, 2), box=(x, y, w, h)))
    return score, boxes


def _annotate(bgr: np.ndarray, detections: list[Detection]) -> np.ndarray:
    out = bgr.copy()
    palette = {
        "face": (94, 234, 212),
        "motion": (251, 113, 133),
    }
    for d in detections:
        x, y, w, h = d.box
        color = palette.get(d.label, (255, 255, 255))
        cv2.rectangle(out, (x, y), (x + w, y + h), color, 2)
        label = f"{d.label} {int(d.confidence * 100)}%"
        (tw, th), _ = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, 0.5, 1)
        cv2.rectangle(out, (x, y - th - 6), (x + tw + 6, y), color, -1)
        cv2.putText(out, label, (x + 3, y - 4), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (12, 18, 24), 1, cv2.LINE_AA)
    return out


def _encode_png_b64(bgr: np.ndarray) -> str:
    ok, buf = cv2.imencode(".png", bgr)
    if not ok:
        raise RuntimeError("Failed to encode PNG")
    return base64.b64encode(buf.tobytes()).decode("ascii")


def analyse_frame(bgr: np.ndarray, prev_gray: np.ndarray | None = None) -> FrameAnalysis:
    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)

    faces = _detect_faces(gray)
    motion, motion_boxes = _motion_score(gray, prev_gray)
    detections = faces + motion_boxes

    brightness = float(gray.mean()) / 255.0
    sharpness = float(cv2.Laplacian(gray, cv2.CV_64F).var())
    edges = cv2.Canny(gray, 80, 160)
    edge_density = float((edges > 0).mean())

    annotated = _annotate(bgr, detections)

    return FrameAnalysis(
        width=int(bgr.shape[1]),
        height=int(bgr.shape[0]),
        faces_detected=len(faces),
        motion_score=round(motion, 4),
        brightness=round(brightness, 4),
        sharpness=round(sharpness, 2),
        edge_density=round(edge_density, 4),
        detections=detections,
        annotated_png_b64=_encode_png_b64(annotated),
    )


def to_gray_cache(bgr: np.ndarray) -> np.ndarray:
    """Helper exposed so the orchestrator can keep the previous gray frame for motion."""
    return cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
