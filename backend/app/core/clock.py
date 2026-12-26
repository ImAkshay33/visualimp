"""Single time source so every timestamp in the system uses the same format.

- ``now_ms()``: wall-clock epoch milliseconds, for timestamps sent to clients or stored.
- ``mono_ms()``: monotonic milliseconds, for durations, timeouts and freshness checks.
"""
import time


def now_ms() -> int:
    return time.time_ns() // 1_000_000


def mono_ms() -> float:
    return time.perf_counter() * 1000.0
