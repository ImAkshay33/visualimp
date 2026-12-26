# Indoor Spatial Awareness & Assistance System

AI-powered indoor assistive system for visually impaired individuals.
Smartphone camera → PC (FastAPI) → YOLO11n + Depth Anything V2 + ByteTrack →
Environmental Scene Manager → Reactive (hazard) + Cognitive (Groq LLM) engines →
Priority Audio Manager → Tamil / English speech.

> This system adds environmental awareness. It does **not** replace a white cane,
> a guide dog or other established mobility aids.

## Repository map

| Folder | What lives there | Phase |
|---|---|---|
| `docs/` | Architecture, phase plans, decisions (ADRs), branching guide | all |
| `contracts/` | WebSocket message schemas shared by backend and frontend | 1 |
| `backend/app/communication/` | FastAPI WebSocket, sessions, frame queue | 1 |
| `backend/app/perception/` | YOLO11n, Depth Anything V2, ByteTrack | 2 |
| `backend/app/spatial/` | Direction, proximity, walking corridor | 2 |
| `backend/app/scene_manager/` | Scene cache, upsert, lifecycle, events | 3 |
| `backend/app/intelligence/reactive/` | Rule-based hazard engine (no LLM) | 4 |
| `backend/app/intelligence/cognitive/` | Groq LLM: intent, context builder, responses | 5 |
| `backend/app/audio/` | Priority audio arbitration (P0 to P3) | 6 |
| `backend/app/pipeline/` | Wires all layers into the frame loop | 2 onward |
| `backend/app/storage/` | Optional SQLite diagnostics | 3 / 7 |
| `frontend/` | React + Vite smartphone client | 1, 5, 6 |
| `ml/` | Custom YOLO training, depth calibration, experiments | 2 |
| `evaluation/` | Metrics, benchmarks, test protocols, results | 7 |

## Phases
See `docs/phases/`. Each phase has its own branch: see `docs/BRANCHING.md`.

1. Camera communication
2. Computer vision
3. Environmental Scene Manager
4. Reactive intelligence
5. Cognitive intelligence
6. Audio arbitration
7. Testing and evaluation

## Quick start

**1. Backend** (on the PC)
```bash
cd backend
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
# weights/yolo11n.pt must exist (it was copied from ~/VI)
python -m app.main                  # prints the LAN address
```

**2. Frontend** (on the PC; it serves HTTPS and proxies /ws and /api to the backend)
```bash
cd frontend
npm install
npm run dev                         # note the "Network: https://<PC-IP>:5173" line
```

**3. Phone** (same Wi-Fi): open `https://<PC-IP>:5173`, accept the self-signed certificate
warning once, tap **Start Assistant** and allow the camera. Switch to **Processed** to see the
annotated stream.

If the phone can't connect, allow incoming connections for Python/Node in the macOS firewall.

**Tests**
```bash
cd backend && pip install -r requirements-dev.txt && pytest -q
```
