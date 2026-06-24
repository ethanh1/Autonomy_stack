"""Zenoh-style pub/sub transport — lightweight with optional zenoh package."""

from __future__ import annotations

import asyncio
import logging
from typing import Any

from hivemind.comms.codec import WireFormat, decode, encode
from hivemind.comms.topics import topic_matches
from hivemind.comms.transport import Envelope, ReceiveHandler, Transport

logger = logging.getLogger(__name__)


class ZenohTransport(Transport):
    """
    Topic-based pub/sub matching Zenoh key expressions.
    Uses in-process router by default; delegates to eclipse-zenoh if installed.
    """

    def __init__(self, mode: str = "peer", connect: str | None = None):
        self._mode = mode
        self._connect = connect
        self._handler: ReceiveHandler | None = None
        self._subscriptions: dict[str, list] = {}
        self._zenoh_session: Any = None
        self._use_native = False

    async def start(self) -> None:
        try:
            import zenoh  # type: ignore
            conf = zenoh.Config()
            if self._connect:
                conf.insert_json5("connect/endpoints", f'["{self._connect}"]')
            self._zenoh_session = zenoh.open(conf)
            self._use_native = True
            logger.info("Zenoh native session started (mode=%s)", self._mode)
        except ImportError:
            logger.info("zenoh package not installed — using in-process pub/sub router")
            self._use_native = False

    async def stop(self) -> None:
        if self._zenoh_session:
            self._zenoh_session.close()

    async def send(self, envelope: Envelope) -> None:
        wire = encode(envelope.message, WireFormat.BINARY)
        if self._use_native and self._zenoh_session:
            self._zenoh_session.put(envelope.topic, wire)
        else:
            await self._local_publish(envelope.topic, wire)

    def set_receive_handler(self, handler: ReceiveHandler) -> None:
        self._handler = handler

    def subscribe(self, key_expr: str) -> None:
        if self._use_native and self._zenoh_session:
            def callback(sample):
                topic = str(sample.key_expr)
                msg = decode(bytes(sample.payload), WireFormat.BINARY)
                asyncio.get_event_loop().create_task(
                    self._handler(Envelope(topic=topic, message=msg))
                )
            sub = self._zenoh_session.declare_subscriber(key_expr, callback)
            self._subscriptions[key_expr] = sub
        else:
            self._subscriptions[key_expr] = []

    async def _local_publish(self, topic: str, wire: bytes) -> None:
        if not self._handler:
            return
        msg = decode(wire, WireFormat.BINARY)
        envelope = Envelope(topic=topic, message=msg)
        for key_expr in self._subscriptions:
            if topic_matches(key_expr, topic):
                await self._handler(envelope)
