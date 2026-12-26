from app.core.enums import Direction, Proximity
from app.core.schemas import BBox, Detection
from app.spatial.direction import classify_direction
from app.spatial.feature_extractor import SpatialConfig, extract_features
from app.spatial.proximity import classify_from_area


def test_direction_strips():
    assert classify_direction(0.10) is Direction.LEFT
    assert classify_direction(0.50) is Direction.CENTER
    assert classify_direction(0.90) is Direction.RIGHT
    assert classify_direction(1 / 3) is Direction.CENTER  # boundary belongs to centre


def test_proximity_thresholds():
    assert classify_from_area(0.20) is Proximity.NEAR
    assert classify_from_area(0.13) is Proximity.NEAR
    assert classify_from_area(0.08) is Proximity.MEDIUM
    assert classify_from_area(0.01) is Proximity.FAR


def test_proximity_is_resolution_independent():
    cfg = SpatialConfig()
    for w, h in [(640, 480), (1280, 960)]:
        det = Detection(class_id=0, label="chair", confidence=0.9,
                        bbox=BBox(x1=0, y1=0, x2=w // 2, y2=h // 2))  # area ratio 0.25
        (obs,) = extract_features([det], w, h, cfg)
        assert obs.proximity is Proximity.NEAR
        assert obs.direction is Direction.LEFT  # centre x = 0.25
