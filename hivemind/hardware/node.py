"""Companion-computer node — wires autopilot + swarm mesh + hivemind agent."""

from __future__ import annotations

import asyncio
import logging
import signal

from hivemind.agent.profiles import create_agent
from hivemind.comms.adapters.memory import InMemoryTransport
from hivemind.comms.adapters.udp import UdpMulticastTransport
from hivemind.comms.adapters.zenoh import ZenohTransport
from hivemind.comms.bus import MeshBus
from hivemind.comms.transport import Transport
from hivemind.core.types import AgentRole
from hivemind.hardware.agent import HardwareAgent
from hivemind.hardware.autopilot import AutopilotLink
from hivemind.hardware.config import HardwareConfig

logger = logging.getLogger(__name__)


class HardwareNode:
    """
    Full hardware stack for one airframe.

    Architecture on the companion computer:
      ┌─────────────┐     MAVLink      ┌──────────────┐
      │  Hivemind   │◄──────────────►│  Autopilot   │
      │  Agent      │  serial/UDP    │  PX4/ArduPilot│
      └──────┬──────┘                └──────────────┘
             │ UDP/Zenoh mesh
      ┌──────▼──────┐
      │  Swarm / GCS │
      └─────────────┘
    """

    def __init__(self, config: HardwareConfig):
        self.config = config
        self.autopilot = AutopilotLink(
            config.autopilot_connection,
            target_sysid=config.autopilot_sysid,
        )
        self.bus = self._build_bus()
        state = create_agent(
            config.profile,
            role=AgentRole(config.role),
            agent_id=config.resolved_agent_id,
        )
        state.swarm_id = config.swarm_id
        self.agent = HardwareAgent(
            state=state,
            bus=self.bus,
            autopilot=self.autopilot,
            telemetry_hz=config.telemetry_hz,
            heartbeat_hz=config.heartbeat_hz,
            goto_tolerance_m=config.goto_tolerance_m,
            cruise_speed_mps=config.default_cruise_speed_mps,
            require_gps=config.require_gps_lock,
            min_satellites=config.min_satellites,
        )

    def _build_bus(self) -> MeshBus:
        transport = self._build_transport()
        return MeshBus(
            swarm_id=self.config.swarm_id,
            transport=transport,
            simulate_link_effects=self.config.simulate_link_effects,
            bridged=True,
        )

    def _build_transport(self) -> Transport:
        t = self.config.swarm_transport.lower()
        if t == "udp":
            return UdpMulticastTransport(
                group=self.config.swarm_udp_group,
                port=self.config.swarm_udp_port,
            )
        if t == "zenoh":
            return ZenohTransport(connect=self.config.zenoh_connect)
        if t == "memory":
            return InMemoryTransport(domain=self.config.swarm_id)
        raise ValueError(f"Unknown swarm transport: {t}")

    async def run(self) -> None:
        loop = asyncio.get_event_loop()
        for sig in (signal.SIGINT, signal.SIGTERM):
            try:
                loop.add_signal_handler(sig, lambda: asyncio.create_task(self.shutdown()))
            except NotImplementedError:
                pass  # Windows

        await self.autopilot.connect()
        await self.bus.start()
        await self.agent.start()
        logger.info(
            "Node running — agent=%s swarm=%s profile=%s",
            self.agent.agent_id, self.config.swarm_id, self.config.profile,
        )
        try:
            while self.agent._running:
                await asyncio.sleep(1.0)
        except asyncio.CancelledError:
            pass

    async def shutdown(self) -> None:
        logger.info("Shutting down hardware node...")
        await self.agent.stop()
        await self.bus.stop()

    @classmethod
    async def from_config_file(cls, path: str) -> HardwareNode:
        return cls(HardwareConfig.from_file(path))
