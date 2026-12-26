"""Frame preprocessing before inference."""
from __future__ import annotations

import cv2
import numpy as np


def limit_width(frame: np.ndarray, max_width: int) -> np.ndarray:
    """Downscale so the width is at most ``max_width``, keeping the aspect ratio. Never upscales."""
    h, w = frame.shape[:2]
    if max_width <= 0 or w <= max_width:
        return frame
    scale = max_width / float(w)
    return cv2.resize(frame, (max_width, int(round(h * scale))), interpolation=cv2.INTER_AREA)


def preprocess(frame: np.ndarray, max_width: int) -> np.ndarray:
    return limit_width(frame, max_width)
