"""
server2.py
----------
FastAPI-based real-time object detection server using the custom YOLO-World model
(visualimp_world.pt) from additional/yoloworld.py, with the same UI, voice
assistant, and streaming architecture as server.py.

Mobile usage
------------
1. Run:  uvicorn server2:app --host 0.0.0.0 --port 8000
2. Open your phone browser -> http://<PC-LAN-IP>:8000
3. Grant camera permission and tap "Start Assistant".
   The page sends JPEG frames to /stream/push and you see
   the annotated result live via /stream/output (MJPEG).

Endpoints
---------
GET  /                  -> HTML control page (works in mobile browser)
POST /detect            -> Single frame: send image, get JSON detections
POST /stream/push       -> Push a raw JPEG frame for processing
GET  /stream/output     -> MJPEG stream of annotated frames
GET  /health            -> {"status": "ok", "model": "visualimp_world", ...}
"""

import asyncio
import base64
import json
import os
import time
import uuid
from contextlib import asynccontextmanager
from pathlib import Path

import cv2
import httpx
import numpy as np
import torch
from fastapi import FastAPI, File, UploadFile, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.responses import HTMLResponse, StreamingResponse, JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from ultralytics import YOLO

# ---------------------------------------------------------------------------
# Environment configuration
# ---------------------------------------------------------------------------
_BASE_DIR = Path(__file__).resolve().parent
_env_file = _BASE_DIR / ".env"
if _env_file.exists():
    with open(_env_file, "r", encoding="utf-8") as _f:
        for _line in _f:
            _line = _line.strip()
            if _line and not _line.startswith("#") and "=" in _line:
                _k, _v = _line.split("=", 1)
                os.environ.setdefault(_k.strip(), _v.strip().strip('"').strip("'"))

# ---------------------------------------------------------------------------
# Voice Assistant (Sarvam AI Text-to-Speech Engine)
# ---------------------------------------------------------------------------
class VoiceAssistant:
    """
    Manages Sarvam AI Text-to-Speech synthesis and dispatching.
    Implements single-slot latest-only queue, change-detection, and cooldown debouncing
    to prevent audio stutter, queue backlog, and repetitive spam.
    """
    def __init__(self):
        self.api_key = os.getenv("SARVAM_API_KEY", "").strip()
        self.last_signature: str | None = None
        self.last_speech_time: float = 0.0
        self.is_synthesizing: bool = False
        self.cooldown_seconds: float = 2.5   # minimum time between spoken alerts
        self.repeat_cooldown: float = 6.0    # re-announce persistent obstacle after 6s
        self.empty_frames_count: int = 0
        self.pending_audio_b64: str | None = None
        self._lock = asyncio.Lock()

    def reload_key(self):
        self.api_key = os.getenv("SARVAM_API_KEY", "").strip()

    def should_trigger(self, detections: list[dict]) -> tuple[bool, str | None]:
        if not self.api_key:
            self.reload_key()
            if not self.api_key:
                return False, None

        now = time.time()
        if (now - self.last_speech_time) < self.cooldown_seconds:
            return False, None

        if not detections:
            self.empty_frames_count += 1
            if self.empty_frames_count > 15:  # ~1.5s without obstacles resets signature
                self.last_signature = None
            return False, None

        self.empty_frames_count = 0

        # Prioritize by urgency: VERY NEAR (0), NEAR (1), MEDIUM (2), FAR (3)
        priority_map = {"VERY NEAR": 0, "NEAR": 1, "MEDIUM": 2, "FAR": 3}
        target = min(
            detections,
            key=lambda d: (
                priority_map.get(d["distance"], 99),
                -((d["bbox"][2] - d["bbox"][0]) * (d["bbox"][3] - d["bbox"][1]))
            )
        )

        sig = f"{target['label']}_{target['distance']}_{target['direction']}"

        # Trigger if obstacle changed or repeat interval elapsed
        if sig != self.last_signature:
            trigger = True
        elif (now - self.last_speech_time) >= self.repeat_cooldown:
            trigger = True
        else:
            trigger = False

        if not trigger:
            return False, None

        label = target["label"]
        dist = target["distance"].lower()
        direction = target["direction"].lower()

        if direction == "center":
            loc_str = "ahead"
        elif direction == "left":
            loc_str = "on your left"
        else:
            loc_str = "on your right"

        if target["distance"] == "VERY NEAR":
            phrase = f"Warning, {label} very close {loc_str}"
        elif target["distance"] == "NEAR":
            phrase = f"Caution, {label} near {loc_str}"
        else:
            phrase = f"{label} {dist} {loc_str}"

        self.last_signature = sig
        self.last_speech_time = now
        return True, phrase

    async def generate_speech_async(self, phrase: str):
        if self.is_synthesizing or not self.api_key:
            return
        self.is_synthesizing = True
        try:
            url = "https://api.sarvam.ai/text-to-speech"
            headers = {
                "api-subscription-key": self.api_key,
                "Content-Type": "application/json",
            }
            model_name = os.getenv("SARVAM_MODEL", "bulbul:v3").strip()
            speaker = os.getenv("SARVAM_SPEAKER", "shubh").strip()
            language_code = os.getenv("SARVAM_LANGUAGE", "en-IN").strip()

            # Bulbul:v3 request payload specification
            payload = {
                "text": phrase,
                "language_code": language_code,
                "model": model_name,
                "speaker": speaker,
                "pace": 1.15,
                "speech_sample_rate": 16000,
            }
            async with httpx.AsyncClient(timeout=4.0) as client:
                res = await client.post(url, headers=headers, json=payload)
                # Resilient fallback if legacy endpoint format is required
                if res.status_code == 422 and "inputs" in res.text:
                    legacy_payload = {
                        "inputs": [phrase],
                        "target_language_code": language_code,
                        "speaker": "meera",
                        "pace": 1.15,
                        "speech_sample_rate": 16000,
                        "model": "bulbul:v1",
                    }
                    res = await client.post(url, headers=headers, json=legacy_payload)

                if res.status_code == 200:
                    data = res.json()
                    audios = data.get("audios", [])
                    if audios:
                        async with self._lock:
                            self.pending_audio_b64 = audios[0]
                else:
                    print(f"[tts] Sarvam API error ({res.status_code}): {res.text}")
        except Exception as e:
            print(f"[tts] Synthesis failed: {e}")
        finally:
            self.is_synthesizing = False

    async def pop_pending_audio(self) -> str | None:
        async with self._lock:
            audio = self.pending_audio_b64
            self.pending_audio_b64 = None
            return audio


