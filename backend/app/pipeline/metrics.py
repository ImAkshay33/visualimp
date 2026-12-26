"""Lightweight runtime metrics: processed FPS and per-stage timing."""
from __future__ import annotations

import time
from collections import deque
from contextlib import contextmanager


class RateMeter:
    """Events per second over a sliding time window."""

    def __init__(self, window_s: float = 2.0) -> None:
        self.window_s = window_s
        self._ts: deque[float] = deque()

    def tick(self) -> None:
        now = time.perf_counter()
        self._ts.append(now)
        while self._ts and now - self._ts[0] > self.window_s:
            self._ts.popleft()

    @property
    def rate(self) -> float:
        if len(self._ts) < 2:
            return 0.0
        span = self._ts[-1] - self._ts[0]
        return (len(self._ts) - 1) / span if span > 0 else 0.0


class StageTimer:
    """Usage: ``with t.stage("detect"): ...``, then read ``t.ms["detect"]``."""

    def __init__(self) -> None:
        self.ms: dict[str, float] = {}

    @contextmanager
    def stage(self, name: str):
        start = time.perf_counter()
        try:
            yield
        finally:
            self.ms[name] = round((time.perf_counter() - start) * 1000.0, 2)

    def get(self, name: str) -> float:
        return self.ms.get(name, 0.0)
