import asyncio
import json
import logging
from typing import Dict, Set
from fastapi import WebSocket

logger = logging.getLogger(__name__)


class ConnectionManager:
    """
    Manages all active WebSocket client connections.
    Supports broadcast (all clients) and targeted sends (by user_id).
    Thread-safe via asyncio lock.
    """

    def __init__(self):
        self._connections: Dict[str, WebSocket] = {}   # client_id -> WebSocket
        self._user_clients: Dict[str, Set[str]] = {}   # user_id -> {client_id, ...}
        self._lock = asyncio.Lock()

    async def connect(self, websocket: WebSocket, client_id: str, user_id: str) -> None:
        await websocket.accept()
        async with self._lock:
            self._connections[client_id] = websocket
            self._user_clients.setdefault(user_id, set()).add(client_id)
        logger.info("WS client connected: %s (user=%s) total=%d", client_id, user_id, len(self._connections))

    async def disconnect(self, client_id: str, user_id: str) -> None:
        async with self._lock:
            self._connections.pop(client_id, None)
            if user_id in self._user_clients:
                self._user_clients[user_id].discard(client_id)
                if not self._user_clients[user_id]:
                    del self._user_clients[user_id]
        logger.info("WS client disconnected: %s total=%d", client_id, len(self._connections))

    async def broadcast(self, event: str, data: dict) -> None:
        """Send an event to ALL connected clients."""
        message = json.dumps({"event": event, "data": data})
        dead: list[tuple[str, str]] = []

        async with self._lock:
            snapshot = list(self._connections.items())

        for client_id, ws in snapshot:
            try:
                await ws.send_text(message)
            except Exception:
                # Find the user_id for this dead client
                for uid, cids in self._user_clients.items():
                    if client_id in cids:
                        dead.append((client_id, uid))
                        break

        for client_id, user_id in dead:
            await self.disconnect(client_id, user_id)

    async def send_to_user(self, user_id: str, event: str, data: dict) -> None:
        """Send an event only to a specific user's connections."""
        message = json.dumps({"event": event, "data": data})
        client_ids = self._user_clients.get(user_id, set()).copy()
        for client_id in client_ids:
            ws = self._connections.get(client_id)
            if ws:
                try:
                    await ws.send_text(message)
                except Exception:
                    await self.disconnect(client_id, user_id)

    @property
    def active_connection_count(self) -> int:
        return len(self._connections)


# Singleton instance shared across the app
manager = ConnectionManager()