voice_assistant = VoiceAssistant()

# ---------------------------------------------------------------------------
# Model – loaded once at startup
# ---------------------------------------------------------------------------
MODEL_PATH = _BASE_DIR / "visualimp_world.pt"
CONF_THRESHOLD = 0.15
USE_CUDA = torch.cuda.is_available()
DEVICE = 0 if USE_CUDA else "cpu"
model: YOLO | None = None
_inference_lock = asyncio.Lock()


@asynccontextmanager
async def lifespan(app: FastAPI):
    global model
    print(f"[server] Loading VisualImp YOLO-World model from {MODEL_PATH} ...")
    model = YOLO(str(MODEL_PATH))
    device_label = f"CUDA ({torch.cuda.get_device_name(0)})" if USE_CUDA else "CPU"
    print(f"[server] Model ready ({len(model.names)} classes, device={device_label})")
    key_status = "Configured" if voice_assistant.api_key else "Not set (set SARVAM_API_KEY in .env)"
    model_name = os.getenv("SARVAM_MODEL", "bulbul:v3").strip()
    print(f"[server] Sarvam AI Voice Assistant ({model_name}): {key_status}")
    yield
    print("[server] Shutting down.")


app = FastAPI(title="VisualImp YOLO-World Detection Server", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# ---------------------------------------------------------------------------
# Shared latest-annotated-frame store
# ---------------------------------------------------------------------------
_latest_frame: bytes | None = None
_frame_lock = asyncio.Lock()


# ---------------------------------------------------------------------------
# Core detection logic (YOLO-World logic from additional/yoloworld.py)
# ---------------------------------------------------------------------------
def run_detection(frame: np.ndarray) -> tuple[np.ndarray, list[dict]]:
    """
    Run YOLO-World detection on *frame* and return:
      - annotated frame (numpy array, BGR)
      - list of detection dicts
    """
    if model is None:
        raise RuntimeError("Model is not loaded")

    height_px, width_px = frame.shape[:2]
    results = model.predict(
        frame,
        conf=CONF_THRESHOLD,
        device=DEVICE,
        verbose=False,
    )

    detections = []

    for box in results[0].boxes:
        cls = int(box.cls)
        label = model.names[cls]
        confidence = float(box.conf)

        x1, y1, x2, y2 = map(int, box.xyxy[0])

        box_width = x2 - x1
        box_height = y2 - y1
        area = box_width * box_height
        center_x = (x1 + x2) / 2

        # -- Direction -------------------------------------------------------
        if center_x < width_px / 3:
            direction = "LEFT"
        elif center_x < 2 * width_px / 3:
            direction = "CENTER"
        else:
            direction = "RIGHT"

        # -- Approximate Distance --------------------------------------------
        if area > 90000:
            distance = "VERY NEAR"
            color = (0, 0, 255)
        elif area > 40000:
            distance = "NEAR"
            color = (0, 140, 255)
        elif area > 15000:
            distance = "MEDIUM"
            color = (0, 255, 255)
        else:
            distance = "FAR"
            color = (0, 255, 0)

        # -- Draw Bounding Box -----------------------------------------------
        cv2.rectangle(frame, (x1, y1), (x2, y2), color, 2)

        cv2.putText(frame, f"{label} {confidence:.2f}", (x1, max(20, y1 - 40)),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.6, color, 2)
        cv2.putText(frame, direction, (x1, max(20, y1 - 20)),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.6, color, 2)
        cv2.putText(frame, distance, (x1, min(height_px - 10, y2 + 20)),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.6, color, 2)

        # -- Warning overlay -------------------------------------------------
        if distance in ("VERY NEAR", "NEAR"):
            cv2.putText(
                frame,
                f"WARNING: {label} AHEAD",
                (30, 40),
                cv2.FONT_HERSHEY_DUPLEX,
                1,
                (0, 0, 255),
                3,
            )

        detections.append(
            {
                "label": label,
                "confidence": round(confidence, 3),
                "bbox": [x1, y1, x2, y2],
                "direction": direction,
                "distance": distance,
            }
        )

    return frame, detections


def _decode_upload(data: bytes) -> np.ndarray:
    """Decode raw JPEG/PNG bytes to BGR numpy array."""
    arr = np.frombuffer(data, dtype=np.uint8)
    frame = cv2.imdecode(arr, cv2.IMREAD_COLOR)
    if frame is None:
        raise ValueError("Could not decode image bytes")
    return frame


def _encode_jpeg(frame: np.ndarray, quality: int = 80) -> bytes:
    """Encode BGR numpy array to JPEG bytes."""
    ok, buf = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, quality])
    if not ok:
        raise RuntimeError("JPEG encode failed")
    return buf.tobytes()


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------

