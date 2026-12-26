# Spatial Feature Extraction

| | |
|---|---|
| **Phase** | 2 |
| **Branch** | `feat/spatial-features` |
| **Depends on** | perception, core |
| **Provides to** | scene_manager |

## Responsibility
Derives direction, proximity, walking-corridor overlap and motion for each tracked object.

## Files
- `direction.py`: Left / centre / right from the bbox centre.
- `proximity.py`: Relative depth to near / medium / far, using calibration values.
- `walking_path.py`: Overlap between the bbox and the estimated walking corridor.
- `motion.py`: Approaching / receding / static from the proximity and size history.
- `feature_extractor.py`: Combines the above into a spatial observation.
