"""WebSocket connection wrapper with serialised sends.

Several tasks (the frame processor, control replies and, later, alerts and responses) may send on
the same socket at once. A per-connection lock stops their messages from interleaving.
"""
from __future__ import annotations

import asyncio
import logging

from fastapi import WebSocket
from pydantic import BaseModel
from starlette.websockets import WebSocketState

log = logging.getLogger(__name__)


class Connection:
    def __init__(self, ws: WebSocket, session_id: str) -> None:
        self.ws = ws
        self.session_id = session_id
        self._lock = asyncio.Lock()

    @property
    def open(self) -> bool:
        return self.ws.client_state == WebSocketState.CONNECTED

    async def send(self, message: BaseModel | dict) -> bool:
        """Send a JSON message. Returns False if the socket is closed or the send fails."""
        if not self.open:
            return False
        payload = message.model_dump(mode="json") if isinstance(message, BaseModel) else message
        try:
            async with self._lock:
                await self.ws.send_json(payload)
            return True
        except Exception as exc:  # client vanished mid-send
            log.debug("Send failed for %s: %s", self.session_id, exc)
            return False


class ConnectionRegistry:
    """Active connections by session ID (alerts and responses go through here in later phases)."""

    def __init__(self) -> None:
        self._connections: dict[str, Connection] = {}

    def add(self, conn: Connection) -> None:
        self._connections[conn.session_id] = conn

    def remove(self, session_id: str) -> None:
        self._connections.pop(session_id, None)

    def get(self, session_id: str) -> Connection | None:
        return self._connections.get(session_id)

    async def send_to(self, session_id: str, message: BaseModel | dict) -> bool:
        conn = self._connections.get(session_id)
        return await conn.send(message) if conn else False
