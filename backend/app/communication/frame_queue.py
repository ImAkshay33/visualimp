"""Bounded queue that keeps only the newest frames.

When inference can't keep up with capture, old frames are dropped rather than queued,
so the pipeline always works on the most recent view of the world (architecture section 4.1).
"""
from __future__ import annotations

import asyncio
from collections import deque
from dataclasses import dataclass


@dataclass(slots=True)
class IncomingFrame:
    client_frame_id: int
    jpeg: bytes
    received_mono_ms: float


class QueueClosed(Exception):
    pass


class LatestFrameQueue:
    """Async, single consumer. ``put`` never blocks. ``get`` returns the newest frame.

    With ``maxsize=1`` (the default) it acts as a "latest-only" slot.
    """

    def __init__(self, maxsize: int = 1) -> None:
        if maxsize < 1:
            raise ValueError("maxsize must be >= 1")
        self._items: deque[IncomingFrame] = deque()
        self._maxsize = maxsize
        self._event = asyncio.Event()
        self._closed = False
        self.dropped = 0

    def put(self, item: IncomingFrame) -> None:
        if self._closed:
            return
        while len(self._items) >= self._maxsize:
            self._items.popleft()
            self.dropped += 1
        self._items.append(item)
        self._event.set()

    async def get(self) -> IncomingFrame:
        """Wait for a frame. Returns the newest one and discards the older ones."""
        while True:
            if self._items:
                item = self._items.pop()
                self.dropped += len(self._items)
                self._items.clear()
                self._event.clear()
                return item
            if self._closed:
                raise QueueClosed
            self._event.clear()
            await self._event.wait()

    def close(self) -> None:
        self._closed = True
        self._event.set()

    def __len__(self) -> int:
        return len(self._items)
