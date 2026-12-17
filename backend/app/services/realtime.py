"""The live feed, on FastAPI WebSockets.

Pusher and Firebase Realtime both meter connections on their free tiers.
FastAPI already speaks WebSocket, so the live donation feed costs nothing
and adds no dependency.

The manager is deliberately small: a set of sockets, optionally filtered by
organisation, and a broadcast that drops dead connections instead of
letting one closed browser tab break the fan out.
"""
from __future__ import annotations

import asyncio
import json
import logging
from typing import Any, Dict, List, Optional, Set

logger = logging.getLogger(__name__)


class ConnectionManager:
    def __init__(self) -> None:
        self._sockets: Dict[Any, Optional[int]] = {}
        self._lock = asyncio.Lock()

    async def connect(self, websocket, organization_id: Optional[int] = None) -> None:
        await websocket.accept()
        async with self._lock:
            self._sockets[websocket] = organization_id

    async def disconnect(self, websocket) -> None:
        async with self._lock:
            self._sockets.pop(websocket, None)

    @property
    def count(self) -> int:
        return len(self._sockets)

    async def broadcast(self, message: Dict[str, Any],
                        organization_id: Optional[int] = None) -> int:
        """Send to every listener, or only to one organisation's listeners."""
        payload = json.dumps(message, default=str)
        async with self._lock:
            targets = [
                socket for socket, org in self._sockets.items()
                if organization_id is None or org is None or org == organization_id
            ]
        dead: List[Any] = []
        sent = 0
        for socket in targets:
            try:
                await socket.send_text(payload)
                sent += 1
            except Exception:
                dead.append(socket)
        if dead:
            async with self._lock:
                for socket in dead:
                    self._sockets.pop(socket, None)
        return sent


manager = ConnectionManager()


async def broadcast(message: Dict[str, Any],
                    organization_id: Optional[int] = None) -> int:
    try:
        return await manager.broadcast(message, organization_id)
    except Exception as exc:  # a failed broadcast must never fail a request
        logger.warning("Broadcast failed: %s", exc)
        return 0
