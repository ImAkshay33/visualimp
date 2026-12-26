# Perception Layer

| | |
|---|---|
| **Phase** | 2 |
| **Branch** | `phase/2-computer-vision` |
| **Depends on** | core, config |
| **Provides to** | spatial, pipeline |

## Responsibility
Turns raw frames into tracked, depth-annotated observations.

## Files
- `preprocessing.py`: Resize, colour conversion and normalisation.
- `detector.py`: YOLO11n wrapper: detections (class, bbox, confidence).
- `tracker.py`: ByteTrack: assigns session-scoped track IDs.
- `depth_estimator.py`: Depth Anything V2 Small: relative depth map, run every N frames, stamped with its source frame.
