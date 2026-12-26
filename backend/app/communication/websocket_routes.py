"""Network endpoints.

WebSocket  /ws/stream
    client → server  binary : [uint32 client_frame_id][JPEG]   (see codec.py)
                     text   : {"type": "ping", "client_time_ms": ...}
                              {"type": "config", "annotate": true|false}
    server → client  {"type": "session", ...}       once, on connect
                     {"type": "detections", ...}    one per processed frame
                     {"type": "pong" | "error", ...}

HTTP
    GET  /api/health
    POST /api/detect                       body = raw JPEG/PNG → detections JSON (one-off test)
    GET  /api/stream/output[/{session_id}] MJPEG of annotated frames (latest session by default)

Each connection runs two tasks. The receiver puts frames into a latest-only queue, and the
processor takes the newest frame, runs inference in a worker thread and replies. Slow inference
then drops stale frames instead of building a growing delay.
"""
from __future__ import annotations

import asyncio
import json
import logging

from fastapi import APIRouter, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import StreamingResponse

from app.communication.codec import FrameDecodeError, split_frame_packet
from app.communication.frame_queue import IncomingFrame, QueueClosed
from app.communication.session_manager import Session, SessionManager
from app.communication.websocket_manager import Connection, ConnectionRegistry
from app.core.clock import mono_ms, now_ms
from app.core.schemas import DetectionsMessage, ErrorMessage, PongMessage, SessionMessage
from app.pipeline.frame_pipeline import FramePipeline
from app.pipeline.metrics import RateMeter

log = logging.getLogger(__name__)
router = APIRouter()

MAX_FRAME_BYTES = 2 * 1024 * 1024


def _deps(app) -> tuple[FramePipeline, SessionManager, ConnectionRegistry]:
    return app.state.pipeline, app.state.sessions, app.state.connections


# ───────────────────────────── WebSocket ─────────────────────────────
@router.websocket("/ws/stream")
async def ws_stream(ws: WebSocket) -> None:
    pipeline, sessions, registry = _deps(ws.app)
    await ws.accept()

    session = sessions.create()
    conn = Connection(ws, session.session_id)
    registry.add(conn)
    await conn.send(SessionMessage(session_id=session.session_id, server_time_ms=now_ms()))

    processor = asyncio.create_task(_process_loop(conn, session, pipeline))
    try:
        while True:
            msg = await ws.receive()
            if msg["type"] == "websocket.disconnect":
                break
            session.touch()

            data = msg.get("bytes")
            if data is not None:
                if len(data) > MAX_FRAME_BYTES:
                    await conn.send(ErrorMessage(code="frame_too_large", message="Frame exceeds 2 MB"))
                    continue
                try:
                    client_frame_id, jpeg = split_frame_packet(data)
                except FrameDecodeError as exc:
                    await conn.send(ErrorMessage(code="bad_frame", message=str(exc)))
                    continue
                session.frames_received += 1
                session.frames.put(IncomingFrame(client_frame_id, jpeg, mono_ms()))
                continue

            text = msg.get("text")
            if text is not None:
                await _handle_control(conn, session, text)
    except WebSocketDisconnect:
        pass
    finally:
        processor.cancel()
        registry.remove(session.session_id)
        sessions.end(session.session_id)


async def _handle_control(conn: Connection, session: Session, text: str) -> None:
    try:
        payload = json.loads(text)
    except json.JSONDecodeError:
        await conn.send(ErrorMessage(code="bad_json", message="Control message is not valid JSON"))
        return
    kind = payload.get("type")
    if kind == "ping":
        await conn.send(PongMessage(server_time_ms=now_ms(), client_time_ms=payload.get("client_time_ms")))
    elif kind == "config":
        if "annotate" in payload:
            session.annotate_requested = bool(payload["annotate"])
    else:
        await conn.send(ErrorMessage(code="unknown_type", message=f"Unknown message type: {kind!r}"))


async def _process_loop(conn: Connection, session: Session, pipeline: FramePipeline) -> None:
    rate = RateMeter()
    frame_id = 0
    while True:
        try:
            item = await session.frames.get()
        except QueueClosed:
            return
        queue_wait = round(mono_ms() - item.received_mono_ms, 2)
        try:
            result = await asyncio.to_thread(
                pipeline.process, item.jpeg, annotate_frame=session.wants_annotated, rate=rate
            )
        except FrameDecodeError as exc:
            await conn.send(ErrorMessage(code="bad_frame", message=str(exc)))
            continue
        except Exception:
            log.exception("Pipeline failed on frame from %s", session.session_id)
            await conn.send(ErrorMessage(code="pipeline_error", message="Frame processing failed"))
            continue

        frame_id += 1
        session.frames_processed += 1
        if result.annotated_jpeg is not None:
            session.publish_annotated(result.annotated_jpeg)

        result.timing.queue_wait_ms = queue_wait
        ok = await conn.send(
            DetectionsMessage(
                frame_id=frame_id,
                client_frame_id=item.client_frame_id,
                timestamp_ms=now_ms(),
                frame_size=(result.width, result.height),
                objects=result.objects,
                timing=result.timing,
                processed_fps=round(rate.rate, 2),
                dropped_frames=session.frames.dropped,
            )
        )
        if not ok:
            return


# ───────────────────────────── HTTP ─────────────────────────────
@router.get("/api/health")
async def health(request: Request) -> dict:
    pipeline, sessions, _ = _deps(request.app)
    return {
        "status": "ok",
        "model": pipeline.detector.name,
        "device": getattr(pipeline.detector, "device", "n/a"),
        "active_sessions": len(sessions),
    }


@router.post("/api/detect")
async def detect_once(request: Request) -> dict:
    """One-off detection: ``curl --data-binary @img.jpg -H 'Content-Type: image/jpeg' .../api/detect``."""
    pipeline, _, _ = _deps(request.app)
    body = await request.body()
    if len(body) > MAX_FRAME_BYTES:
        raise HTTPException(413, "Image exceeds 2 MB")
    try:
        result = await asyncio.to_thread(pipeline.process, body, annotate_frame=False, rate=RateMeter())
    except FrameDecodeError as exc:
        raise HTTPException(400, str(exc)) from exc
    return {
        "frame_size": [result.width, result.height],
        "objects": [o.model_dump(mode="json") for o in result.objects],
        "timing": result.timing.model_dump(),
    }


@router.get("/api/stream/output")
@router.get("/api/stream/output/{session_id}")
async def mjpeg_output(request: Request, session_id: str | None = None) -> StreamingResponse:
    """Annotated preview as MJPEG. Open in a browser or use as an <img src>."""
    _, sessions, _ = _deps(request.app)
    session = sessions.get(session_id) if session_id else sessions.latest()
    if session is None:
        raise HTTPException(404, "No active session")
    interval = 1.0 / max(1.0, request.app.state.settings.mjpeg_max_fps)

    async def frames():
        boundary = b"--frame\r\nContent-Type: image/jpeg\r\n\r\n"
        last_version = -1
        session.viewers += 1
        try:
            while not session.closed and not await request.is_disconnected():
                if session.annotated_version != last_version and session.latest_annotated:
                    last_version = session.annotated_version
                    yield boundary + session.latest_annotated + b"\r\n"
                await asyncio.sleep(interval)
        finally:
            session.viewers = max(0, session.viewers - 1)

    return StreamingResponse(
        frames(),
        media_type="multipart/x-mixed-replace; boundary=frame",
        headers={"Cache-Control": "no-store"},
    )
