"""Tests for the WebSocket connection manager."""
import pytest
import json
from unittest.mock import AsyncMock, MagicMock

from app.services.websocket_manager import ConnectionManager


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
def manager():
    return ConnectionManager()


def _mock_ws():
    ws = MagicMock()
    ws.accept = AsyncMock()
    ws.send_text = AsyncMock()
    return ws


@pytest.mark.anyio
async def test_connect_registers_client(manager):
    ws = _mock_ws()
    await manager.connect(ws, "client-1", "user-1")
    assert manager.active_connection_count == 1
    ws.accept.assert_called_once()


@pytest.mark.anyio
async def test_disconnect_removes_client(manager):
    ws = _mock_ws()
    await manager.connect(ws, "client-1", "user-1")
    await manager.disconnect("client-1", "user-1")
    assert manager.active_connection_count == 0


@pytest.mark.anyio
async def test_broadcast_sends_to_all_clients(manager):
    ws1, ws2 = _mock_ws(), _mock_ws()
    await manager.connect(ws1, "client-1", "user-1")
    await manager.connect(ws2, "client-2", "user-2")

    await manager.broadcast("position_update", {"mmsi": "123456789", "lat": 4.5, "lon": 7.5})

    expected = json.dumps({"event": "position_update", "data": {"mmsi": "123456789", "lat": 4.5, "lon": 7.5}})
    ws1.send_text.assert_called_once_with(expected)
    ws2.send_text.assert_called_once_with(expected)


@pytest.mark.anyio
async def test_send_to_user_only_targets_that_user(manager):
    ws1, ws2 = _mock_ws(), _mock_ws()
    await manager.connect(ws1, "client-1", "user-1")
    await manager.connect(ws2, "client-2", "user-2")

    await manager.send_to_user("user-1", "fleet_alert", {"message": "Vessel offline"})

    ws1.send_text.assert_called_once()
    ws2.send_text.assert_not_called()


@pytest.mark.anyio
async def test_broadcast_cleans_up_dead_connections(manager):
    ws = _mock_ws()
    ws.send_text = AsyncMock(side_effect=Exception("connection lost"))
    await manager.connect(ws, "client-dead", "user-1")

    await manager.broadcast("position_update", {"mmsi": "123456789"})

    assert manager.active_connection_count == 0


@pytest.mark.anyio
async def test_multiple_connections_per_user(manager):
    ws1, ws2 = _mock_ws(), _mock_ws()
    await manager.connect(ws1, "client-1", "user-1")
    await manager.connect(ws2, "client-2", "user-1")  # Same user, two tabs

    assert manager.active_connection_count == 2

    await manager.send_to_user("user-1", "fleet_alert", {"msg": "test"})
    ws1.send_text.assert_called_once()
    ws2.send_text.assert_called_once()
