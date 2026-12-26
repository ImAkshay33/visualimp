"""Turns raw detections into spatial observations (direction, proximity, normalised geometry)."""
from __future__ import annotations

from dataclasses import dataclass

from app.core.enums import ProximitySource
from app.core.schemas import Detection, ObjectObservation
from app.spatial.direction import classify_direction
from app.spatial.proximity import classify_from_area


@dataclass(frozen=True)
class SpatialConfig:
    direction_bounds: tuple[float, float] = (1 / 3, 2 / 3)
    near_area_ratio: float = 0.13
    medium_area_ratio: float = 0.05


def extract_features(
    detections: list[Detection], frame_w: int, frame_h: int, cfg: SpatialConfig
) -> list[ObjectObservation]:
    frame_area = float(frame_w * frame_h) or 1.0
    out: list[ObjectObservation] = []
    for d in detections:
        cx, cy = d.bbox.center
        cx_n, cy_n = cx / frame_w, cy / frame_h
        area_ratio = d.bbox.area / frame_area
        out.append(
            ObjectObservation(
                class_id=d.class_id,
                label=d.label,
                confidence=d.confidence,
                bbox=d.bbox,
                center_norm=(round(cx_n, 4), round(cy_n, 4)),
                area_ratio=round(area_ratio, 4),
                direction=classify_direction(cx_n, cfg.direction_bounds),
                proximity=classify_from_area(area_ratio, cfg.near_area_ratio, cfg.medium_area_ratio),
                proximity_source=ProximitySource.BBOX_AREA,
            )
        )
    return out
