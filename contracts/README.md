# Message Contracts (protocol v1)

The source of truth in code is `backend/app/core/schemas.py`. The frontend mirror is
`frontend/src/services/protocol.js`. Change all three together.

## `/ws/stream`

**Client → server**

| Kind | Format |
|---|---|
| Frame | binary: `[uint32 big-endian client_frame_id][JPEG bytes]`, max 2 MB |
| Ping | `{"type":"ping","client_time_ms":<int>}` |
| Config | `{"type":"config","annotate":<bool>}`: turns the MJPEG preview on or off |

**Server → client**

| `type` | When | Key fields |
|---|---|---|
| `session` | once, on connect | `session_id`, `protocol_version` |
| `detections` | each processed frame | `frame_id`, `client_frame_id`, `frame_size [w,h]`, `objects[]`, `timing`, `processed_fps`, `dropped_frames` |
| `pong` | reply to ping | `server_time_ms`, `client_time_ms` |
| `error` | bad input or a failure | `code`, `message` |

`objects[]` item: `label, class_id, confidence, bbox{x1,y1,x2,y2}, center_norm[x,y], area_ratio,
direction (left|center|right), proximity (near|medium|far), proximity_source (bbox_area|depth), track_id`.

**Flow control:** the client keeps at most one frame awaiting a reply. The server also keeps only
the newest frame (older ones are dropped and counted in `dropped_frames`).

## HTTP
- `GET /api/health`
- `POST /api/detect`: raw JPEG/PNG body, returns `{frame_size, objects, timing}`
- `GET /api/stream/output[/{session_id}]`: MJPEG of annotated frames
