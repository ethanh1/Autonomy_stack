"""Formation geometry — scales from drone swarms to fighter packages."""

from __future__ import annotations

import math

from hivemind.core.messages import FormationCommand, FormationType
from hivemind.core.types import AgentId, Vector3


class FormationController:
    """Compute slot positions relative to a leader."""

    def compute_slots(
        self,
        cmd: FormationCommand,
        leader_position: Vector3,
        leader_heading_deg: float = 0.0,
    ) -> dict[AgentId, Vector3]:
        members = [m for m in cmd.members if m != cmd.leader]
        n = len(members)
        if n == 0:
            return {}

        spacing = cmd.spacing_m
        hdg = math.radians(leader_heading_deg)

        if cmd.formation_type == FormationType.LINE:
            return self._line(members, leader_position, hdg, spacing, cmd.altitude_offset_m)
        elif cmd.formation_type == FormationType.WEDGE:
            return self._wedge(members, leader_position, hdg, spacing, cmd.altitude_offset_m)
        elif cmd.formation_type == FormationType.ECHELON:
            return self._echelon(members, leader_position, hdg, spacing, cmd.altitude_offset_m)
        elif cmd.formation_type == FormationType.BOX:
            return self._box(members, leader_position, hdg, spacing, cmd.altitude_offset_m)
        else:
            return self._swarm_dispersed(members, leader_position, spacing)

    def _offset(self, pos: Vector3, hdg: float, forward: float, lateral: float, alt: float) -> Vector3:
        return Vector3(
            x=pos.x + forward * math.cos(hdg) - lateral * math.sin(hdg),
            y=pos.y + forward * math.sin(hdg) + lateral * math.cos(hdg),
            z=pos.z + alt,
        )

    def _line(self, members, leader_pos, hdg, spacing, alt) -> dict[AgentId, Vector3]:
        return {
            m: self._offset(leader_pos, hdg, -(i + 1) * spacing, 0, alt)
            for i, m in enumerate(members)
        }

    def _wedge(self, members, leader_pos, hdg, spacing, alt) -> dict[AgentId, Vector3]:
        slots = {}
        for i, m in enumerate(members):
            side = 1 if i % 2 == 0 else -1
            row = (i // 2) + 1
            slots[m] = self._offset(leader_pos, hdg, -row * spacing, side * row * spacing * 0.7, alt)
        return slots

    def _echelon(self, members, leader_pos, hdg, spacing, alt) -> dict[AgentId, Vector3]:
        return {
            m: self._offset(leader_pos, hdg, -(i + 1) * spacing, (i + 1) * spacing * 0.5, alt)
            for i, m in enumerate(members)
        }

    def _box(self, members, leader_pos, hdg, spacing, alt) -> dict[AgentId, Vector3]:
        offsets = [
            (-spacing, -spacing), (-spacing, spacing),
            (spacing, -spacing), (spacing, spacing),
        ]
        return {
            m: self._offset(leader_pos, hdg, offsets[i % 4][0], offsets[i % 4][1], alt * (i // 4))
            for i, m in enumerate(members)
        }

    def _swarm_dispersed(self, members, leader_pos, spacing) -> dict[AgentId, Vector3]:
        import random
        random.seed(42)
        return {
            m: Vector3(
                x=leader_pos.x + random.uniform(-spacing * 3, spacing * 3),
                y=leader_pos.y + random.uniform(-spacing * 3, spacing * 3),
                z=leader_pos.z + random.uniform(-spacing, spacing),
            )
            for m in members
        }
