"""WebSocket endpoint that streams new incidents to dashboards in real time."""

from __future__ import annotations

import asyncio
import logging

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from app.websocket_manager import broadcaster

logger = logging.getLogger(__name__)
router = APIRouter(tags=["realtime"])


@router.websocket("/ws/incidents")
async def incidents_ws(ws: WebSocket) -> None:
    await ws.accept()
    queue = await broadcaster.subscribe()
    try:
        await ws.send_json({"type": "hello", "message": "connected to Sentinel feed"})
        while True:
            try:
                msg = await asyncio.wait_for(queue.get(), timeout=20.0)
                await ws.send_json({"type": "incident", "payload": msg})
            except asyncio.TimeoutError:
                await ws.send_json({"type": "ping"})
    except WebSocketDisconnect:
        pass
    except Exception as exc:  # noqa: BLE001
        logger.warning("WebSocket error: %s", exc)
    finally:
        await broadcaster.unsubscribe(queue)