@app.get("/health")
async def health():
    return {
        "status": "ok",
        "model": "visualimp_world",
        "device": "cuda" if USE_CUDA else "cpu",
        "classes": len(model.names) if model is not None else 0,
    }


@app.post("/detect")
async def detect(file: UploadFile = File(...)):
    """
    Single-frame detection.
    POST a JPEG/PNG image and receive JSON list of detections
    plus a base64-encoded annotated image.
    """
    data = await file.read()
    try:
        frame = _decode_upload(data)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    async with _inference_lock:
        annotated, detections = await asyncio.to_thread(run_detection, frame)
    jpeg = _encode_jpeg(annotated)

    return JSONResponse(
        {
            "detections": detections,
            "annotated_frame_b64": base64.b64encode(jpeg).decode(),
        }
    )


@app.post("/stream/push")
async def stream_push(file: UploadFile = File(...)):
    """
    Continuous push endpoint.
    Mobile sends raw JPEG frames here as multipart/form-data.
    The server processes them and stores the annotated frame for /stream/output.
    Returns a lightweight JSON ack with detection count.
    """
    global _latest_frame

    data = await file.read()
    try:
        frame = _decode_upload(data)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    async with _inference_lock:
        annotated, detections = await asyncio.to_thread(run_detection, frame)
    jpeg = _encode_jpeg(annotated)

    async with _frame_lock:
        _latest_frame = jpeg

    # Evaluate voice trigger
    should_speak, phrase = voice_assistant.should_trigger(detections)
    if should_speak and phrase:
        asyncio.create_task(voice_assistant.generate_speech_async(phrase))

    # Retrieve any ready synthesized audio to stream back to the client
    audio_b64 = await voice_assistant.pop_pending_audio()

    return {
        "ok": True,
        "detections": len(detections),
        "detections_detail": detections,
        "audio_b64": audio_b64,
        "spoken_phrase": phrase if should_speak else None,
    }


async def _mjpeg_generator():
    """Async generator that yields MJPEG boundary frames."""
    boundary = b"--frame\r\nContent-Type: image/jpeg\r\n\r\n"
    while True:
        async with _frame_lock:
            frame = _latest_frame

        if frame is not None:
            yield boundary + frame + b"\r\n"
        else:
            await asyncio.sleep(0.05)
            continue

        await asyncio.sleep(1 / 30)  # cap at ~30 fps pull rate


