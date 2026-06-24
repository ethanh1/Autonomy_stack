"""Single-agent runtime — runs on every node regardless of airframe."""

from __future__ import annotations

import asyncio
import logging
import time
from typing import Callable, Awaitable

from hivemind.core.messages import Message, MessageType, OperatorCommand
from hivemind.core.types import (
    AgentId,
    AgentState,
    AgentStatus,
    Pose,
    Task,
    TaskType,
    Vector3,
)
from hivemind.comms.bus import MeshBus

logger = logging.getLogger(__name__)


class BaseAgent:
    """Autonomous node. Subclass or inject behaviors for platform-specific logic."""

    def __init__(self, state: AgentState, bus: MeshBus):
        self.state = state
        self.bus = bus
        self._running = False
        self._current_task: Task | None = None
        self._handlers: dict[MessageType, Callable] = {
            MessageType.TASK_OFFER: self._on_task_offer,
            MessageType.COMMAND: self._on_command,
            MessageType.FORMATION_CMD: self._on_formation_cmd,
        }

    @property
    def agent_id(self) -> AgentId:
        return self.state.agent_id

    async def start(self) -> None:
        self._running = True
        self.bus.subscribe(self.agent_id, self._on_message)
        asyncio.create_task(self._heartbeat_loop())
        asyncio.create_task(self._task_loop())
        logger.info("Agent %s (%s) online", self.agent_id, self.state.vehicle_class.value)

    async def stop(self) -> None:
        self._running = False
        self.bus.unsubscribe(self.agent_id)

    async def _heartbeat_loop(self) -> None:
        while self._running:
            self.state.last_heartbeat = time.time()
            await self.bus.publish(Message.heartbeat(self.agent_id, self.state))
            await asyncio.sleep(1.0)

    async def _task_loop(self) -> None:
        while self._running:
            if self._current_task and self.state.status == AgentStatus.ON_TASK:
                await self._execute_task(self._current_task)
            await asyncio.sleep(0.1)

    async def _execute_task(self, task: Task) -> None:
        """Default task execution — move toward target. Override for platform logic."""
        if task.target_position:
            await self._navigate_to(task.target_position)
            if self._at_target(task.target_position):
                await self._complete_task(task)

    async def _navigate_to(self, target: Vector3) -> None:
        pos = self.state.pose.position
        speed = min(self.state.capabilities.max_speed_mps, 50.0)
        dx = target.x - pos.x
        dy = target.y - pos.y
        dz = target.z - pos.z
        dist = pos.distance_to(target)
        if dist < 1.0:
            return
        step = min(speed * 0.1, dist)
        ratio = step / dist
        self.state.pose = Pose(
            position=Vector3(
                x=pos.x + dx * ratio,
                y=pos.y + dy * ratio,
                z=pos.z + dz * ratio,
            ),
            heading_deg=self.state.pose.heading_deg,
            velocity_mps=Vector3(x=dx / dist * speed, y=dy / dist * speed, z=dz / dist * speed),
        )
        self.state.status = AgentStatus.EN_ROUTE

    def _at_target(self, target: Vector3, tolerance_m: float = 10.0) -> bool:
        return self.state.pose.position.distance_to(target) <= tolerance_m

    async def _complete_task(self, task: Task) -> None:
        self._current_task = None
        self.state.status = AgentStatus.IDLE
        self.state.assigned_task_id = None
        await self.bus.publish(Message(
            msg_id=f"tc-{task.task_id}",
            msg_type=MessageType.TASK_COMPLETE,
            sender=self.agent_id,
            payload={"task_id": task.task_id},
        ))

    async def _on_message(self, msg: Message) -> None:
        handler = self._handlers.get(msg.msg_type)
        if handler:
            await handler(msg)

    async def _on_task_offer(self, msg: Message) -> None:
        if self.state.status not in (AgentStatus.IDLE, AgentStatus.EN_ROUTE):
            return
        task = Task(**msg.payload["task"])
        if self._can_accept(task):
            self._current_task = task
            self.state.status = AgentStatus.ON_TASK
            self.state.assigned_task_id = task.task_id
            await self.bus.publish(Message(
                msg_id=f"ta-{task.task_id}",
                msg_type=MessageType.TASK_ACCEPT,
                sender=self.agent_id,
                payload={"task_id": task.task_id},
            ))

    def _can_accept(self, task: Task) -> bool:
        caps = self.state.capabilities
        if task.task_type == TaskType.STRIKE and not caps.weapon_types:
            return False
        if task.task_type == TaskType.RELAY and not caps.can_relay:
            return False
        return True

    async def _on_command(self, msg: Message) -> None:
        cmd = OperatorCommand(**msg.payload)
        if cmd.command == "abort":
            self._current_task = None
            self.state.status = AgentStatus.IDLE
        elif cmd.command == "rtb":
            self._current_task = None
            self.state.status = AgentStatus.RTB
        elif cmd.command == "hold":
            self.state.status = AgentStatus.IDLE

    async def _on_formation_cmd(self, msg: Message) -> None:
        slot = msg.payload.get("slot_position")
        if slot:
            await self._navigate_to(Vector3(**slot))

    def report_track(self, track_data: dict) -> Awaitable[None]:
        from hivemind.core.types import Track
        from hivemind.core.messages import Message
        track = Track(**track_data)
        return self.bus.publish(Message.track_report(self.agent_id, track))
