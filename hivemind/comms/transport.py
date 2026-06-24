"""Transport layer abstraction — swap backends without touching agents."""

from __future__ import annotations

import abc
from typing import Awaitable, Callable

from pydantic import BaseModel, Field

from hivemind.core.messages import Message
from hivemind.core.types import AgentId


ReceiveHandler = Callable[["Envelope"], Awaitable[None]]


class Envelope(BaseModel):
    """Wire container for a hivemind message."""

    topic: str
    message: Message
    hop_path: list[AgentId] = Field(default_factory=list)
    priority: int = 0  # 0=low, 10=critical (commands, threats)


class Transport(abc.ABC):
    @abc.abstractmethod
    async def start(self) -> None: ...

    @abc.abstractmethod
    async def stop(self) -> None: ...

    @abc.abstractmethod
    async def send(self, envelope: Envelope) -> None: ...

    @abc.abstractmethod
    def set_receive_handler(self, handler: ReceiveHandler) -> None: ...

    @property
    def name(self) -> str:
        return self.__class__.__name__
