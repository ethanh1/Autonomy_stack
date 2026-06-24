"""In-memory transport for simulation and unit tests."""

from __future__ import annotations

import asyncio

from hivemind.comms.transport import Envelope, ReceiveHandler, Transport


class InMemoryTransport(Transport):
    """All nodes share one process-global mailbox."""

    _shared_mailbox: asyncio.Queue[Envelope] | None = None
    _shared_handler: ReceiveHandler | None = None
    _pump_task: asyncio.Task | None = None

    def __init__(self, domain: str = "default"):
        self._domain = domain
        self._handler: ReceiveHandler | None = None

    @classmethod
    def _mailbox(cls) -> asyncio.Queue[Envelope]:
        if cls._shared_mailbox is None:
            cls._shared_mailbox = asyncio.Queue()
        return cls._shared_mailbox

    async def start(self) -> None:
        if InMemoryTransport._pump_task is None:
            InMemoryTransport._pump_task = asyncio.create_task(self._pump())

    async def stop(self) -> None:
        pass

    async def send(self, envelope: Envelope) -> None:
        await self._mailbox().put(envelope)

    def set_receive_handler(self, handler: ReceiveHandler) -> None:
        self._handler = handler
        InMemoryTransport._shared_handler = handler

    async def _pump(self) -> None:
        while True:
            envelope = await self._mailbox().get()
            handler = self._handler or InMemoryTransport._shared_handler
            if handler:
                await handler(envelope)

    @classmethod
    def reset(cls) -> None:
        cls._shared_mailbox = None
        cls._shared_handler = None
        cls._pump_task = None
