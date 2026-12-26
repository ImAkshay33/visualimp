"""Shared fixtures: a fake detector and a test app that doesn't load YOLO."""
import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient

from app.core.schemas import BBox, Detection


class FakeDetector:
    """Returns fixed detections given as fractions of the frame, whatever the input frame is."""

    name = "fake"
    device = "cpu"

    def __init__(self, boxes=None):
        # (label, x1, y1, x2, y2) as fractions of the frame
        self.boxes = boxes if boxes is not None else [
            ("chair", 0.05, 0.40, 0.25, 0.90),   # left, area 0.10  -> medium
            ("person", 0.40, 0.10, 0.62, 0.95),  # centre, area ~0.19 -> near
            ("cup", 0.80, 0.50, 0.85, 0.55),     # right, tiny -> far
        ]
        self.calls = 0

    def detect(self, frame):
        self.calls += 1
        h, w = frame.shape[:2]
        return [
            Detection(class_id=i, label=lbl, confidence=0.9,
                      bbox=BBox(x1=int(x1 * w), y1=int(y1 * h), x2=int(x2 * w), y2=int(y2 * h)))
            for i, (lbl, x1, y1, x2, y2) in enumerate(self.boxes)
        ]


def make_jpeg(w=640, h=480) -> bytes:
    img = np.full((h, w, 3), 127, dtype=np.uint8)
    ok, buf = cv2.imencode(".jpg", img)
    assert ok
    return buf.tobytes()


@pytest.fixture
def jpeg():
    return make_jpeg()


@pytest.fixture
def fake_detector():
    return FakeDetector()


@pytest.fixture
def client(fake_detector):
    from app.main import create_app

    with TestClient(create_app(detector=fake_detector)) as c:
        yield c
