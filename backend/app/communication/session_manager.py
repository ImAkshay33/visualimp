"""Client sessions: creation, activity tracking, inactivity timeout and cleanup.

A session holds everything scoped to one connected phone. In later phases it will also hold
the scene state (Phase 3), the conversation history (Phase 5) and the language (Phase 6).
All of it is cleared when the session ends (architecture section 7.4).
"""
from __future__ import annotations

import asyncio
import logging
import uuid
from dataclasses import dataclass, field

from app.communication.frame_queue import LatestFrameQueue
from app.core.clock import mono_ms, now_ms
from app.core.enums import Language

log = logging.getLogger(__name__)


@dataclass
class Session:
    session_id: str
    created_at_ms: int
    last_activity_mono: float
    frames: LatestFrameQueue = field(default_factory=LatestFrameQueue)
    language: Language = Language.EN

    # counters
    frames_received: int = 0
    frames_processed: int = 0

    # annotated preview (MJPEG), produced only while someone is watching
    annotate_requested: bool = False
    viewers: int = 0
    latest_annotated: bytes | None = None
    annotated_version: int = 0

    closed: bool = False

    @property
    def wants_annotated(self) -> bool:
        return self.annotate_requested or self.viewers > 0

    def touch(self) -> None:
        self.last_activity_mono = mono_ms()

    def publish_annotated(self, jpeg: bytes) -> None:
        self.latest_annotated = jpeg
        self.annotated_version += 1


class SessionManager:
    def __init__(self, inactivity_timeout_s: float = 300.0) -> None:
        self._sessions: dict[str, Session] = {}
        self._timeout_ms = inactivity_timeout_s * 1000.0
        self._order: list[str] = []  # creation order, newest last

    def create(self) -> Session:
        sid = f"session_{uuid.uuid4().hex[:12]}"
        session = Session(session_id=sid, created_at_ms=now_ms(), last_activity_mono=mono_ms())
        self._sessions[sid] = session
        self._order.append(sid)
        log.info("Session started: %s", sid)
        return session

    def get(self, session_id: str) -> Session | None:
        return self._sessions.get(session_id)

    def latest(self) -> Session | None:
        for sid in reversed(self._order):
            if sid in self._sessions:
                return self._sessions[sid]
        return None

    def end(self, session_id: str) -> None:
        session = self._sessions.pop(session_id, None)
        if session is None:
            return
        self._order = [s for s in self._order if s != session_id]
        session.closed = True
        session.frames.close()
        session.latest_annotated = None
        log.info(
            "Session ended: %s (received=%d processed=%d dropped=%d)",
            session_id, session.frames_received, session.frames_processed, session.frames.dropped,
        )

    def end_all(self) -> None:
        for sid in list(self._sessions):
            self.end(sid)

    def expire_inactive(self) -> list[str]:
        cutoff = mono_ms() - self._timeout_ms
        expired = [sid for sid, s in self._sessions.items() if s.last_activity_mono < cutoff]
        for sid in expired:
            log.info("Session timed out: %s", sid)
            self.end(sid)
        return expired

    async def run_reaper(self, interval_s: float = 10.0) -> None:
        while True:
            await asyncio.sleep(interval_s)
            self.expire_inactive()

    def __len__(self) -> int:
        return len(self._sessions)
