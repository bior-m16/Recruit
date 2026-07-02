import asyncio
import json
from collections import defaultdict

from fastapi import WebSocket


class ConnectionManager:
    """Tracks live WebSocket connections per user id and fans events out.
    One user may have several tabs open, hence a set per user."""

    def __init__(self):
        self._connections: dict[str, set[WebSocket]] = defaultdict(set)
        self._lock = asyncio.Lock()

    async def connect(self, user_id: str, ws: WebSocket):
        await ws.accept()
        async with self._lock:
            self._connections[user_id].add(ws)

    async def disconnect(self, user_id: str, ws: WebSocket):
        async with self._lock:
            self._connections[user_id].discard(ws)
            if not self._connections[user_id]:
                del self._connections[user_id]

    async def send_to_user(self, user_id: str, event: dict):
        sockets = list(self._connections.get(str(user_id), ()))
        if not sockets:
            return
        payload = json.dumps(event, default=str)
        for ws in sockets:
            try:
                await ws.send_text(payload)
            except Exception:
                # Dead socket; the reader loop cleans it up on its own.
                pass

    async def send_to_users(self, user_ids, event: dict):
        for uid in user_ids:
            await self.send_to_user(str(uid), event)

    def is_online(self, user_id: str) -> bool:
        return str(user_id) in self._connections


manager = ConnectionManager()
