"""Per-frame processing: decode, preprocess, detect, spatial features, (annotate).

``process()`` is synchronous and CPU/GPU-bound. Callers run it with ``asyncio.to_thread``.

Growth plan:
  Phase 2: run depth every N frames, run ByteTrack per session, use depth-based proximity
  Phase 3: pass observations to the session's SceneManager
  Phase 4: run the reactive hazard engine on the updated scene, send alerts to the Audio Manager
"""
from __future__ import annotations

import time
from dataclasses import dataclass

from app.communication.codec import decode_image, encode_jpeg
from app.core.schemas import FrameTiming, ObjectObservation
from app.perception.detector import Detector
from app.perception.preprocessing import preprocess
from app.pipeline import annotate
from app.pipeline.metrics import RateMeter, StageTimer
from app.spatial.feature_extractor import SpatialConfig, extract_features


@dataclass
class FrameResult:
    width: int
    height: int
    objects: list[ObjectObservation]
    timing: FrameTiming
    annotated_jpeg: bytes | None


class FramePipeline:
    def __init__(
        self,
        detector: Detector,
        spatial: SpatialConfig,
        max_frame_width: int = 640,
        annotated_jpeg_quality: int = 75,
    ) -> None:
        self.detector = detector
        self.spatial = spatial
        self.max_frame_width = max_frame_width
        self.annotated_jpeg_quality = annotated_jpeg_quality

    def process(self, jpeg: bytes, *, annotate_frame: bool, rate: RateMeter) -> FrameResult:
        t = StageTimer()
        start = time.perf_counter()

        with t.stage("decode"):
            frame = preprocess(decode_image(jpeg), self.max_frame_width)
        h, w = frame.shape[:2]

        with t.stage("detect"):
            detections = self.detector.detect(frame)

        with t.stage("spatial"):
            objects = extract_features(detections, w, h, self.spatial)

        rate.tick()

        annotated: bytes | None = None
        if annotate_frame:
            with t.stage("annotate"):
                img = annotate.draw(frame, objects, self.spatial.direction_bounds, rate.rate)
                annotated = encode_jpeg(img, self.annotated_jpeg_quality)

        timing = FrameTiming(
            decode_ms=t.get("decode"),
            detect_ms=t.get("detect"),
            spatial_ms=t.get("spatial"),
            annotate_ms=t.get("annotate"),
            total_ms=round((time.perf_counter() - start) * 1000.0, 2),
        )
        return FrameResult(w, h, objects, timing, annotated)
