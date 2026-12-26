"""FastAPI entry point.

Run from backend/:
    uvicorn app.main:app --host 0.0.0.0 --port 8000
or:
    python -m app.main          (prints the LAN address to open on the phone)
"""
from __future__ import annotations

import asyncio
import logging
import socket
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.communication.session_manager import SessionManager
from app.communication.websocket_manager import ConnectionRegistry
from app.communication.websocket_routes import router
from app.config.settings import Settings, get_settings
from app.core.logging import configure_logging
from app.perception.detector import Detector, YoloDetector
from app.pipeline.frame_pipeline import FramePipeline
from app.spatial.feature_extractor import SpatialConfig

log = logging.getLogger("app")


def build_detector(settings: Settings) -> YoloDetector:
    detector = YoloDetector(
        weights=settings.detector_weights,
        device=settings.device,
        conf=settings.detection_conf,
        iou=settings.detection_iou,
        imgsz=settings.imgsz,
        classes=settings.detector_classes,
    )
    detector.warmup()
    return detector


def create_app(settings: Settings | None = None, detector: Detector | None = None) -> FastAPI:
    """App factory. Tests pass a fake ``detector`` so they don't load YOLO."""
    settings = settings or get_settings()
    configure_logging(settings.log_level)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        det = detector or build_detector(settings)
        app.state.settings = settings
        app.state.pipeline = FramePipeline(
            det,
            SpatialConfig(settings.direction_bounds, settings.near_area_ratio, settings.medium_area_ratio),
            max_frame_width=settings.max_frame_width,
            annotated_jpeg_quality=settings.annotated_jpeg_quality,
        )
        app.state.sessions = SessionManager(settings.inactivity_timeout_s)
        app.state.connections = ConnectionRegistry()
        reaper = asyncio.create_task(app.state.sessions.run_reaper())
        log.info("Server ready")
        yield
        reaper.cancel()
        app.state.sessions.end_all()
        log.info("Server stopped")

    app = FastAPI(title="Indoor Spatial Assist", version="0.1.0", lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(settings.cors_origins),
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.include_router(router)
    return app


def lan_ip() -> str:
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.254.254.254", 1))  # no packet is sent; this only picks the active interface
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()


app = create_app()


if __name__ == "__main__":
    import uvicorn

    cfg = get_settings()
    ip = lan_ip()
    print("\n" + "=" * 60)
    print(f"Backend   http://localhost:{cfg.port}   |   LAN http://{ip}:{cfg.port}")
    print(f"Phone     https://{ip}:5173   (frontend dev server, proxies /ws and /api here)")
    print("=" * 60 + "\n")
    uvicorn.run("app.main:app", host=cfg.host, port=cfg.port)