@app.get("/stream/output")
async def stream_output():
    """
    MJPEG output stream.  Open this URL in any browser or <img> tag:
      http://<PC-IP>:8000/stream/output
    """
    return StreamingResponse(
        _mjpeg_generator(),
        media_type="multipart/x-mixed-replace; boundary=frame",
    )


# ---------------------------------------------------------------------------
# Communication Layer: WebSocket Manager, Frame Streaming & Command Routing
# ---------------------------------------------------------------------------
class ClientSession:
    """Per-client session with latest-frame-wins buffer and isolated voice state."""

    def __init__(self, session_id: str, ws: WebSocket):
        self.session_id = session_id
        self.ws = ws
        self.latest_frame: bytes | None = None
        self.frame_event = asyncio.Event()
        self.send_annotated: bool = False
        self.muted: bool = False
        self.closed: bool = False
        self.voice = VoiceAssistant()


class WebSocketManager:
    """Manages active WebSocket client sessions."""

    def __init__(self):
        self.sessions: dict[str, ClientSession] = {}

    async def connect(self, ws: WebSocket) -> ClientSession:
        await ws.accept()
        session_id = uuid.uuid4().hex[:8]
        session = ClientSession(session_id, ws)
        self.sessions[session_id] = session
        print(f"[ws] Client {session_id} connected (active={len(self.sessions)})")
        return session

    def disconnect(self, session: ClientSession):
        session.closed = True
        session.frame_event.set()
        self.sessions.pop(session.session_id, None)
        print(f"[ws] Client {session.session_id} disconnected (active={len(self.sessions)})")


ws_manager = WebSocketManager()


async def _handle_ws_command(session: ClientSession, raw_text: str):
    """Route JSON control commands from the client."""
    try:
        msg = json.loads(raw_text)
    except json.JSONDecodeError:
        await session.ws.send_json({"type": "error", "detail": "Invalid JSON command"})
        return

    cmd_type = msg.get("type")
    if cmd_type == "set_view":
        session.send_annotated = msg.get("view") == "annotated"
        await session.ws.send_json({"type": "ack", "cmd": "set_view", "view": "annotated" if session.send_annotated else "camera"})
    elif cmd_type == "set_mute":
        session.muted = bool(msg.get("muted", False))
        await session.ws.send_json({"type": "ack", "cmd": "set_mute", "muted": session.muted})
    elif cmd_type == "ping":
        await session.ws.send_json({"type": "pong", "ts": msg.get("ts")})
    else:
        await session.ws.send_json({"type": "error", "detail": f"Unknown command: {cmd_type}"})


async def _ws_inference_worker(session: ClientSession):
    """Process only the latest received frame for this session (zero queue backlog)."""
    while not session.closed:
        await session.frame_event.wait()
        if session.closed:
            break

        frame_bytes = session.latest_frame
        session.latest_frame = None
        session.frame_event.clear()
        if not frame_bytes:
            continue

        try:
            frame = _decode_upload(frame_bytes)
        except ValueError:
            continue

        t0 = time.perf_counter()
        async with _inference_lock:
            annotated, detections = await asyncio.to_thread(run_detection, frame)
        inference_ms = round((time.perf_counter() - t0) * 1000, 1)

        annotated_b64 = None
        if session.send_annotated:
            jpeg = await asyncio.to_thread(_encode_jpeg, annotated)
            annotated_b64 = base64.b64encode(jpeg).decode()

        should_speak = False
        phrase = None
        audio_b64 = None
        if not session.muted:
            should_speak, phrase = session.voice.should_trigger(detections)
            if should_speak and phrase:
                asyncio.create_task(session.voice.generate_speech_async(phrase))
            audio_b64 = await session.voice.pop_pending_audio()

        if session.closed:
            break

        await session.ws.send_json(
            {
                "type": "detection",
                "detections": len(detections),
                "detections_detail": detections,
                "annotated_frame_b64": annotated_b64,
                "audio_b64": audio_b64,
                "spoken_phrase": phrase if should_speak else None,
                "inference_ms": inference_ms,
            }
        )


