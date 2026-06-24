"""Hardware node configuration — file, env, or CLI."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from hivemind.core.types import AgentId, AgentRole


class HardwareConfig(BaseModel):
    """
    Companion-computer configuration.

    Typical deployment:
      - autopilot_connection: serial or UDP to flight controller (MAVLink)
      - swarm_connection:     UDP multicast/TCP for hivemind mesh
    """

    agent_id: str | None = None
    swarm_id: str = "default"
    profile: str = "quad_recon"
    role: AgentRole = AgentRole.SCOUT

    # MAVLink to autopilot — pymavlink connection strings
    # serial:/dev/ttyUSB0:57600  udp:127.0.0.1:14550  tcp:192.168.1.10:5760
    autopilot_connection: str = "udp:127.0.0.1:14550"
    autopilot_sysid: int | None = None  # auto-detect from heartbeat if None

    # Swarm mesh datalink (separate from GCS port 14550)
    swarm_transport: str = "udp"  # udp | zenoh | memory
    swarm_udp_group: str = "239.0.0.1"
    swarm_udp_port: int = 5777
    zenoh_connect: str | None = None

    # Telemetry / command tuning
    telemetry_hz: float = 5.0
    heartbeat_hz: float = 1.0
    goto_tolerance_m: float = 15.0
    default_cruise_speed_mps: float = 10.0

    # Safety
    require_gps_lock: bool = True
    min_satellites: int = 6
    geofence_enabled: bool = False
    geofence_radius_m: float = 5000.0

    # Local frame origin — set automatically from first GPS fix if None
    origin_lat: float | None = None
    origin_lon: float | None = None

    simulate_link_effects: bool = False  # disable for real RF

    @property
    def resolved_agent_id(self) -> AgentId:
        if self.agent_id:
            return AgentId(self.agent_id)
        env_id = os.environ.get("HIVEMIND_AGENT_ID")
        if env_id:
            return AgentId(env_id)
        return AgentId.new()

    @classmethod
    def from_file(cls, path: str | Path) -> HardwareConfig:
        p = Path(path)
        data: dict[str, Any]
        if p.suffix in (".yaml", ".yml"):
            try:
                import yaml  # type: ignore
            except ImportError as e:
                raise ImportError("PyYAML required for YAML config: pip install pyyaml") from e
            data = yaml.safe_load(p.read_text())
        else:
            data = json.loads(p.read_text())
        return cls(**data)

    @classmethod
    def from_env(cls) -> HardwareConfig:
        """Load from HIVEMIND_* environment variables."""
        env_map = {
            "HIVEMIND_AGENT_ID": "agent_id",
            "HIVEMIND_SWARM_ID": "swarm_id",
            "HIVEMIND_PROFILE": "profile",
            "HIVEMIND_ROLE": "role",
            "HIVEMIND_AUTOPILOT": "autopilot_connection",
            "HIVEMIND_SWARM_TRANSPORT": "swarm_transport",
            "HIVEMIND_SWARM_UDP_GROUP": "swarm_udp_group",
            "HIVEMIND_SWARM_UDP_PORT": "swarm_udp_port",
        }
        data: dict[str, Any] = {}
        for env_key, field in env_map.items():
            val = os.environ.get(env_key)
            if val is not None:
                if field == "swarm_udp_port":
                    data[field] = int(val)
                else:
                    data[field] = val
        return cls(**data)
