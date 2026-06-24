"""Hardware-backed agent — real telemetry + autopilot commands."""

from __future__ import annotations

import asyncio
import logging
import time

from hivemind.agent.base import BaseAgent
from hivemind.comms.bus import MeshBus
from hivemind.core.messages import Message, MessageType, OperatorCommand
from hivemind.core.types import AgentState, AgentStatus, Task, Vector3
from hivemind.hardware.autopilot import AutopilotLink

logger = logging.getLogger(__name__)


class HardwareAgent(BaseAgent):
    """
    Runs on a companion computer (Pi, Jetson, NUC).
    - Syncs pose/battery from MAVLink telemetry
    - Executes tasks via autopilot goto / RTL
    - Publishes heartbeats to swarm mesh
    """

    def __init__(
        self,
        state: AgentState,
        bus: MeshBus,
        autopilot: AutopilotLink,
        telemetry_hz: float = 5.0,
        heartbeat_hz: float = 1.0,
        goto_tolerance_m: float = 15.0,
        cruise_speed_mps: float = 10.0,
        require_gps: bool = True,
        min_satellites: int = 6,
    ):
        super().__init__(state, bus)
        self.autopilot = autopilot
        self._telemetry_hz = telemetry_hz
        self._heartbeat_hz = heartbeat_hz
        self._goto_tolerance_m = goto_tolerance_m
        self._cruise_speed_mps = cruise_speed_mps
        self._require_gps = require_gps
        self._min_satellites = min_satellites
        self._telemetry_task: asyncio.Task | None = None

    async def start(self) -> None:
        if self._require_gps:
            await self._wait_for_gps()
        self.bus.register_agent(self.state)
        self.bus.set_local_agent(self.agent_id)
        self._running = True
        self.bus.subscribe(self.agent_id, self._on_message)
        self._telemetry_task = asyncio.create_task(self._telemetry_loop())
        asyncio.create_task(self._heartbeat_loop())
        asyncio.create_task(self._task_loop())
        logger.info(
            "Hardware agent %s online — autopilot %s",
            self.agent_id, self.autopilot.connection_string,
        )

    async def stop(self) -> None:
        self._running = False
        if self._telemetry_task:
            self._telemetry_task.cancel()
        self.bus.unsubscribe(self.agent_id)
        await self.autopilot.disconnect()

    async def _wait_for_gps(self, timeout_sec: float = 120.0) -> None:
        deadline = time.time() + timeout_sec
        while time.time() < deadline:
            if self.autopilot.has_gps_lock(self._min_satellites):
                return
            await asyncio.sleep(0.5)
        raise TimeoutError("GPS lock not acquired — refusing to arm autonomy")

    async def _telemetry_loop(self) -> None:
        interval = 1.0 / self._telemetry_hz
        while self._running:
            pose = self.autopilot.get_pose()
            if pose:
                self.state.pose = pose
                self.state.battery_pct = self.autopilot.telemetry.battery_pct
                self.bus.update_agent_state(self.state)
            await asyncio.sleep(interval)

    async def _heartbeat_loop(self) -> None:
        while self._running:
            self.state.last_heartbeat = time.time()
            pose = self.autopilot.get_pose()
            if pose:
                self.state.pose = pose
            self.state.battery_pct = self.autopilot.telemetry.battery_pct
            await self.bus.publish(Message.heartbeat(self.agent_id, self.state))
            await asyncio.sleep(1.0 / self._heartbeat_hz)

    async def _navigate_to(self, target: Vector3) -> None:
        self.state.status = AgentStatus.EN_ROUTE
        try:
            await self.autopilot.set_mode("GUIDED")
        except Exception as e:
            logger.warning("Could not set GUIDED mode: %s", e)
        await self.autopilot.goto_local(target, speed_mps=self._cruise_speed_mps)

    def _at_target(self, target: Vector3, tolerance_m: float | None = None) -> bool:
        tol = tolerance_m or self._goto_tolerance_m
        dist = self.autopilot.distance_to_local(target)
        return dist is not None and dist <= tol

    async def _on_command(self, msg: Message) -> None:
        await super()._on_command(msg)
        cmd = OperatorCommand(**msg.payload)
        if cmd.command == "rtb":
            await self.autopilot.rtl()
        elif cmd.command == "hold":
            await self.autopilot.hold()
        elif cmd.command == "abort":
            await self.autopilot.hold()
