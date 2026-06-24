"""Gossip-based eventual consistency for distributed state."""

from __future__ import annotations

import asyncio
import logging
import time
from typing import Any, Awaitable, Callable

from hivemind.core.messages import Message, MessageType
from hivemind.core.types import AgentId

logger = logging.getLogger(__name__)

PublishFn = Callable[[Message], Awaitable[None]]


class GossipEntry:
    __slots__ = ("value", "version", "timestamp", "origin")

    def __init__(self, value: dict[str, Any], version: int, origin: AgentId):
        self.value = value
        self.version = version
        self.timestamp = time.time()
        self.origin = origin


class GossipStore:
    """
    CRDT-lite key-value store propagated via gossip.
    Higher version wins. Used for:
    - Shared mission state
    - Leader election
    - Distributed task board
    """

    def __init__(self, agent_id: AgentId):
        self.agent_id = agent_id
        self._store: dict[str, GossipEntry] = {}

    def put(self, key: str, value: dict[str, Any]) -> Message:
        current = self._store.get(key)
        version = (current.version + 1) if current else 1
        self._store[key] = GossipEntry(value, version, self.agent_id)
        return Message.gossip(self.agent_id, key, value, version)

    def merge(self, msg: Message) -> bool:
        key = msg.payload["key"]
        version = msg.payload["version"]
        value = msg.payload["value"]
        current = self._store.get(key)
        if current and current.version >= version:
            return False
        self._store[key] = GossipEntry(value, version, msg.sender)
        return True

    def get(self, key: str) -> dict[str, Any] | None:
        entry = self._store.get(key)
        return entry.value if entry else None

    def keys(self) -> list[str]:
        return list(self._store.keys())

    def digest(self) -> dict[str, int]:
        """Version map for anti-entropy sync."""
        return {k: e.version for k, e in self._store.items()}


class GossipProtocol:
    """
    Periodic anti-entropy gossip over the mesh bus.
    Each round: publish digest, peers respond with missing keys.
    """

    def __init__(
        self,
        store: GossipStore,
        publish: PublishFn,
        interval_sec: float = 2.0,
    ):
        self.store = store
        self._publish = publish
        self._interval = interval_sec
        self._running = False
        self._task: asyncio.Task | None = None

    async def start(self) -> None:
        self._running = True
        self._task = asyncio.create_task(self._loop())

    async def stop(self) -> None:
        self._running = False
        if self._task:
            self._task.cancel()

    async def _loop(self) -> None:
        while self._running:
            await self._round()
            await asyncio.sleep(self._interval)

    async def _round(self) -> None:
        digest = self.store.digest()
        if not digest:
            return
        await self._publish(Message(
            msg_id=f"gossip-digest-{time.time()}",
            msg_type=MessageType.GOSSIP,
            sender=self.store.agent_id,
            payload={"digest": digest, "type": "digest"},
        ))
        for key in digest:
            value = self.store.get(key)
            if value:
                entry = self.store._store[key]
                await self._publish(Message.gossip(
                    self.store.agent_id, key, value, entry.version,
                ))

    async def on_gossip(self, msg: Message) -> bool:
        if msg.payload.get("type") == "digest":
            return False
        return self.store.merge(msg)
