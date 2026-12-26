"""Data shapes shared between layers and sent over the WebSocket.

Keep this file in step with ``contracts/ws/*.schema.json`` and
``frontend/src/services/protocol.js``.
"""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from app.core.enums import Direction, Proximity, ProximitySource

PROTOCOL_VERSION = 1


# ─────────────────────────── perception ───────────────────────────
class BBox(BaseModel):
    """Pixel coordinates in the processed frame (x1, y1 top-left; x2, y2 bottom-right)."""

    x1: int
    y1: int
    x2: int
    y2: int

    @property
    def width(self) -> int:
        return max(0, self.x2 - self.x1)

    @property
    def height(self) -> int:
        return max(0, self.y2 - self.y1)

    @property
    def area(self) -> int:
        return self.width * self.height

    @property
    def center(self) -> tuple[float, float]:
        return (self.x1 + self.x2) / 2.0, (self.y1 + self.y2) / 2.0


class Detection(BaseModel):
    """Raw detector output for one object in one frame."""

    class_id: int
    label: str
    confidence: float
    bbox: BBox


class ObjectObservation(BaseModel):
    """A detection plus its spatial features. The Scene Manager consumes these (Phase 3)."""

    class_id: int
    label: str
    confidence: float
    bbox: BBox
    center_norm: tuple[float, float] = Field(description="Box centre as fractions of frame width and height (0 to 1)")
    area_ratio: float = Field(description="Box area / frame area")
    direction: Direction
    proximity: Proximity
    proximity_source: ProximitySource
    track_id: int | None = None  # filled once ByteTrack is integrated (Phase 2)


# ─────────────────────────── WebSocket messages ───────────────────────────
class SessionMessage(BaseModel):
    type: Literal["session"] = "session"
    protocol_version: int = PROTOCOL_VERSION
    session_id: str
    server_time_ms: int


class FrameTiming(BaseModel):
    decode_ms: float
    detect_ms: float
    spatial_ms: float
    annotate_ms: float
    total_ms: float
    queue_wait_ms: float = 0.0


class DetectionsMessage(BaseModel):
    type: Literal["detections"] = "detections"
    frame_id: int  # server-side sequence number of processed frames
    client_frame_id: int  # id sent by the client, so it can measure round-trip latency
    timestamp_ms: int
    frame_size: tuple[int, int]  # (width, height) after preprocessing
    objects: list[ObjectObservation]
    timing: FrameTiming
    processed_fps: float
    dropped_frames: int


class ErrorMessage(BaseModel):
    type: Literal["error"] = "error"
    code: str
    message: str


class PongMessage(BaseModel):
    type: Literal["pong"] = "pong"
    server_time_ms: int
    client_time_ms: int | None = None
