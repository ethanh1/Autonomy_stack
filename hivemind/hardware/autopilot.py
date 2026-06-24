"""MAVLink autopilot link — telemetry read + flight commands."""

from __future__ import annotations

import asyncio
import logging
import math
import time
from dataclasses import dataclass, field

from hivemind.core.types import AgentStatus, Pose, Vector3
from hivemind.hardware.frame import LocalFrame

logger = logging.getLogger(__name__)


@dataclass
class TelemetrySnapshot:
    lat: float = 0.0
    lon: float = 0.0
    alt_m: float = 0.0
    relative_alt_m: float = 0.0
    heading_deg: float = 0.0
    groundspeed_mps: float = 0.0
    vx: float = 0.0
    vy: float = 0.0
    vz: float = 0.0
    battery_pct: float = 100.0
    satellites: int = 0
    gps_fix: int = 0
    armed: bool = False
    flight_mode: str = "UNKNOWN"
    timestamp: float = field(default_factory=time.time)


class AutopilotLink:
    """
    Async wrapper around pymavlink for real flight controllers (PX4, ArduPilot).

    Connection strings (pymavlink mavutil):
      serial:/dev/ttyUSB0:57600
      udp:127.0.0.1:14550
      udpin:0.0.0.0:14550
      tcp:192.168.1.10:5760
    """

    def __init__(self, connection_string: str, target_sysid: int | None = None):
        self.connection_string = connection_string
        self.target_sysid = target_sysid
        self._conn = None
        self._mavutil = None
        self._running = False
        self._telemetry = TelemetrySnapshot()
        self._frame: LocalFrame | None = None
        self._recv_task: asyncio.Task | None = None
        self._lock = asyncio.Lock()

    async def connect(self, timeout_sec: float = 30.0) -> None:
        mavutil = self._import_mavutil()
        loop = asyncio.get_event_loop()
        logger.info("Connecting to autopilot: %s", self.connection_string)
        self._conn = await loop.run_in_executor(
            None, lambda: mavutil.mavlink_connection(self.connection_string)
        )
        logger.info("Waiting for heartbeat...")
        hb = await loop.run_in_executor(
            None, lambda: self._conn.wait_heartbeat(timeout=timeout_sec)
        )
        if self.target_sysid is None:
            self.target_sysid = self._conn.target_system
        logger.info(
            "Autopilot online — sysid=%d compid=%d",
            self._conn.target_system,
            self._conn.target_component,
        )
        self._mavutil = mavutil
        self._running = True
        self._recv_task = asyncio.create_task(self._recv_loop())

    async def disconnect(self) -> None:
        self._running = False
        if self._recv_task:
            self._recv_task.cancel()
        if self._conn and hasattr(self._conn, "close"):
            self._conn.close()

    def _import_mavutil(self):
        try:
            from pymavlink import mavutil
            return mavutil
        except ImportError as e:
            raise ImportError(
                "pymavlink required for hardware: pip install hivemind[hardware]"
            ) from e

    async def _recv_loop(self) -> None:
        loop = asyncio.get_event_loop()
        while self._running:
            try:
                msg = await loop.run_in_executor(
                    None, lambda: self._conn.recv_match(blocking=True, timeout=1.0)
                )
                if msg is not None:
                    self._handle_message(msg)
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.debug("MAVLink recv: %s", e)
                await asyncio.sleep(0.1)

    def _handle_message(self, msg) -> None:
        t = msg.get_type()
        if t == "GLOBAL_POSITION_INT":
            self._telemetry.lat = msg.lat / 1e7
            self._telemetry.lon = msg.lon / 1e7
            self._telemetry.alt_m = msg.alt / 1000.0
            self._telemetry.relative_alt_m = msg.relative_alt / 1000.0
            self._telemetry.vx = msg.vx / 100.0
            self._telemetry.vy = msg.vy / 100.0
            self._telemetry.vz = msg.vz / 100.0
            self._telemetry.timestamp = time.time()
            if self._frame is None and self._telemetry.lat != 0:
                self._frame = LocalFrame.from_first_fix(
                    self._telemetry.lat, self._telemetry.lon, self._telemetry.alt_m
                )
                logger.info(
                    "Local frame origin: %.6f, %.6f",
                    self._telemetry.lat, self._telemetry.lon,
                )
        elif t == "VFR_HUD":
            self._telemetry.heading_deg = msg.heading
            self._telemetry.groundspeed_mps = msg.groundspeed
        elif t == "GPS_RAW_INT":
            self._telemetry.satellites = msg.satellites_visible
            self._telemetry.gps_fix = msg.fix_type
        elif t == "SYS_STATUS":
            if msg.battery_remaining >= 0:
                self._telemetry.battery_pct = float(msg.battery_remaining)
        elif t == "HEARTBEAT":
            if msg.get_srcSystem() == self._conn.target_system:
                self._telemetry.armed = bool(msg.base_mode & 128)
                self._telemetry.flight_mode = self._conn.flightmode

    @property
    def telemetry(self) -> TelemetrySnapshot:
        return self._telemetry

    @property
    def frame(self) -> LocalFrame | None:
        return self._frame

    def has_gps_lock(self, min_sats: int = 6) -> bool:
        return self._telemetry.gps_fix >= 3 and self._telemetry.satellites >= min_sats

    def get_pose(self) -> Pose | None:
        if self._frame is None:
            return None
        pos = self._frame.gps_to_local(
            self._telemetry.lat, self._telemetry.lon, self._telemetry.alt_m
        )
        return Pose(
            position=pos,
            heading_deg=self._telemetry.heading_deg,
            velocity_mps=Vector3(
                x=self._telemetry.vx, y=self._telemetry.vy, z=self._telemetry.vz
            ),
        )

    async def set_mode(self, mode: str) -> None:
        """Set flight mode — GUIDED, AUTO, LOITER, RTL, etc."""
        async with self._lock:
            loop = asyncio.get_event_loop()
            await loop.run_in_executor(None, self._conn.set_mode, mode)
            logger.info("Flight mode → %s", mode)

    async def arm(self, arm: bool = True) -> None:
        mavutil = self._mavutil
        async with self._lock:
            loop = asyncio.get_event_loop()

            def _send():
                self._conn.mav.command_long_send(
                    self._conn.target_system,
                    self._conn.target_component,
                    mavutil.mavlink.MAV_CMD_COMPONENT_ARM_DISARM,
                    0,
                    1.0 if arm else 0.0,
                    0, 0, 0, 0, 0, 0,
                )

            await loop.run_in_executor(None, _send)
            logger.info("Arm command sent: %s", arm)

    async def goto_local(self, target: Vector3, speed_mps: float = 10.0) -> None:
        """Fly to local NED position via SET_POSITION_TARGET_LOCAL_NED."""
        if self._frame is None:
            raise RuntimeError("No GPS fix — cannot navigate")
        geo = self._frame.local_to_gps(target)
        await self.goto_global(geo.lat, geo.lon, geo.alt_m, speed_mps)

    async def goto_global(
        self, lat: float, lon: float, alt_m: float, speed_mps: float = 10.0
    ) -> None:
        """COMMAND_INT navigate to lat/lon/alt (works on ArduPilot + PX4)."""
        async with self._lock:
            mavutil = self._mavutil
            loop = asyncio.get_event_loop()

            def _send():
                self._conn.mav.command_int_send(
                    self._conn.target_system,
                    self._conn.target_component,
                    mavutil.mavlink.MAV_FRAME_GLOBAL_RELATIVE_ALT_INT,
                    mavutil.mavlink.MAV_CMD_DO_REPOSITION,
                    0,  # current
                    0,  # autocontinue
                    speed_mps,
                    0, 0, 0,  # yaw, lat, lon placeholders
                    int(lat * 1e7),
                    int(lon * 1e7),
                    alt_m,
                )

            await loop.run_in_executor(None, _send)
            logger.info("Goto: %.6f, %.6f, %.1fm @ %.1f m/s", lat, lon, alt_m, speed_mps)

    async def rtl(self) -> None:
        await self.set_mode("RTL")

    async def hold(self) -> None:
        await self.set_mode("LOITER")

    def distance_to_local(self, target: Vector3) -> float | None:
        pose = self.get_pose()
        if pose is None:
            return None
        return pose.position.distance_to(target)
