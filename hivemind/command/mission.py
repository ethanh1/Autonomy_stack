"""Mission DSL — operator defines intent, cortex decomposes into tasks."""

from __future__ import annotations

import uuid

from hivemind.core.types import (
    Mission,
    MissionPhase,
    Task,
    TaskPriority,
    TaskType,
    Vector3,
)


class MissionBuilder:
    """Fluent API for building missions."""

    def __init__(self, name: str):
        self._mission = Mission(
            mission_id=str(uuid.uuid4())[:8],
            name=name,
        )
        self._current_phase = MissionPhase(name="phase_1")
        self._mission.phases.append(self._current_phase)

    def phase(self, name: str) -> MissionBuilder:
        self._current_phase = MissionPhase(name=name)
        self._mission.phases.append(self._current_phase)
        return self

    def patrol(self, position: Vector3, priority: TaskPriority = TaskPriority.ROUTINE) -> MissionBuilder:
        self._current_phase.tasks.append(Task(
            task_id=str(uuid.uuid4())[:8],
            task_type=TaskType.PATROL,
            priority=priority,
            target_position=position,
        ))
        return self

    def search(self, area_center: Vector3, priority: TaskPriority = TaskPriority.ELEVATED) -> MissionBuilder:
        self._current_phase.tasks.append(Task(
            task_id=str(uuid.uuid4())[:8],
            task_type=TaskType.SEARCH,
            priority=priority,
            target_position=area_center,
        ))
        return self

    def strike(self, target: Vector3, priority: TaskPriority = TaskPriority.CRITICAL) -> MissionBuilder:
        self._current_phase.tasks.append(Task(
            task_id=str(uuid.uuid4())[:8],
            task_type=TaskType.STRIKE,
            priority=priority,
            target_position=target,
        ))
        return self

    def escort(self, route: Vector3) -> MissionBuilder:
        self._current_phase.tasks.append(Task(
            task_id=str(uuid.uuid4())[:8],
            task_type=TaskType.ESCORT,
            target_position=route,
        ))
        return self

    def roe(self, **rules) -> MissionBuilder:
        self._current_phase.roe.update(rules)
        return self

    def build(self) -> Mission:
        return self._mission
