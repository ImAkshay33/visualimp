"""Frame encoding and decoding, plus the binary frame header used on /ws/stream.

Binary WebSocket frame from the client:
    [4 bytes: client_frame_id, uint32 big-endian][JPEG bytes]
"""
from __future__ import annotations

import struct

import cv2
import numpy as np

HEADER = struct.Struct(">I")


class FrameDecodeError(ValueError):
    pass


def split_frame_packet(packet: bytes) -> tuple[int, bytes]:
    """Split a binary WS message into (client_frame_id, jpeg_bytes)."""
    if len(packet) <= HEADER.size:
        raise FrameDecodeError("Frame packet too short")
    (client_frame_id,) = HEADER.unpack_from(packet, 0)
    return client_frame_id, packet[HEADER.size:]


def build_frame_packet(client_frame_id: int, jpeg: bytes) -> bytes:
    """Inverse of split_frame_packet (used by tests and scripts)."""
    return HEADER.pack(client_frame_id & 0xFFFFFFFF) + jpeg


def decode_image(data: bytes) -> np.ndarray:
    """Decode JPEG/PNG bytes into a BGR uint8 array."""
    if not data:
        raise FrameDecodeError("Empty image payload")
    arr = np.frombuffer(data, dtype=np.uint8)
    frame = cv2.imdecode(arr, cv2.IMREAD_COLOR)
    if frame is None:
        raise FrameDecodeError("Could not decode image bytes")
    return frame


def encode_jpeg(frame: np.ndarray, quality: int = 80) -> bytes:
    ok, buf = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, int(quality)])
    if not ok:
        raise RuntimeError("JPEG encode failed")
    return buf.tobytes()
