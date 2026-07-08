import json

import pytest

from app.services.websocket_manager import ConnectionManager


class FakeWebSocket:
    def __init__(self, fail_send=False):
        self.accepted = False
        self.messages = []
        self.fail_send = fail_send

    async def accept(self):
        self.accepted = True

    async def send_text(self, message):
        if self.fail_send:
            raise RuntimeError("send failed")
        self.messages.append(message)


@pytest.mark.asyncio
async def test_connect_and_send_to_user():
    manager = ConnectionManager()
    websocket = FakeWebSocket()

    await manager.connect(websocket, client_id="client-1", user_id="user-1")
    await manager.send_to_user("user-1", "position", {"mmsi": "123456789"})

    assert websocket.accepted is True
    assert manager.active_connection_count == 1
    assert json.loads(websocket.messages[0])["event"] == "position"


@pytest.mark.asyncio
async def test_broadcast_removes_dead_connections():
    manager = ConnectionManager()
    healthy = FakeWebSocket()
    dead = FakeWebSocket(fail_send=True)

    await manager.connect(healthy, client_id="client-1", user_id="user-1")
    await manager.connect(dead, client_id="client-2", user_id="user-2")
    await manager.broadcast("traffic", {"count": 2})

    assert manager.active_connection_count == 1
    assert json.loads(healthy.messages[0])["data"]["count"] == 2
