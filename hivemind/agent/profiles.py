"""Pre-built vehicle profiles — same runtime, different physics envelopes."""

from __future__ import annotations

from hivemind.core.types import (
    AgentId,
    AgentRole,
    AgentState,
    Capability,
    Pose,
    Vector3,
    VehicleClass,
)

PROFILES: dict[str, Capability] = {
    # --- Micro drones (FPV, recon) ---
    "fpv_scout": Capability(
        max_speed_mps=25,
        max_range_km=5,
        max_altitude_m=500,
        endurance_min=15,
        sensor_types=["eo", "ir"],
        comms_range_km=2,
    ),
    "quad_recon": Capability(
        max_speed_mps=20,
        max_range_km=15,
        max_altitude_m=3000,
        endurance_min=45,
        sensor_types=["eo", "ir", "lidar"],
        comms_range_km=10,
        can_relay=True,
    ),
    # --- Tactical UAS ---
    "rq7_shadow": Capability(
        max_speed_mps=60,
        max_range_km=125,
        max_altitude_m=4500,
        endurance_min=360,
        sensor_types=["eo", "ir", "sigint"],
        comms_range_km=50,
        can_relay=True,
        swarm_size_limit=8,
    ),
    "switchblade_300": Capability(
        max_speed_mps=45,
        max_range_km=10,
        max_altitude_m=1500,
        endurance_min=15,
        sensor_types=["eo"],
        weapon_types=["loitering_munition"],
        comms_range_km=15,
    ),
    # --- Loitering munitions ---
    "switchblade_600": Capability(
        max_speed_mps=70,
        max_range_km=40,
        max_altitude_m=1500,
        endurance_min=40,
        sensor_types=["eo", "ir"],
        weapon_types=["anti_armor"],
        comms_range_km=30,
    ),
    # --- Tactical aircraft ---
    "loyal_wingman": Capability(
        max_speed_mps=300,
        max_range_km=2000,
        max_altitude_m=12000,
        endurance_min=120,
        sensor_types=["eo", "ir", "esm", "radar"],
        weapon_types=["aam", "agm"],
        comms_range_km=200,
        can_relay=True,
        swarm_size_limit=4,
    ),
    # --- Fighters ---
    "f16_autonomous": Capability(
        max_speed_mps=600,
        max_range_km=550,
        max_altitude_m=15000,
        endurance_min=90,
        sensor_types=["eo", "ir", "esm", "radar", "datalink"],
        weapon_types=["aam", "agm", "jamming"],
        comms_range_km=400,
        can_relay=True,
        swarm_size_limit=8,
    ),
    "ngad_concept": Capability(
        max_speed_mps=800,
        max_range_km=1500,
        max_altitude_m=18000,
        endurance_min=120,
        sensor_types=["eo", "ir", "esm", "aesa_radar", "datalink"],
        weapon_types=["aam", "agm", "directed_energy"],
        comms_range_km=500,
        can_relay=True,
        swarm_size_limit=12,
    ),
}

VEHICLE_CLASS_MAP: dict[str, VehicleClass] = {
    "fpv_scout": VehicleClass.MICRO_DRONE,
    "quad_recon": VehicleClass.MICRO_DRONE,
    "rq7_shadow": VehicleClass.TACTICAL_UAV,
    "switchblade_300": VehicleClass.LOITERING_MUNITION,
    "switchblade_600": VehicleClass.LOITERING_MUNITION,
    "loyal_wingman": VehicleClass.TACTICAL_AIRCRAFT,
    "f16_autonomous": VehicleClass.FIGHTER,
    "ngad_concept": VehicleClass.FIGHTER,
}

DRONE_PROFILES = {k: v for k, v in PROFILES.items() if VEHICLE_CLASS_MAP[k] in (
    VehicleClass.MICRO_DRONE, VehicleClass.TACTICAL_UAV, VehicleClass.LOITERING_MUNITION
)}
FIGHTER_PROFILES = {k: v for k, v in PROFILES.items() if VEHICLE_CLASS_MAP[k] in (
    VehicleClass.TACTICAL_AIRCRAFT, VehicleClass.FIGHTER
)}


def get_profile(name: str) -> Capability:
    if name not in PROFILES:
        raise KeyError(f"Unknown profile: {name}. Available: {list(PROFILES)}")
    return PROFILES[name]


def create_agent(
    profile_name: str,
    role: AgentRole = AgentRole.SCOUT,
    position: Vector3 | None = None,
    agent_id: AgentId | None = None,
) -> AgentState:
    return AgentState(
        agent_id=agent_id or AgentId.new(),
        vehicle_class=VEHICLE_CLASS_MAP[profile_name],
        role=role,
        pose=Pose(position=position or Vector3()),
        capabilities=get_profile(profile_name),
    )
