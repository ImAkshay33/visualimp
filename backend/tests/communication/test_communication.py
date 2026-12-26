import asyncio

import pytest

from app.communication.codec import (
    FrameDecodeError, build_frame_packet, decode_image, split_frame_packet,
)
from app.communication.frame_queue import IncomingFrame, LatestFrameQueue, QueueClosed
from app.communication.session_manager import SessionManager


def _f(i):
    return IncomingFrame(client_frame_id=i, jpeg=b"x", received_mono_ms=0.0)


def test_packet_roundtrip(jpeg):
    fid, data = split_frame_packet(build_frame_packet(42, jpeg))
    assert fid == 42 and data == jpeg
    assert decode_image(data).shape == (480, 640, 3)


def test_bad_packets():
    with pytest.raises(FrameDecodeError):
        split_frame_packet(b"\x00\x01")
    with pytest.raises(FrameDecodeError):
        decode_image(b"not an image")


def test_latest_queue_drops_stale_frames():
    async def run():
        q = LatestFrameQueue()
        for i in range(5):
            q.put(_f(i))
        item = await q.get()
        assert item.client_frame_id == 4
        assert q.dropped == 4

    asyncio.run(run())


def test_latest_queue_close_unblocks_consumer():
    async def run():
        q = LatestFrameQueue()
        task = asyncio.create_task(q.get())
        await asyncio.sleep(0)
        q.close()
        with pytest.raises(QueueClosed):
            await task

    asyncio.run(run())


def test_session_lifecycle_and_timeout():
    mgr = SessionManager(inactivity_timeout_s=0)
    s = mgr.create()
    assert mgr.get(s.session_id) is s and mgr.latest() is s
    s.last_activity_mono -= 1  # make it stale
    assert mgr.expire_inactive() == [s.session_id]
    assert s.closed and len(mgr) == 0
