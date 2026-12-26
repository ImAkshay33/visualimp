"""Application settings: environment variables (.env) plus the YAML files in this folder.

Environment values override YAML where both exist. Secrets (GROQ_API_KEY) come only from the
environment and are never sent to the frontend.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

import yaml

BACKEND_DIR = Path(__file__).resolve().parents[2]
CONFIG_DIR = Path(__file__).resolve().parent


def _load_dotenv(path: Path) -> None:
    """Minimal .env loader (no extra dependency). Existing environment variables win."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        value = value.split(" #", 1)[0].strip().strip('"').strip("'")
        os.environ.setdefault(key.strip(), value)


def _yaml(name: str) -> dict:
    with open(CONFIG_DIR / name, encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


@dataclass(frozen=True)
class Settings:
    # server
    host: str = "0.0.0.0"
    port: int = 8000
    log_level: str = "INFO"
    cors_origins: tuple[str, ...] = ("*",)
    device: str = "auto"  # auto | cpu | cuda | mps

    # detector
    detector_weights: Path = BACKEND_DIR / "weights" / "yolo11n.pt"
    detector_classes: tuple[str, ...] = ()
    detection_conf: float = 0.40
    detection_iou: float = 0.45
    imgsz: int = 640
    max_frame_width: int = 640

    # spatial
    direction_bounds: tuple[float, float] = (1 / 3, 2 / 3)
    near_area_ratio: float = 0.13
    medium_area_ratio: float = 0.05

    # stream
    annotated_jpeg_quality: int = 75
    mjpeg_max_fps: float = 15.0

    # session
    inactivity_timeout_s: float = 300.0

    # secrets (Phase 5)
    groq_api_key: str = field(default="", repr=False)
    groq_model: str = ""


@lru_cache
def get_settings() -> Settings:
    _load_dotenv(BACKEND_DIR / ".env")
    th = _yaml("thresholds.yaml")
    models = _yaml("models.yaml")

    perception = th.get("perception", {})
    spatial = th.get("spatial", {})
    prox = spatial.get("proximity_bbox", {})
    stream = th.get("stream", {})
    detector = models.get("detector", {})

    weights = Path(os.getenv("DETECTOR_WEIGHTS", detector.get("weights", "weights/yolo11n.pt")))
    if not weights.is_absolute():
        weights = BACKEND_DIR / weights

    origins = os.getenv("CORS_ORIGINS", "*")

    return Settings(
        host=os.getenv("HOST", "0.0.0.0"),
        port=int(os.getenv("PORT", "8000")),
        log_level=os.getenv("LOG_LEVEL", "INFO"),
        cors_origins=tuple(o.strip() for o in origins.split(",") if o.strip()),
        device=os.getenv("DEVICE", "auto"),
        detector_weights=weights,
        detector_classes=tuple(detector.get("classes") or ()),
        detection_conf=float(perception.get("detection_conf", 0.40)),
        detection_iou=float(perception.get("detection_iou", 0.45)),
        imgsz=int(perception.get("imgsz", 640)),
        max_frame_width=int(perception.get("max_frame_width", 640)),
        direction_bounds=tuple(spatial.get("direction_bounds", (1 / 3, 2 / 3))),
        near_area_ratio=float(prox.get("near_area_ratio", 0.13)),
        medium_area_ratio=float(prox.get("medium_area_ratio", 0.05)),
        annotated_jpeg_quality=int(stream.get("annotated_jpeg_quality", 75)),
        mjpeg_max_fps=float(stream.get("mjpeg_max_fps", 15)),
        inactivity_timeout_s=float(th.get("session", {}).get("inactivity_timeout_s", 300)),
        groq_api_key=os.getenv("GROQ_API_KEY", ""),
        groq_model=os.getenv("GROQ_MODEL", ""),
    )
