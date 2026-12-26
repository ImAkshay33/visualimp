# Pipeline Orchestrator

| | |
|---|---|
| **Phase** | 2 onward (grows each phase) |
| **Branch** | `phase/2-computer-vision` |
| **Depends on** | all layers |
| **Provides to** | main |

## Responsibility
Wires the layers together. Frame loop: perception, spatial, scene, reactive, audio. The command path runs separately, so the LLM never blocks frames.

## Files
- `frame_pipeline.py`: Per-frame processing loop (continuous).
- `command_pipeline.py`: User command flow (on demand, async).
- `metrics.py`: Measures FPS and per-stage latency for evaluation.
