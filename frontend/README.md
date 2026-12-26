# Frontend: React + Vite (smartphone client)

Features are grouped by phase in `src/features/`:

| Feature | Phase | Branch |
|---|---|---|
| `camera/` | 1 | `feat/frontend-camera-stream` |
| `connection/` | 1 | `feat/frontend-connection` |
| `voice/` | 5 | `feat/frontend-voice-input` |
| `audio/` | 6 | `feat/frontend-audio-output` |

Note: camera and microphone access need HTTPS or localhost. Use Vite's https option or a dev
certificate when the phone connects over Wi-Fi.
