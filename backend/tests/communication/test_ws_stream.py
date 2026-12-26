import json

from app.communication.codec import build_frame_packet


def test_health(client):
    r = client.get("/api/health")
    assert r.status_code == 200 and r.json()["model"] == "fake"


def test_detect_endpoint(client, jpeg):
    r = client.post("/api/detect", content=jpeg, headers={"Content-Type": "image/jpeg"})
    assert r.status_code == 200
    assert {o["label"] for o in r.json()["objects"]} == {"chair", "person", "cup"}
    assert client.post("/api/detect", content=b"junk").status_code == 400


def test_ws_stream_roundtrip(client, jpeg):
    with client.websocket_connect("/ws/stream") as ws:
        hello = ws.receive_json()
        assert hello["type"] == "session" and hello["session_id"].startswith("session_")

        ws.send_bytes(build_frame_packet(7, jpeg))
        msg = ws.receive_json()
        assert msg["type"] == "detections"
        assert msg["client_frame_id"] == 7 and msg["frame_id"] == 1
        assert msg["frame_size"] == [640, 480]
        person = next(o for o in msg["objects"] if o["label"] == "person")
        assert person["direction"] == "center" and person["proximity"] == "near"
        assert person["proximity_source"] == "bbox_area"

        ws.send_text(json.dumps({"type": "ping", "client_time_ms": 1}))
        assert ws.receive_json()["type"] == "pong"

        ws.send_bytes(b"\x00")  # too short
        assert ws.receive_json()["code"] == "bad_frame"
