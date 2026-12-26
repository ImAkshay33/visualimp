"""Shared enumerations used across layers."""
from enum import Enum


class Direction(str, Enum):
    LEFT = "left"
    CENTER = "center"
    RIGHT = "right"


class Proximity(str, Enum):
    NEAR = "near"
    MEDIUM = "medium"
    FAR = "far"


class ProximitySource(str, Enum):
    """Where a proximity estimate came from. It's reported so nobody mistakes it for a measured distance."""

    BBOX_AREA = "bbox_area"  # interim heuristic (Phase 1 / early Phase 2)
    DEPTH = "depth"  # Depth Anything V2 (Phase 2)


class Language(str, Enum):
    EN = "en"
    TA = "ta"
