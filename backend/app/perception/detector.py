"""YOLO11n object detector wrapper.

Inference runs in a worker thread (see pipeline), so the asyncio event loop never blocks.
A lock serialises calls to the one shared model. PyTorch modules aren't safe to call from
several threads at once.

Phase 2 note: ByteTrack will be added in ``tracker.py``. Tracker state must be kept per session
(one tracker per connected phone), not inside this shared detector.
"""
from __future__ import annotations

import logging
import threading
from pathlib import Path
from typing import Protocol, Sequence

import numpy as np

from app.core.schemas import BBox, Detection

log = logging.getLogger(__name__)


class Detector(Protocol):
    """What the pipeline needs from a detector. Tests use a fake that satisfies this."""

    name: str

    def detect(self, frame: np.ndarray) -> list[Detection]: ...


def resolve_device(requested: str) -> str:
    if requested != "auto":
        return requested
    try:
        import torch

        if torch.cuda.is_available():
            return "cuda"
        if getattr(torch.backends, "mps", None) and torch.backends.mps.is_available():
            return "mps"
    except ImportError:
        pass
    return "cpu"


class YoloDetector:
    def __init__(
        self,
        weights: Path | str,
        device: str = "auto",
        conf: float = 0.40,
        iou: float = 0.45,
        imgsz: int = 640,
        classes: Sequence[str] = (),
    ) -> None:
        from ultralytics import YOLO  # imported lazily: tests and tools don't need torch

        weights = Path(weights)
        if not weights.exists():
            raise FileNotFoundError(
                f"YOLO weights not found at {weights}. "
                "Put yolo11n.pt in backend/weights/ or set DETECTOR_WEIGHTS."
            )
        self.device = resolve_device(device)
        self.conf = conf
        self.iou = iou
        self.imgsz = imgsz
        self.model = YOLO(str(weights))
        self.names: dict[int, str] = dict(self.model.names)
        self.name = weights.stem
        self._lock = threading.Lock()

        self.class_ids: list[int] | None = None
        if classes:
            lookup = {v: k for k, v in self.names.items()}
            unknown = [c for c in classes if c not in lookup]
            if unknown:
                raise ValueError(f"Unknown class names for {self.name}: {unknown}")
            self.class_ids = [lookup[c] for c in classes]

        log.info("Loaded %s on %s (%d classes)", self.name, self.device, len(self.names))

    def warmup(self) -> None:
        """The first inference per input shape is slow (allocation, kernel setup), so do it at
        startup for both landscape and portrait phone frames."""
        for shape in ((480, 640), (640, 480)):
            self.detect(np.zeros((*shape, 3), dtype=np.uint8))

    def detect(self, frame: np.ndarray) -> list[Detection]:
        with self._lock:
            results = self.model.predict(
                frame,
                conf=self.conf,
                iou=self.iou,
                imgsz=self.imgsz,
                device=self.device,
                classes=self.class_ids,
                verbose=False,
            )
        boxes = results[0].boxes
        if boxes is None or len(boxes) == 0:
            return []

        xyxy = boxes.xyxy.cpu().numpy()
        confs = boxes.conf.cpu().numpy()
        cls_ids = boxes.cls.cpu().numpy().astype(int)
        h, w = frame.shape[:2]

        detections: list[Detection] = []
        for (x1, y1, x2, y2), conf, cid in zip(xyxy, confs, cls_ids):
            detections.append(
                Detection(
                    class_id=int(cid),
                    label=self.names.get(int(cid), str(cid)),
                    confidence=round(float(conf), 3),
                    bbox=BBox(
                        x1=int(max(0, x1)), y1=int(max(0, y1)),
                        x2=int(min(w, x2)), y2=int(min(h, y2)),
                    ),
                )
            )
        return detections
