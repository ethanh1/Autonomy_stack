#!/usr/bin/env python3
"""Comms layer demo — link model, relay routing, MAVLink framing, bridged buses."""

import asyncio
import logging

from hivemind.agent.profiles import create_agent
from hivemind.comms.adapters.mavlink import MavlinkBridge
from hivemind.comms.adapters.memory import InMemoryTransport
from hivemind.comms.bus import MeshBus
from hivemind.comms.link import LinkModel
from hivemind.comms.router import MeshRouter
from hivemind.core.messages import Message, MessageType
from hivemind.core.types import AgentId, AgentRole, Vector3

logging.basicConfig(level=logging.INFO, format="%(message)s")
logger = logging.getLogger(__name__)


async def demo_relay_routing():
    print("\n=== RELAY ROUTING ===")
    router = MeshRouter(LinkModel())
    scout = create_agent("fpv_scout", position=Vector3(x=0, y=0, z=100))
    relay = create_agent("rq7_shadow", role=AgentRole.RELAY, position=Vector3(x=8000, y=0, z=500))
    far_scout = create_agent("fpv_scout", position=Vector3(x=16000, y=0, z=100))
    for s in (scout, relay, far_scout):
        router.register(s)

    path = router.shortest_path(scout.agent_id, far_scout.agent_id)
    print(f"  Scout → Relay → Far scout path: {' → '.join(path)}")
    print(f"  Direct neighbors of scout: {len(router.neighbors(scout.agent_id))}")
    print(f"  Direct neighbors of relay: {len(router.neighbors(relay.agent_id))}")


async def demo_jamming():
    print("\n=== JAMMING ZONE ===")
    lm = LinkModel(jamming_level=0.2)
    lm.add_jammed_zone(Vector3(x=500, y=500, z=0), radius_m=300)
    a = create_agent("quad_recon", position=Vector3(x=400, y=400, z=100))
    b = create_agent("quad_recon", position=Vector3(x=600, y=600, z=100))
    q = lm.assess(a, b)
    print(f"  Link through jam zone: loss={q.loss_probability:.0%}, latency={q.latency_ms:.1f}ms")


def demo_mavlink():
    print("\n=== MAVLINK FRAMING ===")
    bridge = MavlinkBridge(system_id=42, component_id=1)
    msg = Message(
        msg_id="demo-1",
        msg_type=MessageType.TRACK_REPORT,
        sender=AgentId("scout-1"),
        payload={"track": {"track_id": "t1", "classification": "vehicle"}},
    )
    frame = bridge.pack(msg)
    restored = bridge.unpack(frame)
    print(f"  Frame size: {len(frame)} bytes")
    print(f"  Roundtrip OK: {restored.msg_id == msg.msg_id}")


async def demo_bridged_buses():
    print("\n=== BRIDGED BUSES (swarm ↔ GCS) ===")
    InMemoryTransport.reset()
    transport = InMemoryTransport(domain="ops")

    swarm_bus = MeshBus(swarm_id="alpha", transport=transport, bridged=True)
    gcs_bus = MeshBus(swarm_id="alpha", transport=transport, bridged=True)
    await swarm_bus.start()
    await gcs_bus.start()

    agent = create_agent("quad_recon", position=Vector3(x=0, y=0, z=100))
    swarm_bus.register_agent(agent)

    gcs_received = []

    async def gcs_handler(msg):
        gcs_received.append(msg)

    gcs_bus.subscribe(AgentId("gcs"), gcs_handler)

    await swarm_bus.bridge_send(Message.heartbeat(agent.agent_id, agent))
    await asyncio.sleep(0.1)
    print(f"  GCS received {len(gcs_received)} heartbeat(s) via bridge")


async def main():
    print("=" * 50)
    print("  HIVEMIND COMMS LAYER")
    print("=" * 50)
    await demo_relay_routing()
    await demo_jamming()
    demo_mavlink()
    await demo_bridged_buses()
    print("\n" + "=" * 50)


if __name__ == "__main__":
    asyncio.run(main())