@app.websocket("/ws/stream")
async def ws_stream(ws: WebSocket):
    """
    Full-duplex WebSocket endpoint for real-time frame streaming + command routing.
    - Client sends binary JPEG frames (latest-frame-wins) or JSON text commands.
    - Server pushes detection JSON, optional annotated frame, and TTS audio.
    """
    session = await ws_manager.connect(ws)
    worker = asyncio.create_task(_ws_inference_worker(session))
    try:
        while True:
            message = await ws.receive()
            if message.get("type") == "websocket.disconnect":
                break
            if message.get("bytes") is not None:
                session.latest_frame = message["bytes"]
                session.frame_event.set()
            elif message.get("text") is not None:
                await _handle_ws_command(session, message["text"])
    except WebSocketDisconnect:
        pass
    except Exception as e:
        print(f"[ws] Session {session.session_id} error: {e}")
    finally:
        ws_manager.disconnect(session)
        worker.cancel()
        try:
            await worker
        except asyncio.CancelledError:
            pass


# ---------------------------------------------------------------------------
# Mobile-friendly HTML control page
# ---------------------------------------------------------------------------
HTML_PAGE = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>VisualImp</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap" rel="stylesheet">
<style>
  :root {
    --bg: #f8fafc;
    --surface: #ffffff;
    --border: #e2e8f0;
    --text: #0f172a;
    --text-muted: #64748b;
    --accent: #2563eb;
    --danger: #dc2626;
    --warning: #ca8a04;
    --success: #16a34a;
    --radius: 12px;
  }
  * { box-sizing: border-box; margin: 0; padding: 0; }
  body {
    background: var(--bg);
    color: var(--text);
    font-family: 'Inter', system-ui, -apple-system, sans-serif;
    min-height: 100vh;
    display: flex;
    flex-direction: column;
    align-items: center;
    padding: 32px 16px;
    gap: 24px;
  }
  header {
    text-align: center;
  }
  h1 {
    font-size: 1.75rem;
    font-weight: 700;
    color: var(--text);
    margin-bottom: 4px;
  }
  .subtitle {
    font-size: 0.9rem;
    color: var(--text-muted);
  }
  .container {
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: var(--radius);
    padding: 24px;
    width: 100%;
    max-width: 480px;
    box-shadow: 0 4px 6px -1px rgba(0, 0, 0, 0.05), 0 2px 4px -2px rgba(0, 0, 0, 0.05);
  }
  .top-bar {
    display: flex;
    justify-content: space-between;
    align-items: center;
    margin-bottom: 16px;
  }
  .status-indicator {
    display: flex;
    align-items: center;
    gap: 8px;
    font-size: 0.85rem;
    font-weight: 500;
    color: var(--text-muted);
  }
  .speaker-btn {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    background: #eff6ff;
    border: 1px solid #bfdbfe;
    color: var(--accent);
    border-radius: 999px;
    padding: 6px 12px;
    font-size: 0.82rem;
    font-weight: 600;
    cursor: pointer;
    transition: all 0.2s ease;
    user-select: none;
  }
  .speaker-btn:hover {
    background: #dbeafe;
  }
  .speaker-btn.muted {
    background: #f1f5f9;
    border-color: var(--border);
    color: var(--text-muted);
  }
  .voice-banner {
    display: none;
    background: #eff6ff;
    border: 1px solid #bfdbfe;
    border-radius: 8px;
    padding: 10px 14px;
    margin-bottom: 14px;
    font-size: 0.85rem;
    font-weight: 500;
    color: #1e40af;
    align-items: center;
    gap: 8px;
    animation: fadeIn 0.2s ease;
  }
  @keyframes fadeIn {
    from { opacity: 0; transform: translateY(-4px); }
    to { opacity: 1; transform: translateY(0); }
  }
  .dot {
    width: 8px;
    height: 8px;
    border-radius: 50%;
    background: #cbd5e1;
    transition: background-color 0.3s;
  }
  .dot.live {
    background: var(--success);
    box-shadow: 0 0 0 4px rgba(22, 163, 74, 0.2);
  }
  .dot.error {
    background: var(--danger);
  }
  video, img {
    width: 100%;
    border-radius: var(--radius);
    background: #f1f5f9;
    display: block;
    margin-bottom: 16px;
    border: 1px solid var(--border);
  }
  #annotatedImg { display: none; }
  .video-hidden {
    position: fixed;
    width: 1px;
    height: 1px;
    opacity: 0;
    pointer-events: none;
    z-index: -1;
    margin: 0;
    border: none;
  }
  canvas { display: none; }
  
  .view-toggle {
    display: flex;
    gap: 8px;
    margin-bottom: 16px;
  }
  .toggle-btn {
    flex: 1;
    padding: 10px;
    border: 1px solid var(--border);
    background: var(--surface);
    border-radius: 8px;
    color: var(--text-muted);
    font-size: 0.85rem;
    font-weight: 500;
    cursor: pointer;
    transition: all 0.15s ease;
  }
  .toggle-btn.active {
    background: #eff6ff;
    color: var(--accent);
    border-color: #bfdbfe;
  }
  
  .btn {
    width: 100%;
    padding: 16px;
    border: none;
    border-radius: var(--radius);
    font-size: 1rem;
    font-weight: 600;
    cursor: pointer;
    transition: all 0.2s;
    text-align: center;
  }
  .btn-start {
    background: var(--accent);
    color: #ffffff;
  }
  .btn-start:hover {
    background: #1d4ed8;
  }
  .btn-stop {
    background: #1e293b;
    color: #ffffff;
    display: none;
  }
  .btn-stop:hover {
    background: #0f172a;
  }
  
  .detections-title {
    font-size: 0.85rem;
    font-weight: 600;
    text-transform: uppercase;
    letter-spacing: 0.05em;
    color: var(--text-muted);
    margin: 20px 0 10px 0;
  }
  .detections-list {
    display: flex;
    flex-direction: column;
    gap: 8px;
    max-height: 200px;
    overflow-y: auto;
  }
  .det-item {
    background: #f8fafc;
    border: 1px solid var(--border);
    border-radius: 8px;
    padding: 12px;
    font-size: 0.9rem;
    display: flex;
    justify-content: space-between;
    align-items: center;
    border-left: 4px solid var(--border);
  }
  .det-item.near   { border-left-color: var(--danger); background: #fef2f2; }
  .det-item.medium { border-left-color: var(--warning); background: #fef9c3; }
  .det-item.far    { border-left-color: var(--success); background: #f0fdf4; }
  
  .empty-msg {
    color: var(--text-muted);
    font-size: 0.85rem;
    text-align: center;
    padding: 12px;
    border: 1px dashed var(--border);
    border-radius: 8px;
  }
  
  .secure-tip {
    margin-top: 20px;
    padding: 14px;
    background: #fffbeb;
    border: 1px solid #fef08a;
    border-radius: 8px;
    font-size: 0.8rem;
    color: #713f12;
    line-height: 1.4;
    display: none;
  }
  .secure-tip code {
    background: #fef9c3;
    padding: 2px 4px;
    border-radius: 4px;
    font-family: monospace;
    font-size: 0.85rem;
  }
</style>
</head>
<body>

<header>
  <h1>VisualImp</h1>
  <p class="subtitle">Assistive Detection Feed (YOLO-World)</p>
</header>

<div class="container">
  <div class="top-bar">
    <div class="status-indicator">
      <div class="dot" id="statusDot"></div>
      <span id="statusText">Ready</span>
    </div>
    <button class="speaker-btn" id="btnSpeaker" onclick="toggleSpeaker()" title="Toggle voice audio output">
      <span id="speakerIcon">🔊</span>
      <span id="speakerText">Voice On</span>
    </button>
  </div>

  <div class="voice-banner" id="voiceBanner">
    <span>🗣️</span>
    <span id="voiceText"></span>
  </div>

  <div class="view-toggle">
    <button class="toggle-btn active" id="btnViewCamera"    onclick="setView('camera')">Camera View</button>
    <button class="toggle-btn"        id="btnViewAnnotated" onclick="setView('annotated')">Processed View</button>
  </div>

  <video id="video" autoplay playsinline muted></video>
  <canvas id="canvas"></canvas>
  <img id="annotatedImg" alt="Annotated feed">

  <button class="btn btn-start" id="btnStart" onclick="startStream()">Start Assistant</button>
  <button class="btn btn-stop"  id="btnStop"  onclick="stopStream()">Stop Assistant</button>

  <div class="secure-tip" id="secureTip">
    <strong>Camera Access Blocked (Insecure Origin):</strong><br>
    Browsers block camera access over non-HTTPS connections. To fix this:<br>
    1. Open Chrome on your phone.<br>
    2. Go to <code>chrome://flags/#unsafely-treat-insecure-origin-as-secure</code><br>
    3. Enable the setting and add: <code id="lanUrl">http://...</code><br>
    4. Relaunch Chrome.
  </div>

  <div class="detections-title">Objects in View</div>
  <div class="detections-list" id="detectionsList">
    <p class="empty-msg">No items detected</p>
  </div>
</div>

<script>
const BASE = window.location.origin;
const WS_URL = (window.location.protocol === 'https:' ? 'wss://' : 'ws://') + window.location.host + '/ws/stream';
let streaming = false;
let captureTimer = null;
let currentView = 'camera';
let speakerEnabled = true;
let activeAudio = null;
let bannerTimer = null;
let ws = null;
let inFlight = false;
let inFlightTimer = null;

const video         = document.getElementById('video');
const canvas        = document.getElementById('canvas');
const ctx           = canvas.getContext('2d');
const annotatedImg  = document.getElementById('annotatedImg');
const statusDot     = document.getElementById('statusDot');
const statusText    = document.getElementById('statusText');
const secureTip     = document.getElementById('secureTip');

// Pre-fill LAN URL tip
document.getElementById('lanUrl').textContent = BASE;

function toggleSpeaker() {
  speakerEnabled = !speakerEnabled;
  const btn = document.getElementById('btnSpeaker');
  const icon = document.getElementById('speakerIcon');
  const text = document.getElementById('speakerText');
  if (speakerEnabled) {
    btn.classList.remove('muted');
    icon.textContent = '🔊';
    text.textContent = 'Voice On';
  } else {
    btn.classList.add('muted');
    icon.textContent = '🔇';
    text.textContent = 'Voice Muted';
    if (activeAudio) {
      activeAudio.pause();
      activeAudio = null;
    }
  }
  if (ws && ws.readyState === WebSocket.OPEN) {
    ws.send(JSON.stringify({ type: 'set_mute', muted: !speakerEnabled }));
  }
}

function showVoiceBanner(phrase) {
  if (!phrase) return;
  const banner = document.getElementById('voiceBanner');
  const text = document.getElementById('voiceText');
  text.textContent = phrase;
  banner.style.display = 'flex';
  clearTimeout(bannerTimer);
  bannerTimer = setTimeout(() => {
    banner.style.display = 'none';
  }, 3500);
}

function playAudioBase64(b64, phrase) {
  if (phrase) {
    showVoiceBanner(phrase);
  }
  if (!speakerEnabled || !b64) return;
  try {
    if (activeAudio) {
      activeAudio.pause();
      activeAudio = null;
    }
    activeAudio = new Audio('data:audio/wav;base64,' + b64);
    activeAudio.play().catch(e => {
      console.warn('Audio playback prevented or interrupted:', e);
    });
  } catch (err) {
    console.error('Audio initialization error:', err);
  }
}

function sendViewCommand() {
  if (ws && ws.readyState === WebSocket.OPEN) {
    ws.send(JSON.stringify({ type: 'set_view', view: currentView }));
  }
}

function connectWebSocket() {
  if (ws && (ws.readyState === WebSocket.OPEN || ws.readyState === WebSocket.CONNECTING)) {
    return;
  }
  ws = new WebSocket(WS_URL);
  ws.binaryType = 'arraybuffer';

  ws.onopen = () => {
    inFlight = false;
    setStatus('live', 'Active (WS)');
    ws.send(JSON.stringify({ type: 'set_view', view: currentView }));
    ws.send(JSON.stringify({ type: 'set_mute', muted: !speakerEnabled }));
  };

  ws.onmessage = (evt) => {
    if (typeof evt.data !== 'string') return;
    let data;
    try {
      data = JSON.parse(evt.data);
    } catch {
      return;
    }
    if (data.type === 'detection') {
      inFlight = false;
      clearTimeout(inFlightTimer);
      renderDetections(data.detections_detail);
      if (currentView === 'annotated' && data.annotated_frame_b64) {
        annotatedImg.src = 'data:image/jpeg;base64,' + data.annotated_frame_b64;
      }
      if (data.audio_b64 || data.spoken_phrase) {
        playAudioBase64(data.audio_b64, data.spoken_phrase);
      }
    }
  };

  ws.onclose = () => {
    inFlight = false;
    clearTimeout(inFlightTimer);
    if (streaming) {
      setStatus('', 'Reconnecting...');
      setTimeout(connectWebSocket, 1000);
    }
  };

  ws.onerror = () => {
    inFlight = false;
  };
}

function disconnectWebSocket() {
  if (ws) {
    ws.onclose = null;
    ws.close();
    ws = null;
  }
  inFlight = false;
  clearTimeout(inFlightTimer);
}

function setView(v) {
  currentView = v;
  document.getElementById('btnViewCamera').classList.toggle('active', v === 'camera');
  document.getElementById('btnViewAnnotated').classList.toggle('active', v === 'annotated');
  video.classList.toggle('video-hidden', v !== 'camera');
  annotatedImg.style.display = v === 'annotated' ? 'block' : 'none';
  if (v !== 'annotated') {
    annotatedImg.removeAttribute('src');
  }
  sendViewCommand();
}

function setStatus(state, msg) {
  statusDot.className = 'dot ' + state;
  statusText.textContent = msg;
}

async function startStream() {
  setStatus('', 'Initializing...');
  secureTip.style.display = 'none';
  
  // Pre-unlock mobile browser audio context via user interaction gesture
  try {
    const silent = new Audio("data:audio/wav;base64,UklGRigAAABXQVZFZm10IBIAAAABAAEARKwAAIhYAQACABAAAABkYXRhAgAAAAEA");
    silent.play().catch(() => {});
  } catch (e) {}

  if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
    setStatus('error', 'Camera API unavailable');
    secureTip.style.display = 'block';
    return;
  }

  try {
    const stream = await navigator.mediaDevices.getUserMedia({
      video: { facingMode: 'environment', width: { ideal: 640 }, height: { ideal: 480 } },
      audio: false
    });
    video.srcObject = stream;
    await new Promise(r => { video.onloadedmetadata = r; });
    await video.play().catch(() => {});
    canvas.width  = video.videoWidth;
    canvas.height = video.videoHeight;
    streaming = true;
    document.getElementById('btnStart').style.display = 'none';
    document.getElementById('btnStop').style.display  = 'block';
    setStatus('live', 'Connecting...');
    connectWebSocket();
    scheduleCapture();
  } catch(e) {
    setStatus('error', 'Unable to access camera: ' + e.message);
  }
}

function stopStream() {
  streaming = false;
  clearTimeout(captureTimer);
  if (activeAudio) {
    activeAudio.pause();
    activeAudio = null;
  }
  const tracks = video.srcObject ? video.srcObject.getTracks() : [];
  tracks.forEach(t => t.stop());
  video.srcObject = null;
  disconnectWebSocket();
  annotatedImg.removeAttribute('src');
  document.getElementById('btnStart').style.display = 'block';
  document.getElementById('btnStop').style.display  = 'none';
  setStatus('', 'Stopped');
}

async function captureAndSend() {
  if (!streaming) return;
  if (!ws || ws.readyState !== WebSocket.OPEN || inFlight || ws.bufferedAmount > 131072) {
    scheduleCapture();
    return;
  }

  ctx.drawImage(video, 0, 0);
  const blob = await new Promise(r => canvas.toBlob(r, 'image/jpeg', 0.65));
  if (!blob) {
    scheduleCapture();
    return;
  }

  try {
    const buf = await blob.arrayBuffer();
    if (ws && ws.readyState === WebSocket.OPEN && streaming) {
      inFlight = true;
      clearTimeout(inFlightTimer);
      inFlightTimer = setTimeout(() => { inFlight = false; }, 2500);
      ws.send(buf);
    }
  } catch(e) {
    inFlight = false;
  }
  scheduleCapture();
}

function scheduleCapture() {
  if (streaming) captureTimer = setTimeout(captureAndSend, 100); // 10 fps
}

function renderDetections(dets) {
  const el = document.getElementById('detectionsList');
  if (!dets || dets.length === 0) {
    el.innerHTML = '<p class="empty-msg">No items detected</p>';
    return;
  }
  el.innerHTML = dets.map(d => {
    const cls = d.distance === 'FAR' ? 'far' : d.distance === 'MEDIUM' ? 'medium' : 'near';
    return '<div class="det-item ' + cls + '">' +
      '<span><strong>' + d.label + '</strong> &middot; ' + d.direction + ' &middot; ' + d.distance + '</span>' +
      '</div>';
  }).join('');
}
</script>
</body>
</html>"""


@app.get("/", response_class=HTMLResponse)
async def index():
    return HTMLResponse(content=HTML_PAGE)


if __name__ == "__main__":
    import socket
    import uvicorn

    def get_local_ip():
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            # Connect to a dummy address to resolve the active local network interface IP
            s.connect(('10.254.254.254', 1))
            ip = s.getsockname()[0]
        except Exception:
            ip = '127.0.0.1'
        finally:
            s.close()
        return ip

    local_ip = get_local_ip()
    print(f"\n" + "="*60)
    print(f"VisualImp YOLO-World Server Starting Ready!")
    print(f"Local URL:  http://localhost:8000")
    print(f"LAN/Wi-Fi:  http://{local_ip}:8000")
    print(f"Please open http://{local_ip}:8000 on your mobile device to test.")
    print("="*60 + "\n")

    uvicorn.run("server2:app", host="0.0.0.0", port=8000, reload=True)
