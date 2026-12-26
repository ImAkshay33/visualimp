"""Relative proximity classification (near / medium / far).

Interim method (now): bounding-box area as a fraction of frame area. This is a rough
size cue. A large distant sofa and a small nearby bag can look the same, so results are
tagged ``ProximitySource.BBOX_AREA`` and must never be reported as distances.

Phase 2: add ``classify_from_depth()`` using Depth Anything V2 relative depth inside the box,
with thresholds calibrated in ``ml/calibration/depth``.
"""
from __future__ import annotations

from app.core.enums import Proximity


def classify_from_area(area_ratio: float, near: float = 0.13, medium: float = 0.05) -> Proximity:
    if area_ratio >= near:
        return Proximity.NEAR
    if area_ratio >= medium:
        return Proximity.MEDIUM
    return Proximity.FAR
