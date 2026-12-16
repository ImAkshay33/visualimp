# VisualImp Latency & Bottleneck Analysis (`server2.py`)

This document explains the two primary bottlenecks that caused delayed responses when running the YOLO-World model (`visualimp_world.pt`) in [`server2.py`](file:///c:/dev/visualimp/server2.py), how the streaming & frame-conversion pipeline works, and the fixes implemented.

---

## Context: Model Speed Comparison (CPU)

Benchmarked on `640x480` frames on CPU (`CUDA available: False`):
- **`yolo11n.pt` (80 classes):** ~54.9 ms avg (**~18.23 FPS**)
- **`visualimp_world.pt` (87 classes):** ~121.5 ms avg (**~8.23 FPS**)

Because YOLO-World takes more than 2× longer per frame on CPU, structural bottlenecks that were less noticeable with `yolo11n.pt` caused severe visual and response lag in [`server2.py`](file:///c:/dev/visualimp/server2.py).

---

## Bottleneck 1: Event-Loop Blocking During Inference

### The Problem
FastAPI runs on a **single-threaded `asyncio` event loop** responsible for handling all HTTP routes (`/stream/push`, `/stream/output`, `/health`) and background async tasks (`VoiceAssistant.generate_speech_async`).

Originally, `stream_push` and `detect` were `async def` endpoints that called `run_detection(frame)` **synchronously**:
```python
annotated, detections = run_detection(frame)
```
Because `model.predict(...)` is CPU-bound and synchronous, every ~121.5 ms inference **froze the entire event loop**. While inference was running:
- `/stream/output` could not yield MJPEG frames to the browser.
- Sarvam AI TTS HTTP requests (`httpx.AsyncClient`) could not progress.
- Any other incoming requests were stalled until inference completed.

### The Fix
In [`server2.py`](file:///c:/dev/visualimp/server2.py), `run_detection` is offloaded to a worker thread using `asyncio.to_thread(...)`, serialized with an async lock (`_inference_lock`) so the shared YOLO-World model is never accessed concurrently from multiple threads:
```python
async with _inference_lock:
    annotated, detections = await asyncio.to_thread(run_detection, frame)
```
This keeps the FastAPI event loop free to serve `/stream/output`, `/health`, and TTS requests without freezing during inference.

*(Additionally, `server2.py` now checks `torch.cuda.is_available()` and automatically enables `device=0` and `half=True` (FP16) when a CUDA GPU is present, falling back to CPU otherwise.)*

---

## Bottleneck 2: MJPEG Reconnect Storm in `Processed View`

### What "Infinite MJPEG" Means
`/stream/output` uses **MJPEG** (`multipart/x-mixed-replace; boundary=frame`) via `_mjpeg_generator()`. Unlike a standard image request that returns one JPEG and closes the connection, `/stream/output` is a **long-lived, infinite HTTP stream** that continuously pushes frames:
```text
--frame
Content-Type: image/jpeg

<JPEG bytes>
--frame
Content-Type: image/jpeg

<JPEG bytes>
... (repeats at up to ~30 FPS)
```
A browser `<img>` tag is meant to connect to `/stream/output` **once**, and it automatically updates the displayed image in place as each new `--frame` arrives.

### The Problem
In the original client JavaScript (`HTML_PAGE`), every time `captureAndSend()` finished a `POST /stream/push`, it reassigned `annotatedImg.src`:
```js
if (currentView === 'annotated') {
  annotatedImg.src = BASE + '/stream/output?' + Date.now();
}
```
Updating `img.src` with a new `?timestamp` on every frame forced the browser to **tear down the active MJPEG connection and open a brand-new `/stream/output` stream 8–10 times per second**—while the server's event loop was simultaneously blocked by inference. This caused heavy buffering, dropped frames, and severe visual delay.

### The Fix
In [`server2.py`](file:///c:/dev/visualimp/server2.py):
- `captureAndSend()` no longer touches `annotatedImg.src`.
- `connectAnnotatedStream()` sets `annotatedImg.src` **once** when switching to `Processed View` (or starting the assistant while in `Processed View`).
- `disconnectAnnotatedStream()` clears `annotatedImg`'s `src` when switching back to `Camera View` or stopping the assistant so the browser cleanly closes the stream when it isn't needed.

---

## Frame Conversion Pipeline (Per-Frame Round-Trip)

Each frame goes through the following conversions between the phone and server:
1. **Camera → Canvas (`drawImage`)**: Raw video frame from `getUserMedia` is drawn onto an HTML5 `<canvas>`.
2. **Canvas → JPEG (`canvas.toBlob(..., 'image/jpeg', 0.65)`)**: Compressed to JPEG and uploaded via `POST /stream/push`.
3. **JPEG → BGR NumPy array (`_decode_upload` / `cv2.imdecode`)**: Decompressed on the server into an OpenCV BGR array for `model.predict()` and `cv2` drawing.
4. **BGR NumPy array → JPEG (`_encode_jpeg` / `cv2.imencode`)**: Re-compressed (`quality=80`) and stored in `_latest_frame`.
5. **Server → Phone (`/stream/output`)**: Streamed over the persistent MJPEG connection when `Processed View` is active, where the browser decodes and renders each frame.
