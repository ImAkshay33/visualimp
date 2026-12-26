"""Relative direction from the bounding-box centre (the frame is split into three vertical strips)."""
from __future__ import annotations

from app.core.enums import Direction


def classify_direction(center_x_norm: float, bounds: tuple[float, float] = (1 / 3, 2 / 3)) -> Direction:
    """``center_x_norm`` is the box centre as a fraction of frame width (0 to 1)."""
    left_edge, right_edge = bounds
    if center_x_norm < left_edge:
        return Direction.LEFT
    if center_x_norm < right_edge:
        return Direction.CENTER
    return Direction.RIGHT
