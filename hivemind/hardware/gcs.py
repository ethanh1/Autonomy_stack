"""GCS bridge — operator station receives swarm mesh on companion laptop."""

from __future__ import annotations

import asyncio
import logging

from hivemind.comms.adapters.udp import UdpMulticastTransport
from hivemind.comms.bus import MeshBus
from hivemind.core.messages import Message, MessageType, OperatorCommand
from hivemind.core.types import AgentId
from hivemind.hardware.config import HardwareConfig
from hivemind.world.model import WorldModel

logger = logging.getLogger(__name__)


class GcsBridge:
    """
    Ground control station bridge.
    Listens on swarm UDP mesh, maintains world model, sends operator commands.
  """

    def __init__(
        self,
        swarm_id: str = "default",
        udp_group: str = "239.0.0.1",
        udp_port: int = 5777,
    ):
        transport = UdpMulticastTransport(group=udp_group, port=udp_port)
        self.bus = MeshBus(
            swarm_id=swarm_id,
            transport=transport,
            simulate_link_effects=False,
            bridged=True,
        )
        self.world = WorldModel()
        self._gcs_id = AgentId("gcs")

    async def start(self) -> None:
        await self.bus.start()
        self.bus.subscribe(self._gcs_id, self._on_message)
        self.bus.subscribe_topic("telemetry", self._on_telemetry)
        logger.info("GCS bridge listening on swarm mesh")

    async def stop(self) -> None:
        await self.bus.stop()

    async def _on_message(self, msg: Message) -> None:
        if msg.msg_type == MessageType.HEARTBEAT:
            from hivemind.core.types import AgentState
            state = AgentState(**msg.payload["state"])
            self.world.update_agent(state)
            logger.debug("Agent %s @ %.0f,%.0f battery=%.0f%%",
                           state.agent_id, state.pose.position.x,
                           state.pose.position.y, state.battery_pct)
        elif msg.msg_type == MessageType.TRACK_REPORT:
            from hivemind.core.types import Track
            self.world.ingest_track(Track(**msg.payload["track"]))

    async def _on_telemetry(self, msg: Message) -> None:
        await self._on_message(msg)

    async def send_command(
        self,
        command: str,
        target_agents: list[AgentId] | None = None,
        **params,
    ) -> None:
        cmd = OperatorCommand(command=command, target_agents=target_agents, params=params)
        await self.bus.bridge_send(Message(
            msg_id=f"cmd-{command}-{asyncio.get_event_loop().time()}",
            msg_type=MessageType.COMMAND,
            sender=self._gcs_id,
            payload=cmd.model_dump(),
        ))
        logger.info("Command sent: %s → %s", command, target_agents or "all")

    def status(self) -> dict:
        return {
            "agents": len(self.world.agents),
            "tracks": len(self.world.tracks),
            "threats": len(self.world.threats()),
        }
