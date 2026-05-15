"""Tiny pub/sub used to push new incidents to all connected dashboards.

Independent of any external broker (Redis / Kafka) but the interface is the same
shape: `publish(message)` from the producer side, an async iterator on the
consumer side. Swapping for Redis pub/sub would only touch this file.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import AsyncIterator

logger = logging.getLogger(__name__)


class Broadcaster:
    def __init__(self) -> None:
        self._subscribers: set[asyncio.Queue[dict]] = set()
        self._lock = asyncio.Lock()

    async def subscribe(self) -> asyncio.Queue[dict]:
        q: asyncio.Queue[dict] = asyncio.Queue(maxsize=64)
        async with self._lock:
            self._subscribers.add(q)
        return q

    async def unsubscribe(self, q: asyncio.Queue[dict]) -> None:
        async with self._lock:
            self._subscribers.discard(q)

    async def publish(self, message: dict) -> None:
        async with self._lock:
            targets = list(self._subscribers)
        for q in targets:
            try:
                q.put_nowait(message)
            except asyncio.QueueFull:
                logger.warning("Subscriber queue full; dropping message")

    async def stream(self) -> AsyncIterator[dict]:
        q = await self.subscribe()
        try:
            while True:
                msg = await q.get()
                yield msg
        finally:
            await self.unsubscribe(q)


broadcaster = Broadcaster()
