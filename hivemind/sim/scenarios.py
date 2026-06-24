"""Pre-built scenarios demonstrating scale from drones to fighters."""

from __future__ import annotations

from hivemind.command.mission import MissionBuilder
from hivemind.core.types import AgentRole, Track, Vector3
from hivemind.cortex.coordinator import SwarmCoordinator


def drone_recon_swarm() -> SwarmCoordinator:
    """6-quadcopter recon swarm with a single threat contact."""
    coord = SwarmCoordinator(swarm_id="recon-alpha")

    positions = [
        Vector3(x=0, y=0, z=100),
        Vector3(x=50, y=0, z=100),
        Vector3(x=0, y=50, z=100),
        Vector3(x=50, y=50, z=100),
        Vector3(x=25, y=25, z=120),
        Vector3(x=75, y=25, z=100),
    ]
    for i, pos in enumerate(positions):
        role = AgentRole.LEADER if i == 0 else AgentRole.SCOUT
        profile = "quad_recon" if i < 4 else "fpv_scout"
        coord.spawn_agent(profile, role=role, position=pos)

    mission = (
        MissionBuilder("Area Search Bravo")
        .search(Vector3(x=500, y=500, z=100))
        .patrol(Vector3(x=250, y=250, z=100))
        .build()
    )
    coord.submit_mission(mission)

    threat = Track(
        track_id="hostile-1",
        position=Vector3(x=480, y=490, z=0),
        classification="vehicle",
        confidence=0.8,
        threat_level=6,
    )
    coord.world.ingest_track(threat)

    return coord


def fighter_intercept_package() -> SwarmCoordinator:
    """4-ship autonomous fighter package responding to high-threat track."""
    coord = SwarmCoordinator(swarm_id="viper-flight")

    profiles = ["f16_autonomous", "loyal_wingman", "loyal_wingman", "f16_autonomous"]
    roles = [AgentRole.LEADER, AgentRole.STRIKE, AgentRole.SCOUT, AgentRole.STRIKE]
    positions = [
        Vector3(x=0, y=0, z=8000),
        Vector3(x=-200, y=-200, z=8000),
        Vector3(x=200, y=-200, z=8200),
        Vector3(x=0, y=-400, z=8000),
    ]

    for profile, role, pos in zip(profiles, roles, positions):
        coord.spawn_agent(profile, role=role, position=pos)

    mission = (
        MissionBuilder("CAP Station Echo")
        .phase("patrol")
        .patrol(Vector3(x=50000, y=0, z=8000))
        .phase("engage")
        .strike(Vector3(x=45000, y=5000, z=5000))
        .roe(weapons_free=True, min_threat_level=7)
        .build()
    )
    coord.submit_mission(mission)

    bogey = Track(
        track_id="bogey-1",
        position=Vector3(x=40000, y=8000, z=6000),
        velocity=Vector3(x=-250, y=0, z=0),
        classification="fixed_wing_hostile",
        confidence=0.9,
        threat_level=9,
    )
    coord.world.ingest_track(bogey)

    return coord


def mixed_swarm_strike() -> SwarmCoordinator:
    """Heterogeneous swarm: drones spot, loitering munitions strike."""
    coord = SwarmCoordinator(swarm_id="hunter-killer")

    coord.spawn_agent("quad_recon", role=AgentRole.SCOUT, position=Vector3(x=0, y=0, z=200))
    coord.spawn_agent("quad_recon", role=AgentRole.SCOUT, position=Vector3(x=100, y=0, z=200))
    coord.spawn_agent("fpv_scout", role=AgentRole.SCOUT, position=Vector3(x=50, y=50, z=150))
    coord.spawn_agent("switchblade_600", role=AgentRole.STRIKE, position=Vector3(x=200, y=0, z=100))
    coord.spawn_agent("switchblade_300", role=AgentRole.STRIKE, position=Vector3(x=200, y=100, z=100))

    target = Track(
        track_id="target-1",
        position=Vector3(x=2000, y=500, z=0),
        classification="sam_battery",
        confidence=0.85,
        threat_level=8,
    )
    coord.world.ingest_track(target)

    return coord
