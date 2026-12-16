# VisualImp — Agent Handoff & System Context (`collab.md`)

This document summarizes the current codebase, environment setup, architecture, and changes made so far so another agent can pick up immediately without re-discovering context.

---

## 1. Repository Map

| File / Folder | Status | Purpose |
| :--- | :--- | :--- |
| [`server.py`](file:///c:/dev/visualimp/server.py) | Baseline (untouched) | Original FastAPI backend using `yolo11n.pt` (80 COCO classes), Sarvam AI `bulbul:v3` TTS (`VoiceAssistant`), HTTP `/stream/push` + MJPEG `/stream/output`, and inline mobile UI (`HTML_PAGE`). |
| [`server2.py`](file:///c:/dev/visualimp/server2.py) | Active development | New FastAPI backend using YOLO-World (`visualimp_world.pt`), auto-CUDA support, threaded inference, and a full-duplex WebSocket pipeline (`/ws/stream`) with per-client sessions and command routing. |
| [`visualimp_world.pt`](file:///c:/dev/visualimp/visualimp_world.pt) | Reconstructed (gitignored) | Repacked PyTorch checkpoint (`25,907,819` bytes, `ZIP_STORED`) built from `additional/visualimp_world.pt/visualimp_world/`. Contains **87 classes** (80 COCO + 7 custom hazard classes). |
| `additional/` | Reference drop (gitignored) | Original teammate zip contents: [`additional/yoloworld.py`](file:///c:/dev/visualimp/additional/yoloworld.py) (offline video script) and the accidentally-extracted `visualimp_world.pt/` directory tree. |
| [`inference.py`](file:///c:/dev/visualimp/inference.py) | Baseline | Original offline video detection script for `yolo11n.pt`. |
| [`architecture.jpeg`](file:///c:/dev/visualimp/architecture.jpeg) | Target spec | Full system architecture diagram (React frontend, WebSocket Communication Layer, Perception Engine, Environmental Scene Manager, Reactive & Cognitive Intelligence, Audio Management, Data Management). |
| [`bottleneck.md`](file:///c:/dev/visualimp/bottleneck.md) | Docs | Analysis of the HTTP/MJPEG bottlenecks (event-loop blocking, MJPEG reconnect storm, infinite MJPEG, 5-step frame conversion pipeline). |
| [`context.md`](file:///c:/dev/visualimp/context.md) & [`summary.md`](file:///c:/dev/visualimp/summary.md) | Docs | Detailed documentation of `server.py` and project roadmap. |
| [`requirements.txt`](file:///c:/dev/visualimp/requirements.txt) | Config | Base dependencies (`opencv-python`, `httpx`, `numpy`, `fastapi`, `uvicorn`, `ultralytics`, `python-dotenv`). |
| [`.gitignore`](file:///c:/dev/visualimp/.gitignore) | Config | Ignores `venv/`, `.env`, `*.pt`, `additional/`, `__pycache__/`, media files, `*.db`, `node_modules/`, etc. |
| `.env` | Local secrets (gitignored) | Holds `SARVAM_API_KEY` (and optional `SARVAM_MODEL`, `SARVAM_SPEAKER`, `SARVAM_LANGUAGE`). |

---

## 2. Environment & GPU Setup

- **Python Virtual Environment:** `c:\dev\visualimp\venv\` (Python 3.11.9).
- **Hardware:** `NVIDIA GeForce RTX 4060 Laptop GPU` (8188 MiB VRAM), NVIDIA Driver `595.79` (CUDA `13.2`).
- **PyTorch Upgrade Done:** `venv` initially had `torch 2.13.0+cpu`, which caused `torch.cuda.is_available()` to return `False`. Replaced with **`torch 2.11.0+cu128`** and **`torchvision 0.26.0+cu128`**; CUDA is now verified (`torch.cuda.is_available() == True`).
- **Note on Sandbox Testing:** Inside restricted sandboxes, Ultralytics fails to read `C:\Users\aksha\AppData\Roaming\Ultralytics\settings.json` unless `APPDATA` and `YOLO_CONFIG_DIR` point to a writable directory.

### Measured Inference Benchmarks (`640x480` frames)
- **CPU (`torch 2.13.0+cpu`):**
  - `yolo11n.pt` (80 classes): `54.9 ms` avg (~18.23 FPS)
  - `visualimp_world.pt` (87 classes): `121.5 ms` avg (~8.23 FPS)
- **GPU FP16 (`RTX 4060 Laptop GPU`, `torch 2.11.0+cu128`):**
  - `yolo11n.pt`: `30.81 ms` avg (~32.5 FPS)
  - `visualimp_world.pt`: `33.51 ms` avg (~29.8 FPS)

---

## 3. YOLO-World Model Details (`visualimp_world.pt`)

- **No CLIP dependency at runtime:** The teammate already called `set_classes(...)` and saved `visualimp_world.pt` with the vocabulary baked into the weights. Loading `YOLO("visualimp_world.pt")` works offline with standard `ultralytics`.
- **87 Classes:** Standard 80 COCO classes **plus 7 custom assistive/navigation classes**:
  - `stairs`, `staircase`, `pothole`, `open drain`, `uneven pavement`, `road obstacle`, `road crack`
- **Why `visualimp_world.pt` was repacked:** Unzipping the teammate's archive extracted the `.pt` file itself (PyTorch checkpoints are zip files) into `additional/visualimp_world.pt/visualimp_world/...`. It was repacked with `zipfile.ZIP_STORED` into `c:\dev\visualimp\visualimp_world.pt` and verified to load and run inference cleanly.

---

## 4. What We Implemented in `server2.py`

### 4.1 Model & Inference (`run_detection`)
- Loads `visualimp_world.pt` once during FastAPI `lifespan`.
- Auto-detects GPU: `USE_CUDA = torch.cuda.is_available()`, `DEVICE = 0 if USE_CUDA else "cpu"`. *(Note: `half=...` was removed from `model.predict()` to avoid Ultralytics' per-frame deprecation warning.)*
- Uses `CONF_THRESHOLD = 0.15` (from `additional/yoloworld.py`).
- Preserves the exact direction (`LEFT` / `CENTER` / `RIGHT` thirds), area-based proximity (`VERY NEAR > 90k`, `NEAR > 40k`, `MEDIUM > 15k`, else `FAR`), and warning banner (`WARNING: <label> AHEAD`) logic from `server.py`, plus clamped `cv2.putText` coordinates from `additional/yoloworld.py`.
- Runs inference off the asyncio event loop via `await asyncio.to_thread(run_detection, frame)` guarded by `_inference_lock = asyncio.Lock()` so concurrent requests never freeze the event loop or collide on the model instance.

### 4.2 WebSocket Communication Layer (`/ws/stream`)
To solve mobile-data/Wi-Fi lag and align with the **Communication Layer** in [`architecture.jpeg`](file:///c:/dev/visualimp/architecture.jpeg) (FastAPI Backend, WebSocket Manager, Frame Streaming, Command Routing):
- **`ClientSession` & `WebSocketManager` (`ws_manager`):**
  - Each connected client receives a `ClientSession` with an isolated `VoiceAssistant` instance, a **latest-frame-wins** slot (`latest_frame: bytes | None` + `frame_event = asyncio.Event()`), `send_annotated: bool`, and `muted: bool`.
  - Incoming binary JPEG frames overwrite `session.latest_frame` immediately—**zero frame queue / zero backlog** if frames arrive faster than inference.
- **`_ws_inference_worker(session)`:**
  - Wakes on `frame_event`, grabs the latest JPEG, runs detection in a worker thread, evaluates per-session `VoiceAssistant` triggers (unless `session.muted`), and pushes JSON back over the WebSocket (`type: "detection"`, `detections`, `detections_detail`, optional `annotated_frame_b64`, `audio_b64`, `spoken_phrase`, `inference_ms`).
  - **Bandwidth optimization:** `annotated_frame_b64` is **only** JPEG-encoded and sent back when `session.send_annotated` is `True` (`Processed View`).
- **`_handle_ws_command(session, raw_text)`:**
  - Handles JSON control commands over the same WebSocket:
    - `{"type": "set_view", "view": "camera" | "annotated"}`
    - `{"type": "set_mute", "muted": true | false}`
    - `{"type": "ping", "ts": ...}`
- **Legacy HTTP endpoints preserved:** `/health` (returns `status`, `model`, `device`, `classes`), `/detect`, `/stream/push`, `/stream/output`, and `/`.

### 4.3 Mobile Web Client (`HTML_PAGE` inside `server2.py`)
- Streams binary JPEG frames (`canvas.toBlob(..., 'image/jpeg', 0.65)`) over `/ws/stream` instead of HTTP `POST /stream/push` + `/stream/output` MJPEG.
- Uses `inFlight` gating (with a 2500 ms safety timeout), `ws.bufferedAmount > 131072` backpressure check, and automatic reconnect on drop.
- Uses `.video-hidden` (`1px × 1px`, `opacity: 0`, `position: fixed`) instead of `display: none` when switching to `Processed View`, preventing mobile Chrome/Safari from suspending `<video>` frame decoding.
- Sends `set_view` and `set_mute` JSON commands over the WebSocket when UI controls are toggled.

---

## 5. Current Verification State & Open Next Steps

### Important Caveat
- The `/ws/stream` WebSocket backend + JS client edits in [`server2.py`](file:///c:/dev/visualimp/server2.py) have **not yet completed a live end-to-end runtime test** (previous `TestClient` WebSocket runs were interrupted/timed out in the sandbox). **First action for the next session:** start `server2.py` with uvicorn and test `/ws/stream` live on desktop/mobile:
  ```powershell
  c:\dev\visualimp\venv\Scripts\uvicorn.exe server2:app --host 0.0.0.0 --port 8000
  ```

### Target Roadmap (from [`architecture.jpeg`](file:///c:/dev/visualimp/architecture.jpeg) & [`context.md`](file:///c:/dev/visualimp/context.md))
1. **Frontend Migration:** Move from the inline `HTML_PAGE` to a dedicated **React Frontend** (supporting smartphone camera, microphone, voice commands, and audio playback).
2. **Perception Engine Expansion:** Add **Depth Anything V2** (metric/relative depth instead of bbox-area heuristics), **ByteTrack** object tracking, and **Spatial Localisation**.
3. **Environmental Scene Manager & Data Management:** Stateful scene updater, object aggregation, stale track removal, event history, and **SQLite** persistence.
4. **Reactive & Cognitive Intelligence:** Walking path analysis / hazard scoring / alert interruption + **Speech Recognition**, **Intent Parser**, and **Groq LLM** scene Q&A.
5. **Audio Management:** Priority queue, alert interruption, and **Tamil + English TTS**.
