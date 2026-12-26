# Branching Strategy

```
main                      stable, demo-ready; tagged per phase (v0.1-phase1, ...)
└── develop               integration branch; every phase merges here
    ├── phase/1-camera-communication
    │   ├── feat/communication-websocket
    │   └── feat/frontend-camera-stream
    ├── phase/2-computer-vision
    │   ├── feat/perception-detector
    │   ├── feat/perception-depth
    │   ├── feat/perception-tracker
    │   └── feat/spatial-features
    ├── phase/3-scene-manager
    ├── phase/4-reactive-intelligence
    ├── phase/5-cognitive-intelligence
    ├── phase/6-audio-arbitration
    └── phase/7-testing-evaluation
```

## Rules
1. **Branch names follow folders.** `feat/<module>-<component>` maps to
   `backend/app/<module>/<component>.py`, so a branch name shows which files it changes.
2. **Contracts first.** Shared data shapes live in `backend/app/core/schemas.py`
   and `contracts/`. Change them in a small, separate PR before the components that use them,
   so parallel branches don't conflict.
3. **One component per feature branch.** Each module folder is self-contained and has its own
   `tests/` mirror, so components can be built and tested in isolation.
4. **Phase branch → develop → main.** Merge a phase into `develop` when its exit criteria in
   `docs/phases/` are met. Merge `develop` into `main` and tag it after a working demo.
5. **Other prefixes:** `fix/<module>-<issue>`, `docs/<topic>`, `exp/<idea>` (experiments that
   may never merge; put their code in `ml/experiments/`).

## Commit style
`<module>: <change>`, for example `scene_manager: add lost-track grace period`.
