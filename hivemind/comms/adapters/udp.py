"""UDP multicast transport — LAN / local mesh testing."""

from __future__ import annotations

import asyncio
import logging
import socket
import struct

from hivemind.comms.codec import WireFormat, decode, encode
from hivemind.comms.transport import Envelope, ReceiveHandler, Transport

logger = logging.getLogger(__name__)

DEFAULT_GROUP = "239.0.0.1"
DEFAULT_PORT = 5777


class UdpMulticastTransport(Transport):
    """
    UDP multicast for local mesh testing.
    Production: pair with frequency-hopping radio drivers.
    """

    def __init__(
        self,
        group: str = DEFAULT_GROUP,
        port: int = DEFAULT_PORT,
        bind_addr: str = "0.0.0.0",
        ttl: int = 1,
    ):
        self._group = group
        self._port = port
        self._bind_addr = bind_addr
        self._ttl = ttl
        self._handler: ReceiveHandler | None = None
        self._sock: socket.socket | None = None
        self._recv_task: asyncio.Task | None = None
        self._running = False

    async def start(self) -> None:
        self._sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP)
        self._sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self._sock.bind((self._bind_addr, self._port))
        mreq = struct.pack("4s4s", socket.inet_aton(self._group), socket.inet_aton(self._bind_addr))
        self._sock.setsockopt(socket.IPPROTO_IP, socket.IP_ADD_MEMBERSHIP, mreq)
        self._sock.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, self._ttl)
        self._sock.setblocking(False)
        self._running = True
        self._recv_task = asyncio.create_task(self._recv_loop())
        logger.info("UDP multicast listening on %s:%d", self._group, self._port)

    async def stop(self) -> None:
        self._running = False
        if self._recv_task:
            self._recv_task.cancel()
        if self._sock:
            self._sock.close()
            self._sock = None

    async def send(self, envelope: Envelope) -> None:
        if not self._sock:
            raise RuntimeError("Transport not started")
        wire = encode(envelope.message, WireFormat.BINARY)
        # Prefix topic length + topic for demux
        topic_bytes = envelope.topic.encode("utf-8")
        frame = struct.pack("!H", len(topic_bytes)) + topic_bytes + wire
        loop = asyncio.get_event_loop()
        await loop.run_in_executor(
            None, self._sock.sendto, frame, (self._group, self._port)
        )

    def set_receive_handler(self, handler: ReceiveHandler) -> None:
        self._handler = handler

    async def _recv_loop(self) -> None:
        loop = asyncio.get_event_loop()
        while self._running and self._sock:
            try:
                data, _ = await loop.run_in_executor(None, self._sock.recvfrom, 65535)
                topic_len = struct.unpack("!H", data[:2])[0]
                topic = data[2 : 2 + topic_len].decode("utf-8")
                msg = decode(data[2 + topic_len :], WireFormat.BINARY)
                envelope = Envelope(topic=topic, message=msg)
                if self._handler:
                    await self._handler(envelope)
            except BlockingIOError:
                await asyncio.sleep(0.01)
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.warning("UDP recv error: %s", e)
                await asyncio.sleep(0.1)
