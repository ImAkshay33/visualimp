# Core: shared types

| | |
|---|---|
| **Phase** | 0 (foundation) |
| **Branch** | `feat/core-schemas` |
| **Depends on** | none |
| **Provides to** | all modules |

## Responsibility
Data shapes shared by every layer. Define them first so the layers can be built on parallel branches.

## Files
- `schemas.py`: Pydantic models: Detection, TrackedObject, SceneState, SceneEvent, Alert, AudioMessage, WS messages.
- `enums.py`: Direction, Proximity, LifecycleState, MotionState, AlertPriority (P0 to P3), EventType, Language.
- `clock.py`: One monotonic time source (ms), so all timestamps use the same format.
- `logging.py`: Logging configuration.
