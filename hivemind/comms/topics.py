"""Topic-based pub/sub channels for selective message routing."""

from __future__ import annotations

from hivemind.core.messages import MessageType

# hivemind/{swarm_id}/{channel}
TOPIC_PREFIX = "hivemind"

# Default topic per message type
MSG_TYPE_TOPICS: dict[MessageType, str] = {
    MessageType.HEARTBEAT: "telemetry/heartbeat",
    MessageType.STATE_UPDATE: "telemetry/state",
    MessageType.TASK_OFFER: "mission/task/offer",
    MessageType.TASK_ACCEPT: "mission/task/accept",
    MessageType.TASK_COMPLETE: "mission/task/complete",
    MessageType.TRACK_REPORT: "world/track",
    MessageType.WORLD_SYNC: "world/sync",
    MessageType.FORMATION_CMD: "tactics/formation",
    MessageType.MISSION_UPDATE: "mission/update",
    MessageType.GOSSIP: "sync/gossip",
    MessageType.COMMAND: "command/operator",
}

BROADCAST = "broadcast"
SWARM_ALL = "swarm/all"


def topic_for_message(swarm_id: str, msg_type: MessageType) -> str:
    channel = MSG_TYPE_TOPICS.get(msg_type, "misc")
    return f"{TOPIC_PREFIX}/{swarm_id}/{channel}"


def topic_matches(subscription: str, topic: str) -> bool:
    """Wildcard matching: hivemind/*/world/# style."""
    if subscription == TOPIC_PREFIX + "/#":
        return topic.startswith(TOPIC_PREFIX + "/")
    sub_parts = subscription.split("/")
    topic_parts = topic.split("/")
    for i, part in enumerate(sub_parts):
        if part == "#":
            return True
        if part == "*":
            continue
        if i >= len(topic_parts) or part != topic_parts[i]:
            return False
    return len(sub_parts) == len(topic_parts)
