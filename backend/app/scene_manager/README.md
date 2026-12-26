# Environmental Scene Manager

| | |
|---|---|
| **Phase** | 3 |
| **Branch** | `phase/3-scene-manager` |
| **Depends on** | spatial, core |
| **Provides to** | intelligence.reactive, intelligence.cognitive |

## Responsibility
Source of truth for the environment. Upserts by track ID, manages the object lifecycle, emits events only on meaningful changes, and keeps a bounded history. Does not use the LLM.

## Files
- `scene_state.py`: Current Scene Cache: dict of track_id to TrackedObject, plus scene_version.
- `scene_updater.py`: Per-frame upsert and scene_version increment.
- `lifecycle.py`: New, active, missing, reacquired, expired; lost-track grace period.
- `event_manager.py`: Detects meaningful transitions (proximity change, entered path, and so on), with hysteresis.
- `scene_history.py`: Event buffer: deque of up to 100 events, 120 s retention.
- `query.py`: Read-only API used by the reactive and cognitive engines.
