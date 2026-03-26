import uuid
import logging
from fastapi import APIRouter, WebSocket, WebSocketDisconnect, Query
from jose import JWTError

from app.core.security import decode_token
from app.services.websocket_manager import manager

logger = logging.getLogger(__name__)
router = APIRouter(tags=["WebSocket"])


@router.websocket("/live")
async def websocket_endpoint(
    websocket: WebSocket,
    token: str = Query(..., description="JWT access token"),
):
    """
    WebSocket endpoint for real-time vessel position updates.

    Connect with:
        wss://api.maritime.com/live?token=<access_token>

    Emitted events:
        position_update      — { mmsi, lat, lon, heading, speed, timestamp }
        vessel_status_change — { mmsi, navigational_status }
        fleet_alert          — { type, mmsi, message }
    """
    # Authenticate via query-param token (browsers can't set WS headers)
    try:
        payload = decode_token(token)
        if payload.get("type") != "access":
            await websocket.close(code=4001, reason="Invalid token type")
            return
        user_id: str = payload["sub"]
    except (JWTError, KeyError):
        await websocket.close(code=4001, reason="Unauthorized")
        return

    client_id = str(uuid.uuid4())
    await manager.connect(websocket, client_id, user_id)

    try:
        # Keep connection alive — we only push from server side,
        # but we still need to consume incoming frames (pings/pongs/client messages).
        while True:
            data = await websocket.receive_text()
            # Optional: handle client-sent messages (e.g., subscribe to specific MMSIs)
            logger.debug("WS message from client %s: %s", client_id, data[:200])
    except WebSocketDisconnect:
        pass
    finally:
        await manager.disconnect(client_id, user_id)
