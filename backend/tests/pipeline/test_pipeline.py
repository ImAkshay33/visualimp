from app.core.enums import Direction, Proximity
from app.pipeline.frame_pipeline import FramePipeline
from app.pipeline.metrics import RateMeter
from app.spatial.feature_extractor import SpatialConfig
from tests.conftest import make_jpeg


def test_pipeline_outputs_spatial_objects(fake_detector, jpeg):
    p = FramePipeline(fake_detector, SpatialConfig())
    r = p.process(jpeg, annotate_frame=True, rate=RateMeter())
    assert (r.width, r.height) == (640, 480)
    got = {o.label: (o.direction, o.proximity) for o in r.objects}
    assert got == {
        "chair": (Direction.LEFT, Proximity.MEDIUM),
        "person": (Direction.CENTER, Proximity.NEAR),
        "cup": (Direction.RIGHT, Proximity.FAR),
    }
    assert r.annotated_jpeg and r.annotated_jpeg[:2] == b"\xff\xd8"


def test_pipeline_downscales_large_frames(fake_detector):
    p = FramePipeline(fake_detector, SpatialConfig(), max_frame_width=640)
    r = p.process(make_jpeg(1280, 720), annotate_frame=False, rate=RateMeter())
    assert (r.width, r.height) == (640, 360)
    assert r.annotated_jpeg is None
