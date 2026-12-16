# VisualImp Server Context & Roadmap

> **Primary Purpose of this Document:**
> This document maintains the single source of truth regarding what has currently been implemented in [`server.py`](file:///c:/dev/visualimp/server.py), the underlying architecture and rationale, and the roadmap of planned future enhancements for the VisualImp assistive detection system.

---

## 1. Overview of `server.py`

[`server.py`](file:///c:/dev/visualimp/server.py) is a FastAPI-based real-time computer vision server designed as an assistive detection backend for visually impaired individuals. It bridges mobile client devices (acting as wireless video capture and audio feedback terminals) and a high-performance host machine (running YOLO object detection and Sarvam AI Text-to-Speech synthesis).

---

## 2. Currently Implemented Features in `server.py`

### 2.1 Model Initialization & Lifespan Management
- **Lifespan Handler**: Uses FastAPI's `lifespan` async context manager to load the YOLO11 Nano (`yolo11n.pt`) model once into memory at application startup and gracefully release resources upon shutdown.
- **Global Model State**: The model instance is cached in memory (`model: YOLO | None`) to avoid per-request load overhead.
- **Service Verification**: Checks and logs whether the `SARVAM_API_KEY` is configured during startup.

### 2.2 Core Detection Logic (`run_detection`)
Directly ported and standardized from [`inference.py`](file:///c:/dev/visualimp/inference.py):
- **Object Inference**: Runs inference on raw BGR NumPy frames with `verbose=False`.
- **Bounding Box Metrics**: Extracts coordinates (`x1, y1, x2, y2`), calculates box width, height, bounding box area (`width * height`), and horizontal center position (`center_x`).
- **Directional Classification**:
  - Horizontal frame division into 3 equal thirds:
    - `center_x < width / 3`: **LEFT**
    - `width / 3 <= center_x < 2 * width / 3`: **CENTER**
    - `center_x >= 2 * width / 3`: **RIGHT**
- **Distance / Proximity Estimation (Area-Based Heuristic)**:
  - `area > 90,000 px`: **VERY NEAR** (Color: Red `(0, 0, 255)`)
  - `40,000 < area <= 90,000 px`: **NEAR** (Color: Orange `(0, 140, 255)`)
  - `15,000 < area <= 40,000 px`: **MEDIUM** (Color: Yellow `(0, 255, 255)`)
  - `area <= 15,000 px`: **FAR** (Color: Green `(0, 255, 0)`)
- **Visual Annotations & Warnings**:
  - Colored bounding boxes drawn around detected objects.
  - Labels indicating class name, confidence score, spatial direction, and distance category.
  - Critical warning banner overlay (`WARNING: <label> AHEAD`) for objects classified as `VERY NEAR` or `NEAR`.
- **Structured Output**: Produces both the annotated OpenCV image buffer and a serializable JSON list containing `label`, `confidence`, `bbox`, `direction`, and `distance`.

### 2.3 Image Serialization Helpers
- `_decode_upload(data: bytes)`: Converts uploaded JPEG/PNG raw bytes into an OpenCV BGR NumPy array via `cv2.imdecode`.
- `_encode_jpeg(frame: np.ndarray, quality: int = 80)`: Encodes annotated BGR NumPy frames into compressed JPEG bytes for streaming and transmission.

### 2.4 Voice Assistant Engine (`VoiceAssistant` with Sarvam AI TTS)
Provides audio cues to voice out obstacle payloads (e.g. `{obj: "chair", distance: "NEAR"}`):
- **Provider & Model**: Integrates Sarvam AI Text-to-Speech API (`https://api.sarvam.ai/text-to-speech`) using the flagship **`bulbul:v3`** model (configurable via `SARVAM_MODEL`), default speaker `shubh` (configurable via `SARVAM_SPEAKER`), and language `en-IN` (configurable via `SARVAM_LANGUAGE`).
- **Payload Schema (`bulbul:v3`)**:
  - Uses `text: string`, `language_code: string`, `model: "bulbul:v3"`, `speaker: string`, `pace: float`, and `speech_sample_rate: int`.
  - Pitch and loudness parameters are omitted in compliance with v3 API requirements, with automatic fallback support for legacy endpoints.
- **API Key Configuration**: Reads `SARVAM_API_KEY` from system environment or local `.env` file dynamically without requiring restart.
- **Change Detection Strategy**:
  - Encodes the primary obstacle into a spatial state signature: `{label}_{distance}_{direction}`.
  - Triggers speech when the primary obstacle signature changes (e.g., from `None` to `chair_NEAR_CENTER` or `chair_MEDIUM_CENTER` to `chair_NEAR_CENTER`).
- **Cooldown & Anti-Spam Debouncing**:
  - Minimum cooldown of **2.5 seconds** between any spoken alerts to prevent speech overlap and API exhaustion.
  - Repeat cooldown of **6.0 seconds** before re-announcing a stationary, persistent obstacle.
  - Clear-frame reset: 15 consecutive frames (~1.5s) without objects resets the state signature.
- **Single-Slot Asynchronous Queue**:
  - TTS synthesis is dispatched non-blockingly via `asyncio.create_task`, preventing frame ingestion latency.
  - Prepared audio is placed into a thread-safe single-slot buffer (`pop_pending_audio`), ensuring **freshness over backlog** and zero audio queue delay.

### 2.5 API Endpoints
| Endpoint | Method | Input | Output | Purpose |
| :--- | :--- | :--- | :--- | :--- |
| `/health` | `GET` | None | JSON | Health probe confirming server readiness and model identity (`yolo11n`). |
| `/detect` | `POST` | Multipart Form Image (`file`) | JSON | Single-frame detection returning JSON detections and base64-encoded annotated image. |
| `/stream/push` | `POST` | Multipart Form Frame (`file`) | JSON | High-frequency frame ingest from mobile client; updates the shared frame buffer, triggers voice alerts, and returns detection details + optional `audio_b64` / `spoken_phrase`. |
| `/stream/output` | `GET` | None | MJPEG (`multipart/x-mixed-replace`) | Real-time video stream of processed, annotated frames capped at ~30 FPS pull rate. |
| `/` | `GET` | None | HTML | Serves the built-in mobile web application interface. |

### 2.6 Frame Concurrency Management
- **Latest Frame Buffer**: In-memory variable `_latest_frame` holding the most recent processed JPEG bytes.
- **Asynchronous Synchronization**: Protected by `asyncio.Lock()` (`_frame_lock`) to prevent race conditions between incoming ingest writes (`/stream/push`) and outgoing stream generator reads (`/stream/output`).

### 2.7 Integrated Mobile Web Client (`HTML_PAGE`)
- **Modern Clean Interface**: Built using vanilla CSS and the Inter font, featuring high-contrast badges for readability.
- **Speaker Mute/Unmute Control**: Dedicated button (`🔊 Voice On` / `🔇 Voice Muted`) allowing users to mute or enable speech feedback dynamically.
- **Audio Output Engine**: Plays base64 WAV audio through HTML5 Web Audio (`new Audio()`) without interrupting video streaming.
- **Audio Gesture Unlock**: Pre-unlocks mobile browser audio permissions upon the initial "Start Assistant" button click.
- **Visual Speech Feedback**: Displays a toast banner (`🗣️ <phrase>`) showing exactly what is being announced for debugging and accessibility testing.
- **Camera Capture**: Interfaces with device camera via `navigator.mediaDevices.getUserMedia` using the environment (rear-facing) camera.
- **View Switcher**: Allows toggling between the raw local video preview (`Camera View`) and the server-processed feed (`Processed View`).
- **Autonomous Capture Loop**: Captures canvas snapshots at ~10 FPS (100 ms intervals) and posts them to `/stream/push`.
- **Live Detection Dashboard**: Displays active objects sorted with color-coded severity strips (red for near, yellow for medium, green for far).
- **Insecure Origin Diagnostic**: Displays clear instructions for Chrome flag configuration (`chrome://flags/#unsafely-treat-insecure-origin-as-secure`) when accessed over plain HTTP on LAN.

### 2.8 Network & Discovery Utility
- **Automatic LAN IP Resolution**: Socket probing routine (`get_local_ip`) that determines the active local network interface IP without hardcoding.
- **CLI Startup Banner**: Displays actionable URLs (`http://localhost:8000` and `http://<LAN-IP>:8000`) for mobile testing.
- **CORS Enabled**: Configured with permissive CORS policies to support cross-device testing.

---

## 3. Future Roadmap & Planned Changes

The following features and improvements are planned for upcoming iterations of [`server.py`](file:///c:/dev/visualimp/server.py) and the VisualImp ecosystem:

### 3.1 LLM-Based Priority & Scene Decision Making
- Integrate a lightweight reasoning model / LLM to ingest real-time detection context (multiple objects, trajectories, spatial layout) and decide what is truly critical to announce (e.g. differentiating between an obstacle directly in the walking path vs. objects off to the side).
- Contextual scene summarization on request ("What is in front of me?").

### 3.2 Haptic / Vibration Alerts
- Mobile vibration feedback utilizing `navigator.vibrate()`:
  - Pulsed vibrations for approaching hazards (e.g., rapid bursts for `VERY NEAR`, single pulses for `NEAR`).
  - Directional vibration patterns if paired with wearable hardware.

### 3.3 Low-Latency Streaming (WebSocket / WebRTC)
- **WebSocket Protocol**: Replace continuous HTTP POST polling (`/stream/push`) and MJPEG polling (`/stream/output`) with a full-duplex WebSocket connection (`/ws/stream`) to reduce network overhead and frame latency.
- **WebRTC Pipeline**: Evaluate WebRTC MediaStreams for sub-100ms video transmission directly into an inference worker.

### 3.4 Multi-Client & Multi-Session Support
- Transition from a single global `_latest_frame` and audio buffer to session-based architecture (keyed by client session ID) to support multiple concurrent users or devices without interference.

### 3.5 True Depth & Spatial Awareness
- **Depth Estimation**: Upgrade from 2D bounding box area approximations to monocular depth models (e.g., MiDaS, Depth Anything) to measure physical distance in meters.
- **Ground Hazard & Drop-Off Detection**: Train or integrate models capable of detecting curbs, descending stairs, holes, and floor level changes.

### 3.6 Object Tracking & Trajectory Prediction
- Integrate ByteTrack or BoT-SORT to track object IDs across frames.
- Predict obstacle trajectory to distinguish between stationary objects and objects moving directly toward the user (collision risk).

### 3.7 Native SSL / HTTPS Support
- Integrate SSL/TLS certificate handling (e.g., via `mkcert` or self-signed certs) directly into the server runner so mobile browsers permit camera and sensor access without requiring manual Chrome flag adjustments.

### 3.8 Model Optimization & Edge Deployment
- Convert the PyTorch model to ONNX, TensorRT, or OpenVINO for maximized inference throughput on host hardware.
- Optional edge inference on mobile via ONNX Runtime Web or TensorFlow Lite.

---

## 4. Maintenance Guidelines

When modifying [`server.py`](file:///c:/dev/visualimp/server.py):
1. **Synchronize Logic**: Ensure any changes to detection thresholds or classification logic maintain parity with [`inference.py`](file:///c:/dev/visualimp/inference.py).
2. **Update this Document**: Whenever an endpoint, data contract, or core feature is altered or added, update Section 2 (Currently Implemented Features) and Section 3 (Future Roadmap) accordingly.
