# ML workspace: training, calibration and experiments

| Folder | Purpose | Phase |
|---|---|---|
| `datasets/` | Indoor images and labels (git-ignored; see its README) | 2 |
| `training/yolo/` | Fine-tuning YOLO11n on custom classes (staircase, door, ramp, pole, pillar, bin) | 2 |
| `calibration/depth/` | Measured-distance captures to set near / medium / far thresholds | 2 |
| `experiments/` | Notebooks and prototype scripts (put earlier scripts from `~/VI` here) | any |

Trained weights are exported to `backend/weights/`.
