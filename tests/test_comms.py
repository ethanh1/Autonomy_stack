"""Comms layer tests — routing, links, codecs, gossip, adapters."""

import asyncio
import pytest

from hivemind.agent.profiles import create_agent
from hivemind.comms.bus import MeshBus
from hivemind.comms.codec import WireFormat, decode, encode
from hivemind.comms.gossip import GossipProtocol, GossipStore
from hivemind.comms.link import LinkModel
from hivemind.comms.adapters.mavlink import MavlinkBridge
from hivemind.comms.router import MeshRouter
from hivemind.comms.topics import topic_for_message, topic_matches
from hivemind.core.messages import Message, MessageType
from hivemind.core.types import AgentId, AgentRole, Vector3


class TestCodec:
    def test_json_roundtrip(self):
        msg = Message(msg_id="1", msg_type=MessageType.HEARTBEAT, sender=AgentId("a"))
        wire = encode(msg, WireFormat.JSON)
        restored = decode(wire, WireFormat.JSON)
        assert restored.msg_id == "1"
        assert restored.sender == "a"

    def test_binary_roundtrip(self):
        msg = Message(msg_id="2", msg_type=MessageType.GOSSIP, sender=AgentId("b"))
        wire = encode(msg, WireFormat.BINARY)
        restored = decode(wire, WireFormat.BINARY)
        assert restored.msg_type == MessageType.GOSSIP


class TestTopics:
    def test_topic_for_message(self):
        t = topic_for_message("alpha", MessageType.TRACK_REPORT)
        assert t == "hivemind/alpha/world/track"

    def test_wildcard_match(self):
        assert topic_matches("hivemind/*/world/#", "hivemind/alpha/world/track")
        assert not topic_matches("hivemind/alpha/command/#", "hivemind/alpha/world/track")


class TestLinkModel:
    def test_out_of_range(self):
        lm = LinkModel()
        a = create_agent("fpv_scout", position=Vector3(x=0, y=0, z=100))
        b = create_agent("fpv_scout", position=Vector3(x=50000, y=0, z=100))
        q = lm.assess(a, b)
        assert not q.reachable

    def test_jamming_increases_loss(self):
        lm = LinkModel(jamming_level=0.8)
        a = create_agent("quad_recon", position=Vector3(x=0, y=0, z=100))
        b = create_agent("quad_recon", position=Vector3(x=100, y=0, z=100))
        q = lm.assess(a, b)
        assert q.loss_probability > 0.3


class TestRouter:
    def test_direct_neighbors(self):
        router = MeshRouter()
        a = create_agent("quad_recon", position=Vector3(x=0, y=0, z=100))
        b = create_agent("quad_recon", position=Vector3(x=50, y=0, z=100))
        router.register(a)
        router.register(b)
        assert b.agent_id in router.neighbors(a.agent_id)

    def test_relay_extends_range(self):
        lm = LinkModel()
        router = MeshRouter(lm)
        scout = create_agent("fpv_scout", position=Vector3(x=0, y=0, z=100))
        relay = create_agent("rq7_shadow", role=AgentRole.RELAY, position=Vector3(x=8000, y=0, z=500))
        far = create_agent("fpv_scout", position=Vector3(x=16000, y=0, z=100))
        for s in (scout, relay, far):
            router.register(s)
        # scout can't reach far directly
        assert far.agent_id not in router.neighbors(scout.agent_id)
        # but path exists via relay
        path = router.shortest_path(scout.agent_id, far.agent_id)
        assert path is not None
        assert relay.agent_id in path


class TestMeshBus:
    @pytest.mark.asyncio
    async def test_publish_delivers_to_subscriber(self):
        InMemoryTransport = __import__(
            "hivemind.comms.adapters.memory", fromlist=["InMemoryTransport"]
        ).InMemoryTransport
        InMemoryTransport.reset()

        bus = MeshBus(swarm_id="test")
        await bus.start()
        a = create_agent("quad_recon", position=Vector3(x=0, y=0, z=100))
        b = create_agent("quad_recon", position=Vector3(x=50, y=0, z=100))
        bus.register_agent(a)
        bus.register_agent(b)

        received = []

        async def handler(msg):
            received.append(msg)

        bus.subscribe(b.agent_id, handler)
        await bus.publish(Message.heartbeat(a.agent_id, a))
        await asyncio.sleep(0.05)
        assert len(received) == 1

    @pytest.mark.asyncio
    async def test_coordinator_receives_without_position(self):
        from hivemind.comms.adapters.memory import InMemoryTransport
        InMemoryTransport.reset()

        bus = MeshBus(swarm_id="test")
        await bus.start()
        agent = create_agent("quad_recon")
        bus.register_agent(agent)

        received = []
        coord_id = AgentId("coord-test")

        async def handler(msg):
            received.append(msg)

        bus.subscribe(coord_id, handler)
        await bus.publish(Message.heartbeat(agent.agent_id, agent))
        await asyncio.sleep(0.05)
        assert len(received) == 1

    @pytest.mark.asyncio
    async def test_dedup(self):
        from hivemind.comms.adapters.memory import InMemoryTransport
        InMemoryTransport.reset()

        bus = MeshBus(swarm_id="test")
        await bus.start()
        a = create_agent("quad_recon")
        b = create_agent("quad_recon", position=Vector3(x=10, y=0, z=100))
        bus.register_agent(a)
        bus.register_agent(b)

        count = []

        async def handler(msg):
            count.append(1)

        bus.subscribe(b.agent_id, handler)
        msg = Message.heartbeat(a.agent_id, a)
        await bus.publish(msg)
        await bus.publish(msg)
        await asyncio.sleep(0.05)
        assert len(count) == 1


class TestMavlinkBridge:
    def test_pack_unpack(self):
        bridge = MavlinkBridge(system_id=1, component_id=1)
        msg = Message(msg_id="m1", msg_type=MessageType.COMMAND, sender=AgentId("x"))
        frame = bridge.pack(msg)
        restored = bridge.unpack(frame)
        assert restored is not None
        assert restored.msg_id == "m1"


class TestGossipProtocol:
    @pytest.mark.asyncio
    async def test_gossip_merge(self):
        store_a = GossipStore(AgentId("a"))
        store_b = GossipStore(AgentId("b"))

        msg = store_a.put("mission", {"name": "alpha"})
        assert store_b.merge(msg)
        assert store_b.get("mission")["name"] == "alpha"

        msg2 = store_a.put("mission", {"name": "bravo"})
        assert store_b.merge(msg2)
        assert store_b.get("mission")["name"] == "bravo"

        assert not store_b.merge(msg)  # stale version rejected
