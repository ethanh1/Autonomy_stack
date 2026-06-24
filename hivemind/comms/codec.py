"""Message serialization — JSON default, compact binary optional."""

from __future__ import annotations

import json
import struct
from enum import Enum

from hivemind.core.messages import Message


class WireFormat(str, Enum):
    JSON = "json"
    BINARY = "binary"


MAGIC = b"HIVE"
_VERSION = 1


def encode(msg: Message, fmt: WireFormat = WireFormat.JSON) -> bytes:
    if fmt == WireFormat.JSON:
        return json.dumps(msg.model_dump(), separators=(",", ":")).encode("utf-8")
    payload = json.dumps(msg.model_dump(), separators=(",", ":")).encode("utf-8")
    header = struct.pack("!4sBH", MAGIC, _VERSION, len(payload))
    return header + payload


def decode(data: bytes, fmt: WireFormat = WireFormat.JSON) -> Message:
    if fmt == WireFormat.JSON:
        return Message(**json.loads(data.decode("utf-8")))
    if len(data) < 7 or data[:4] != MAGIC:
        raise ValueError("Invalid binary frame")
    _, version, length = struct.unpack("!4sBH", data[:7])
    if version != _VERSION:
        raise ValueError(f"Unsupported wire version: {version}")
    payload = data[7 : 7 + length]
    return Message(**json.loads(payload.decode("utf-8")))
