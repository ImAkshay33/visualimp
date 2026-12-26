# Phase 1: Camera Communication

**Branch:** `phase/1-camera-communication`
**Folders touched:** contracts/, backend/app/communication/, frontend/src/features/camera/
**Deliverable:** Working real-time camera stream

## Tasks
- [x] Smartphone-PC WebSocket connection
- [x] Camera capture (MediaDevices API)
- [x] Stream JPEG frames to FastAPI
- [x] Bounded latest-frame queue
- [x] Display received video
- [ ] Connection stability tests

## Exit criteria
- [ ] Deliverable demonstrated
- [ ] Tests for new modules pass
- [ ] Docs updated (architecture notes and any ADRs)
- [ ] Merged into `develop`

## Notes / findings
- Ported from the earlier server.py: HTTP POST changed to a WebSocket, inference moved off the event loop, per-session state.
- Localhost round trip is about 20 ms per frame (YOLO11n on MPS, about 14 ms detection).
- Still to do: test connection stability on a real phone over Wi-Fi.
