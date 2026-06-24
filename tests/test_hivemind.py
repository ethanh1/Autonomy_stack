"""Tests for the hivemind autonomy stack."""

import pytest

from hivemind.agent.profiles import create_agent, get_profile
from hivemind.core.types import AgentRole, AgentStatus, TaskType, TaskPriority, Vector3
from hivemind.cortex.allocator import TaskAllocator
from hivemind.cortex.formation import FormationController
from hivemind.core.messages import FormationCommand, FormationType
from hivemind.world.model import WorldModel
from hivemind.core.types import Track


class TestProfiles:
    def test_create_drone(self):
        agent = create_agent("quad_recon", role=AgentRole.SCOUT)
        assert agent.capabilities.max_speed_mps == 20
        assert agent.vehicle_class.value == "micro_drone"

    def test_create_fighter(self):
        agent = create_agent("f16_autonomous", role=AgentRole.STRIKE)
        assert agent.capabilities.max_speed_mps == 600
        assert "aam" in agent.capabilities.weapon_types

    def test_unknown_profile_raises(self):
        with pytest.raises(KeyError):
            get_profile("nonexistent")


class TestTaskAllocator:
    def setup_method(self):
        self.allocator = TaskAllocator()
        self.scout = create_agent("quad_recon", position=Vector3(x=0, y=0, z=100))
        self.striker = create_agent("switchblade_600", role=AgentRole.STRIKE, position=Vector3(x=100, y=0, z=100))

    def test_strike_goes_to_armed_agent(self):
        task = self.allocator.create_task(
            TaskType.STRIKE,
            target_position=Vector3(x=500, y=0, z=0),
            priority=TaskPriority.CRITICAL,
        )
        winner = self.allocator.allocate(task, [self.scout, self.striker])
        assert winner == self.striker.agent_id

    def test_unarmed_agent_cannot_strike(self):
        scout2 = create_agent("fpv_scout", position=Vector3(x=200, y=0, z=100))
        task = self.allocator.create_task(TaskType.STRIKE, target_position=Vector3(x=500, y=0, z=0))
        winner = self.allocator.allocate(task, [self.scout, scout2])
        assert winner is None


class TestFormation:
    def test_wedge_slots(self):
        fc = FormationController()
        from hivemind.core.types import AgentId
        leader = AgentId("leader")
        members = [AgentId(f"m{i}") for i in range(4)]
        cmd = FormationCommand(
            formation_type=FormationType.WEDGE,
            leader=leader,
            spacing_m=100,
            members=[leader, *members],
        )
        slots = fc.compute_slots(cmd, Vector3(x=0, y=0, z=1000))
        assert len(slots) == 4
        for slot in slots.values():
            assert slot.z == 1000


class TestWorldModel:
    def test_track_fusion(self):
        wm = WorldModel()
        t1 = Track(track_id="a", position=Vector3(x=100, y=100, z=0), confidence=0.7)
        t2 = Track(track_id="b", position=Vector3(x=110, y=105, z=0), confidence=0.8)
        wm.ingest_track(t1)
        fused = wm.ingest_track(t2)
        assert len(wm.tracks) == 1
        assert 100 < fused.position.x < 110

    def test_threat_filtering(self):
        wm = WorldModel()
        wm.ingest_track(Track(track_id="low", position=Vector3(), threat_level=2))
        wm.ingest_track(Track(track_id="high", position=Vector3(x=100), threat_level=8))
        assert len(wm.threats(min_level=5)) == 1
