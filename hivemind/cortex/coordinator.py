"""Swarm brain — ties world model, allocation, and comms into autonomous behavior."""

from __future__ import annotations

import asyncio
import logging
import time
import uuid

from hivemind.agent.base import BaseAgent
from hivemind.agent.profiles import create_agent
from hivemind.comms.bus import MeshBus
from hivemind.comms.gossip import GossipStore
from hivemind.core.messages import FormationCommand, FormationType, Message, MessageType
from hivemind.core.types import (
    AgentId,
    AgentRole,
    AgentState,
    Mission,
    Task,
    TaskPriority,
    TaskType,
    Track,
    Vector3,
)
from hivemind.cortex.allocator import TaskAllocator
from hivemind.cortex.formation import FormationController
from hivemind.world.model import WorldModel

logger = logging.getLogger(__name__)


class SwarmCoordinator:
    """
    The hivemind. Runs on a leader node or ground station.
    Decomposes missions, allocates tasks, maintains world model.
    """

    def __init__(self, swarm_id: str = "default", bus: MeshBus | None = None):
        self.swarm_id = swarm_id
        self.bus = bus or MeshBus()
        self.world = WorldModel()
        self.allocator = TaskAllocator()
        self.formation = FormationController()
        self.agents: dict[AgentId, BaseAgent] = {}
        self._gossip = GossipStore(AgentId(f"coord-{swarm_id}"))
        self._pending_tasks: list[Task] = []
        self._leader: AgentId | None = None
        self._running = False

    def spawn_agent(
        self,
        profile_name: str,
        role: AgentRole = AgentRole.SCOUT,
        position: Vector3 | None = None,
    ) -> BaseAgent:
        state = create_agent(profile_name, role=role, position=position)
        state.swarm_id = self.swarm_id
        self.bus.register_agent(state)
        self.world.update_agent(state)
        agent = BaseAgent(state, self.bus)
        self.agents[state.agent_id] = agent
        if role == AgentRole.LEADER or self._leader is None:
            self._leader = state.agent_id
        return agent

    async def start(self) -> None:
        self._running = True
        await self.bus.start()
        self.bus.subscribe(AgentId(f"coord-{self.swarm_id}"), self._on_message)
        for agent in self.agents.values():
            await agent.start()
        asyncio.create_task(self._coordination_loop())
        logger.info(
            "Swarm '%s' online with %d agents",
            self.swarm_id, len(self.agents),
        )

    async def stop(self) -> None:
        self._running = False
        for agent in self.agents.values():
            await agent.stop()

    async def _coordination_loop(self) -> None:
        while self._running:
            await self._process_pending_tasks()
            await self._sync_world_from_agents()
            await asyncio.sleep(0.5)

    async def _process_pending_tasks(self) -> None:
        remaining = []
        for task in self._pending_tasks:
            agent_id = self.allocator.allocate(task, self.world.agents, task.target_position)
            if agent_id:
                task.assigned_to = agent_id
                await self.bus.publish(Message.task_offer(AgentId(f"coord-{self.swarm_id}"), task))
                logger.info("Allocated %s → agent %s", task.task_type.value, agent_id)
            else:
                remaining.append(task)
        self._pending_tasks = remaining

    async def _sync_world_from_agents(self) -> None:
        for agent in self.agents.values():
            self.world.update_agent(agent.state)

    async def _on_message(self, msg: Message) -> None:
        if msg.msg_type == MessageType.TRACK_REPORT:
            track = Track(**msg.payload["track"])
            fused = self.world.ingest_track(track)
            logger.info("Track fused: %s (threat=%d)", fused.track_id, fused.threat_level)
            if fused.threat_level >= 7:
                await self._auto_engage(fused)
        elif msg.msg_type == MessageType.GOSSIP:
            self._gossip.merge(msg)
        elif msg.msg_type == MessageType.HEARTBEAT:
            state = AgentState(**msg.payload["state"])
            self.world.update_agent(state)

    async def _auto_engage(self, track: Track) -> None:
        """Emergent behavior: high-threat tracks trigger intercept/strike tasks."""
        task_type = TaskType.INTERCEPT
        strike_agents = [a for a in self.world.agents if a.capabilities.weapon_types]
        if strike_agents:
            task_type = TaskType.STRIKE
        task = self.allocator.create_task(
            task_type=task_type,
            target_position=track.position,
            target_track_id=track.track_id,
            priority=TaskPriority.CRITICAL,
        )
        self._pending_tasks.append(task)

    def submit_task(self, task: Task) -> None:
        self._pending_tasks.append(task)

    def submit_mission(self, mission: Mission) -> None:
        phase = mission.phases[mission.active_phase]
        for task in phase.tasks:
            self._pending_tasks.append(task)
        self._gossip.put(f"mission:{mission.mission_id}", mission.model_dump())

    async def set_formation(
        self,
        formation_type: FormationType,
        spacing_m: float = 50.0,
    ) -> None:
        if not self._leader:
            return
        members = list(self.agents.keys())
        cmd = FormationCommand(
            formation_type=formation_type,
            leader=self._leader,
            spacing_m=spacing_m,
            members=members,
        )
        leader = self.agents[self._leader].state
        slots = self.formation.compute_slots(cmd, leader.pose.position, leader.pose.heading_deg)
        for agent_id, slot in slots.items():
            await self.bus.publish(Message(
                msg_id=f"fc-{agent_id}",
                msg_type=MessageType.FORMATION_CMD,
                sender=AgentId(f"coord-{self.swarm_id}"),
                payload={"slot_position": slot.model_dump()},
            ))

    @property
    def status(self) -> dict:
        return {
            "swarm_id": self.swarm_id,
            "agents": len(self.agents),
            "tracks": len(self.world.tracks),
            "threats": len(self.world.threats()),
            "pending_tasks": len(self._pending_tasks),
            "leader": str(self._leader),
        }
