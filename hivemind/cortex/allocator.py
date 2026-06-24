"""Market-based task allocation — agents bid on tasks by fitness."""

from __future__ import annotations

import uuid

from hivemind.core.types import (
    AgentId,
    AgentState,
    AgentStatus,
    Task,
    TaskPriority,
    TaskType,
    Vector3,
)


class TaskAllocator:
    """
    Auction-style allocator. Score = capability fit × proximity × availability.
    Works identically for 6 drones or 4 fighters — only capabilities differ.
    """

    def allocate(
        self,
        task: Task,
        agents: list[AgentState],
        world_position: Vector3 | None = None,
    ) -> AgentId | None:
        target = world_position or task.target_position
        candidates = [
            a for a in agents
            if a.status in (AgentStatus.IDLE, AgentStatus.EN_ROUTE)
            and a.assigned_task_id is None
        ]
        if not candidates:
            return None

        scored = [(self._score(task, agent, target), agent.agent_id) for agent in candidates]
        scored.sort(key=lambda x: x[0], reverse=True)
        best_score, best_id = scored[0]
        if best_score <= 0:
            return None
        return best_id

    def _score(
        self,
        task: Task,
        agent: AgentState,
        target: Vector3 | None,
    ) -> float:
        caps = agent.capabilities
        score = 1.0

        if task.task_type == TaskType.STRIKE:
            if not caps.weapon_types:
                return 0
            score *= 2.0
        elif task.task_type == TaskType.SEARCH:
            score *= len(caps.sensor_types) * 0.5 + 0.5
        elif task.task_type == TaskType.RELAY:
            if not caps.can_relay:
                return 0
            score *= 1.5
        elif task.task_type == TaskType.INTERCEPT:
            score *= caps.max_speed_mps / 100

        if target:
            dist_km = agent.pose.position.distance_to(target) / 1000
            if dist_km > caps.max_range_km:
                return 0
            score *= max(0.1, 1.0 - dist_km / caps.max_range_km)

        score *= task.priority.value / 10
        score *= agent.battery_pct / 100
        return score

    def create_task(
        self,
        task_type: TaskType,
        target_position: Vector3 | None = None,
        target_track_id: str | None = None,
        priority: TaskPriority = TaskPriority.ROUTINE,
    ) -> Task:
        return Task(
            task_id=str(uuid.uuid4())[:8],
            task_type=task_type,
            priority=priority,
            target_position=target_position,
            target_track_id=target_track_id,
        )
