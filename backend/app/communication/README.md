# Communication Layer

| | |
|---|---|
| **Phase** | 1 |
| **Branch** | `phase/1-camera-communication` |
| **Depends on** | core |
| **Provides to** | pipeline |

## Responsibility
FastAPI WebSocket endpoints, client sessions, a bounded latest-frame queue (old frames are dropped) and reconnect handling.

## Files
- `websocket_routes.py`: WebSocket endpoints: /ws/stream (frames) and /ws/control (commands, alerts, responses).
- `websocket_manager.py`: Tracks active connections and sends messages to a session.
- `session_manager.py`: Session ID, start and end lifecycle, inactivity timeout, clearing state.
- `frame_queue.py`: Bounded queue that keeps only the newest frames.
- `codec.py`: JPEG/base64 decoding into OpenCV frames.
