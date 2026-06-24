"""MAVLink bridge — wrap hivemind messages for PX4/ArduPilot ecosystems."""

from __future__ import annotations

import logging
import struct
from enum import IntEnum

from hivemind.comms.codec import WireFormat, decode, encode
from hivemind.core.messages import Message

logger = logging.getLogger(__name__)

# MAVLink v2 inspired framing (standalone — no pymavlink required)
MAVLINK_STX = 0xFD
HIVEMIND_MSG_ID = 50000  # custom message ID range


class MavlinkBridge:
    """
    Encode/decode hivemind messages into MAVLink-compatible frames.
    Use with serial, UDP, or pymavlink connection objects.

    Frame layout:
      [STX][len][incompat][compat][seq][sysid][compid][msgid:3][payload][crc:2]
    """

    def __init__(self, system_id: int = 1, component_id: int = 1):
        self.system_id = system_id
        self.component_id = component_id
        self._seq = 0

    def pack(self, msg: Message) -> bytes:
        payload = encode(msg, WireFormat.JSON)
        if len(payload) > 253:
            raise ValueError(f"Payload too large for MAVLink frame: {len(payload)}")
        self._seq = (self._seq + 1) % 256
        header = struct.pack(
            "<BBBBBBB",
            MAVLINK_STX,
            len(payload),
            0,  # incompat flags
            0,  # compat flags
            self._seq,
            self.system_id,
            self.component_id,
        )
        msg_id_bytes = struct.pack("<I", HIVEMIND_MSG_ID)[:3]
        crc = self._crc16(header[1:] + msg_id_bytes + payload)
        return header + msg_id_bytes + payload + struct.pack("<H", crc)

    def unpack(self, frame: bytes) -> Message | None:
        if len(frame) < 12 or frame[0] != MAVLINK_STX:
            return None
        payload_len = frame[1]
        msg_id = struct.unpack("<I", frame[7:10] + b"\x00")[0]
        if msg_id != HIVEMIND_MSG_ID:
            return None
        payload = frame[10 : 10 + payload_len]
        return decode(payload, WireFormat.JSON)

    def _crc16(self, data: bytes) -> int:
        """MAVLink X.25 CRC."""
        crc = 0xFFFF
        for byte in data:
            tmp = byte ^ (crc & 0xFF)
            tmp ^= (tmp << 4) & 0xFF
            crc = ((crc >> 8) ^ (tmp << 8) ^ (tmp << 3) ^ (tmp >> 4)) & 0xFFFF
        return crc

    @staticmethod
    def try_import_pymavlink():
        """Optional pymavlink integration for real autopilot links."""
        try:
            from pymavlink import mavutil  # type: ignore
            return mavutil
        except ImportError:
            logger.info("pymavlink not installed — using standalone MAVLink framing")
            return None

    async def send_via_connection(self, connection, msg: Message) -> None:
        """Send through a pymavlink connection if available."""
        mavutil = self.try_import_pymavlink()
        if mavutil and hasattr(connection, "mav"):
            payload = encode(msg, WireFormat.JSON)
            connection.mav.send(
                mavutil.mavlink.MAVLink_hivemind_message_message(
                    len(payload), payload,
                )
                if hasattr(mavutil.mavlink, "MAVLink_hivemind_message_message")
                else None
            )
        else:
            frame = self.pack(msg)
            if hasattr(connection, "write"):
                connection.write(frame)
            elif hasattr(connection, "send"):
                connection.send(frame)
