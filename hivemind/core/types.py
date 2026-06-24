"""Fundamental types shared across the entire stack."""

from __future__ import annotations

import enum
import time
import uuid
from typing import Any

from pydantic import BaseModel, Field


class AgentId(str):
    """Opaque agent identifier."""

    @classmethod
    def new(cls) -> AgentId:
        return cls(str(uuid.uuid4())[:8])


class VehicleClass(str, enum.Enum):
    MICRO_DRONE = "micro_drone"       # <1kg, short range
    TACTICAL_UAV = "tactical_uav"     # Group 1-3 UAS
    LOITERING_MUNITION = "loitering_munition"
    TACTICAL_AIRCRAFT = "tactical_aircraft"
    FIGHTER = "fighter"
    CUSTOM = "custom"


class AgentRole(str, enum.Enum):
    SCOUT = "scout"
    STRIKE = "strike"
    EW = "ew"                         # electronic warfare
    RELAY = "relay"
    LEADER = "leader"
    SUPPORT = "support"


class AgentStatus(str, enum.Enum):
    IDLE = "idle"
    EN_ROUTE = "en_route"
    ON_TASK = "on_task"
    RTB = "rtb"
    DEGRADED = "degraded"
    LOST = "lost"


class TaskType(str, enum.Enum):
    PATROL = "patrol"
    SEARCH = "search"
    TRACK = "track"
    INTERCEPT = "intercept"
    STRIKE = "strike"
    RELAY = "relay"
    FORMATION = "formation"
    ESCORT = "escort"


class TaskPriority(int, enum.Enum):
    ROUTINE = 1
    ELEVATED = 5
    URGENT = 8
    CRITICAL = 10


class Vector3(BaseModel):
    x: float = 0.0
    y: float = 0.0
    z: float = 0.0

    def distance_to(self, other: Vector3) -> float:
        import math
        return math.sqrt(
            (self.x - other.x) ** 2
            + (self.y - other.y) ** 2
            + (self.z - other.z) ** 2
        )


class GeoPoint(BaseModel):
  lat: float
  lon: float
  alt_m: float = 0.0


class Pose(BaseModel):
    position: Vector3
    heading_deg: float = 0.0
    velocity_mps: Vector3 = Field(default_factory=Vector3)


class Capability(BaseModel):
    """What an agent can do — drives task allocation."""

    max_speed_mps: float
    max_range_km: float
    max_altitude_m: float
    endurance_min: float
    sensor_types: list[str] = Field(default_factory=list)
    weapon_types: list[str] = Field(default_factory=list)
    comms_range_km: float = 10.0
    can_relay: bool = False
    swarm_size_limit: int = 1  # how many subordinates this node can coordinate


class AgentState(BaseModel):
    agent_id: AgentId
    vehicle_class: VehicleClass
    role: AgentRole = AgentRole.SCOUT
    status: AgentStatus = AgentStatus.IDLE
    pose: Pose = Field(default_factory=lambda: Pose(position=Vector3()))
    capabilities: Capability
    battery_pct: float = 100.0
    last_heartbeat: float = Field(default_factory=time.time)
    assigned_task_id: str | None = None
    swarm_id: str | None = None


class Track(BaseModel):
    """Fused contact in the shared world model."""

    track_id: str
    position: Vector3
    velocity: Vector3 = Field(default_factory=Vector3)
    classification: str = "unknown"
    confidence: float = 0.5
    threat_level: int = 0  # 0-10
    last_seen: float = Field(default_factory=time.time)
    reported_by: list[AgentId] = Field(default_factory=list)


class Task(BaseModel):
    task_id: str
    task_type: TaskType
    priority: TaskPriority = TaskPriority.ROUTINE
    target_position: Vector3 | None = None
    target_track_id: str | None = None
    assigned_to: AgentId | None = None
    params: dict[str, Any] = Field(default_factory=dict)
    created_at: float = Field(default_factory=time.time)
    deadline: float | None = None


class MissionPhase(BaseModel):
    name: str
    tasks: list[Task] = Field(default_factory=list)
    roe: dict[str, Any] = Field(default_factory=dict)


class Mission(BaseModel):
    mission_id: str
    name: str
    phases: list[MissionPhase] = Field(default_factory=list)
    active_phase: int = 0
    swarm_id: str = "default"
