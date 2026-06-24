"""Wire protocol — every node speaks the same language regardless of vehicle class."""

from __future__ import annotations

import enum
import time
from typing import Any

from pydantic import BaseModel, Field

from hivemind.core.types import AgentId, AgentState, Mission, Pose, Task, Track


class MessageType(str, enum.Enum):
    HEARTBEAT = "heartbeat"
    STATE_UPDATE = "state_update"
    TASK_OFFER = "task_offer"
    TASK_ACCEPT = "task_accept"
    TASK_COMPLETE = "task_complete"
    TRACK_REPORT = "track_report"
    WORLD_SYNC = "world_sync"
    FORMATION_CMD = "formation_cmd"
    MISSION_UPDATE = "mission_update"
    GOSSIP = "gossip"
    COMMAND = "command"


class Message(BaseModel):
    msg_id: str
    msg_type: MessageType
    sender: AgentId
    timestamp: float = Field(default_factory=time.time)
    ttl_hops: int = 8
    payload: dict[str, Any] = Field(default_factory=dict)

    @classmethod
    def heartbeat(cls, sender: AgentId, state: AgentState) -> Message:
        return cls(
            msg_id=f"hb-{time.time()}",
            msg_type=MessageType.HEARTBEAT,
            sender=sender,
            payload={"state": state.model_dump()},
        )

    @classmethod
    def track_report(cls, sender: AgentId, track: Track) -> Message:
        return cls(
            msg_id=f"tr-{track.track_id}",
            msg_type=MessageType.TRACK_REPORT,
            sender=sender,
            payload={"track": track.model_dump()},
        )

    @classmethod
    def task_offer(cls, sender: AgentId, task: Task) -> Message:
        return cls(
            msg_id=f"to-{task.task_id}",
            msg_type=MessageType.TASK_OFFER,
            sender=sender,
            payload={"task": task.model_dump()},
        )

    @classmethod
    def gossip(cls, sender: AgentId, key: str, value: dict[str, Any], version: int) -> Message:
        return cls(
            msg_id=f"g-{key}-{version}",
            msg_type=MessageType.GOSSIP,
            sender=sender,
            payload={"key": key, "value": value, "version": version},
        )


class FormationType(str, enum.Enum):
    LINE = "line"
    WEDGE = "wedge"
    ECHELON = "echelon"
    BOX = "box"
    SWARM = "swarm"  # decentralized, no fixed geometry


class FormationCommand(BaseModel):
    formation_type: FormationType
    leader: AgentId
    spacing_m: float = 50.0
    altitude_offset_m: float = 0.0
    members: list[AgentId] = Field(default_factory=list)


class OperatorCommand(BaseModel):
    """Human-in-the-loop commands."""

    command: str  # abort, hold, engage, rtb, assign_task
    target_agents: list[AgentId] | None = None
    params: dict[str, Any] = Field(default_factory=dict)
