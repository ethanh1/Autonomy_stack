"""Decentralized mesh message bus with transport adapters and multi-hop routing."""

from __future__ import annotations

import asyncio
import logging
import time
from typing import Awaitable, Callable

from hivemind.comms.adapters.memory import InMemoryTransport
from hivemind.comms.link import LinkModel
from hivemind.comms.router import MeshRouter
from hivemind.comms.topics import topic_for_message
from hivemind.comms.transport import Envelope, Transport
from hivemind.core.messages import Message, MessageType
from hivemind.core.types import AgentId, AgentState

logger = logging.getLogger(__name__)

MessageHandler = Callable[[Message], Awaitable[None]]


class MeshBus:
    """
    Hivemind comms hub. Agents publish messages; the bus handles:
    - Topic routing
    - Link-quality gating (range, jamming, packet loss)
    - Multi-hop relay via can_relay agents
    - Pluggable transports (memory, UDP, MAVLink, Zenoh)
    """

    def __init__(
        self,
        swarm_id: str = "default",
        transport: Transport | None = None,
        link_model: LinkModel | None = None,
        simulate_link_effects: bool = True,
        bridged: bool = False,
    ):
        self.swarm_id = swarm_id
        self.link_model = link_model or LinkModel()
        self.router = MeshRouter(self.link_model)
        self._transport = transport or InMemoryTransport()
        self._simulate_link_effects = simulate_link_effects
        self._bridged = bridged
        self._subscribers: dict[AgentId, MessageHandler] = {}
        self._topic_subscribers: dict[str, list[MessageHandler]] = {}
        self._agent_states: dict[AgentId, AgentState] = {}
        self._message_log: list[Message] = []
        self._seen_ids: dict[str, float] = {}
        self._dedup_ttl = 30.0
        self._started = False
        self._local_agent_id: AgentId | None = None

        self._transport.set_receive_handler(self._on_envelope)

    async def start(self) -> None:
        if not self._started:
            await self._transport.start()
            self._started = True

    async def stop(self) -> None:
        if self._started:
            await self._transport.stop()
            self._started = False

    def set_local_agent(self, agent_id: AgentId) -> None:
        """Identify this bus instance with a specific agent (for multi-process nodes)."""
        self._local_agent_id = agent_id

    def register_agent(self, state: AgentState) -> None:
        self._agent_states[state.agent_id] = state
        self.router.register(state)

    def update_agent_state(self, state: AgentState) -> None:
        self._agent_states[state.agent_id] = state
        self.router.update(state)

    def subscribe(self, agent_id: AgentId, handler: MessageHandler) -> None:
        self._subscribers[agent_id] = handler

    def unsubscribe(self, agent_id: AgentId) -> None:
        self._subscribers.pop(agent_id, None)

    def subscribe_topic(self, topic: str, handler: MessageHandler) -> None:
        self._topic_subscribers.setdefault(topic, []).append(handler)

    async def publish(self, msg: Message, priority: int = 0) -> None:
        if not self._started:
            await self.start()

        self._message_log.append(msg)
        if msg.msg_type == MessageType.HEARTBEAT:
            state = AgentState(**msg.payload["state"])
            self._agent_states[msg.sender] = state
            self.router.update(state)

        topic = topic_for_message(self.swarm_id, msg.msg_type)
        envelope = Envelope(topic=topic, message=msg, priority=priority)
        await self._deliver_local(envelope)
        if self._bridged:
            await self._transport.send(envelope)

    async def bridge_send(self, msg: Message, priority: int = 0) -> None:
        """Push a message onto the external transport (GCS, other processes)."""
        if not self._started:
            await self.start()
        topic = topic_for_message(self.swarm_id, msg.msg_type)
        await self._transport.send(Envelope(topic=topic, message=msg, priority=priority))

    async def _on_envelope(self, envelope: Envelope) -> None:
        """Inbound from external transport — deliver to local subscribers only."""
        if self._bridged:
            await self._deliver_local(envelope)

    async def _deliver_local(self, envelope: Envelope) -> None:
        msg = envelope.message

        if self._is_duplicate(msg):
            return

        sender = self._agent_states.get(msg.sender)
        routes = self.router.route(msg, msg.sender)

        delivered_agents: set[AgentId] = set()
        for next_hop, path in routes:
            if next_hop in delivered_agents:
                continue

            receiver = self._agent_states.get(next_hop)
            if sender and receiver and self._simulate_link_effects:
                quality = self.link_model.assess(sender, receiver)
                if not quality.reachable or self.link_model.should_drop(quality):
                    continue
                if quality.latency_ms > 0:
                    await asyncio.sleep(quality.latency_ms / 1000)

            handler = self._subscribers.get(next_hop)
            if handler:
                delivered_agents.add(next_hop)
                relay_msg = msg
                if len(path) > 2 and msg.ttl_hops > 0:
                    relay_msg = msg.model_copy(update={"ttl_hops": msg.ttl_hops - 1})
                await handler(relay_msg)

        # Infrastructure nodes (coordinator, GCS) without physical state always receive
        for agent_id, handler in self._subscribers.items():
            if agent_id not in delivered_agents and agent_id not in self._agent_states:
                delivered_agents.add(agent_id)
                await handler(msg)
        for topic, handlers in self._topic_subscribers.items():
            if envelope.topic.endswith(topic.split("/")[-1]):
                for handler in handlers:
                    await handler(msg)

        # Relay re-broadcast: if we're a relay node and message transited us
        if (
            self._local_agent_id
            and msg.ttl_hops > 0
            and len(envelope.hop_path) > 0
            and self._local_agent_id not in envelope.hop_path
        ):
            local = self._agent_states.get(self._local_agent_id)
            if local and local.capabilities.can_relay:
                relay = envelope.model_copy(
                    update={
                        "hop_path": envelope.hop_path + [self._local_agent_id],
                        "message": msg.model_copy(update={"ttl_hops": msg.ttl_hops - 1}),
                    }
                )
                await self._transport.send(relay)

    def _is_duplicate(self, msg: Message) -> bool:
        now = time.time()
        self._seen_ids = {k: v for k, v in self._seen_ids.items() if now - v < self._dedup_ttl}
        if msg.msg_id in self._seen_ids:
            return True
        self._seen_ids[msg.msg_id] = now
        return False

    @property
    def message_log(self) -> list[Message]:
        return list(self._message_log)

    @property
    def transport(self) -> Transport:
        return self._transport

    def agents_in_range(self, agent_id: AgentId) -> list[AgentId]:
        return self.router.agents_in_range(agent_id)

    def path_to(self, src: AgentId, dst: AgentId) -> list[AgentId] | None:
        return self.router.shortest_path(src, dst)
