"""Draws boxes and a status overlay on frames for the processed (MJPEG) preview.

For debugging and demos only. Nothing downstream reads the annotated image.
"""
from __future__ import annotations

import cv2
import numpy as np

from app.core.enums import Proximity
from app.core.schemas import ObjectObservation

# BGR
COLORS = {
    Proximity.NEAR: (0, 0, 255),
    Proximity.MEDIUM: (0, 200, 255),
    Proximity.FAR: (0, 200, 0),
}
FONT = cv2.FONT_HERSHEY_SIMPLEX


def _label(img: np.ndarray, text: str, x: int, y: int, color: tuple[int, int, int]) -> None:
    (tw, th), base = cv2.getTextSize(text, FONT, 0.5, 1)
    y = max(th + 4, y)  # keep the label inside the frame
    cv2.rectangle(img, (x, y - th - 4), (x + tw + 4, y + base - 2), color, -1)
    cv2.putText(img, text, (x + 2, y - 2), FONT, 0.5, (255, 255, 255), 1, cv2.LINE_AA)


def draw(
    frame: np.ndarray,
    objects: list[ObjectObservation],
    direction_bounds: tuple[float, float],
    fps: float,
) -> np.ndarray:
    img = frame.copy()
    h, w = img.shape[:2]

    # direction strips
    for b in direction_bounds:
        x = int(b * w)
        cv2.line(img, (x, 0), (x, h), (200, 200, 200), 1, cv2.LINE_AA)

    for o in objects:
        c = COLORS[o.proximity]
        b = o.bbox
        cv2.rectangle(img, (b.x1, b.y1), (b.x2, b.y2), c, 2)
        _label(img, f"{o.label} {o.confidence:.2f}", b.x1, b.y1, c)
        _label(img, f"{o.direction.value} | {o.proximity.value}", b.x1, min(h - 2, b.y2 + 16), c)

    hud = f"{fps:4.1f} FPS  |  {len(objects)} objects"
    cv2.putText(img, hud, (8, h - 10), FONT, 0.55, (0, 0, 0), 3, cv2.LINE_AA)
    cv2.putText(img, hud, (8, h - 10), FONT, 0.55, (255, 255, 255), 1, cv2.LINE_AA)
    return img
