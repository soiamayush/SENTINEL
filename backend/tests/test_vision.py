"""Unit tests for the CV pipeline (no FastAPI involvement)."""

from __future__ import annotations

import cv2
import numpy as np

from app.services import vision


def _img(color: tuple[int, int, int] = (120, 120, 120)) -> bytes:
    arr = np.full((200, 320, 3), color, dtype=np.uint8)
    ok, buf = cv2.imencode(".jpg", arr)
    assert ok
    return buf.tobytes()


def test_decode_image_rejects_garbage():
    try:
        vision.decode_image(b"not an image")
    except ValueError:
        return
    raise AssertionError("decode_image should raise on garbage")


def test_decode_image_resizes_large():
    big = np.zeros((4000, 6000, 3), dtype=np.uint8)
    ok, buf = cv2.imencode(".jpg", big)
    assert ok
    img = vision.decode_image(buf.tobytes())
    assert max(img.shape[:2]) <= 1600


def test_analyse_frame_shape():
    img = vision.decode_image(_img())
    result = vision.analyse_frame(img, prev_gray=None)
    assert result.width == 320
    assert result.height == 200
    assert 0.0 <= result.brightness <= 1.0
    assert 0.0 <= result.edge_density <= 1.0
    assert result.motion_score == 0.0  # no previous frame


def test_motion_score_increases_with_change():
    a = vision.decode_image(_img((40, 40, 40)))
    b = vision.decode_image(_img((220, 220, 220)))
    prev = vision.to_gray_cache(a)
    result = vision.analyse_frame(b, prev_gray=prev)
    assert result.motion_score > 0.1
