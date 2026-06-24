# Hivemind

Scale-invariant distributed autonomy stack — same coordination primitives from micro-drones to autonomous fighters.

## Architecture

```
┌─────────────────────────────────────────────────────────┐
│                    OPERATOR / GCS                       │
│              MissionBuilder · ROE · Override             │
├─────────────────────────────────────────────────────────┤
│                      CORTEX (Brain)                      │
│   SwarmCoordinator · TaskAllocator · FormationController │
├──────────────┬──────────────────┬───────────────────────┤
│  WORLD MODEL │   COMMS MESH     │    AGENT RUNTIME      │
│  Track fusion│   Gossip · Bus   │  BaseAgent · Profiles │
│  Threat eval │   Range routing  │  Drone → Fighter      │
├──────────────┴──────────────────┴───────────────────────┤
│                   SIMULATION ENGINE                      │
│            Scenarios · Tick loop · Metrics               │
└─────────────────────────────────────────────────────────┘
```

## Quick Start

```bash
pip install -e ".[dev]"

# Run a 6-drone recon swarm
python examples/run_sim.py drones

# Run a 4-ship fighter intercept package
python examples/run_sim.py fighters

# Heterogeneous hunter-killer (drones spot, munitions strike)
python examples/run_sim.py mixed

pytest
```

## Vehicle Profiles

| Profile | Class | Speed | Range | Weapons |
|---------|-------|-------|-------|---------|
| `fpv_scout` | Micro drone | 25 m/s | 5 km | — |
| `quad_recon` | Micro drone | 20 m/s | 15 km | — |
| `switchblade_600` | Loitering munition | 70 m/s | 40 km | anti_armor |
| `loyal_wingman` | Tactical aircraft | 300 m/s | 2000 km | aam, agm |
| `f16_autonomous` | Fighter | 600 m/s | 550 km | aam, agm, jamming |
| `ngad_concept` | Fighter | 800 m/s | 1500 km | aam, agm, directed_energy |

## Core Concepts

**Capability-based allocation** — Tasks are auctioned to the fittest agent by speed, range, sensors, and weapons. A strike task won't go to an unarmed scout.

**Gossip consistency** — Mission state propagates via versioned gossip. No central server required; any node can lead.

**Scale-invariant mesh** — Comms routing respects per-platform `comms_range_km`. Fighters relay for drones; the same bus API swaps for MAVLink, DDS, or tactical datalink in production.

**Emergent engagement** — High-threat tracks (level ≥ 7) auto-generate intercept/strike tasks.

## Comms Layer

```
Agent → MeshBus → Router (multi-hop) → LinkModel (range/jam/loss)
              ↓
         Transport adapters
    memory · UDP multicast · MAVLink · Zenoh
```

```bash
python examples/comms_demo.py
```

### Transports

| Adapter | Use case |
|---------|----------|
| `InMemoryTransport` | Simulation, unit tests |
| `UdpMulticastTransport` | LAN mesh testing (`239.0.0.1:5777`) |
| `MavlinkBridge` | PX4/ArduPilot — standalone framing or `pymavlink` |
| `ZenohTransport` | Pub/sub datalink — in-process or `eclipse-zenoh` |

### Bridging swarm ↔ GCS

```python
transport = InMemoryTransport()
swarm_bus = MeshBus(swarm_id="alpha", transport=transport, bridged=True)
gcs_bus = MeshBus(swarm_id="alpha", transport=transport, bridged=True)
await swarm_bus.bridge_send(msg)  # crosses to GCS process
```

Install optional comms deps: `pip install -e ".[comms]"`

## Real Hardware

```
┌──────────────┐  MAVLink serial/UDP   ┌──────────────┐
│  Companion   │◄───────────────────►│  Flight Ctrl │
│  Computer    │   57600 / 14550     │  PX4/ArduPilot│
│  (Hivemind)  │                     └──────────────┘
└──────┬───────┘
       │ UDP multicast 239.0.0.1:5777 (swarm mesh)
┌──────▼───────┐
│  GCS Laptop  │
└──────────────┘
```

```bash
pip install -e ".[hardware]"

# 1. Copy and edit config
cp config/hardware.example.yaml my-drone.yaml

# 2. On companion computer (Pi / Jetson)
hivemind node --config my-drone.yaml

# 3. On operator laptop (same WiFi / mesh radio)
hivemind gcs --swarm alpha
```

### Connection strings

| Link | String | When |
|------|--------|------|
| USB telemetry radio | `serial:/dev/ttyUSB0:57600` | SiK radio, FTDI |
| Autopilot UDP (SITL) | `udp:127.0.0.1:14550` | Simulator / MAVProxy |
| Listen for FC UDP | `udpin:0.0.0.0:14550` | FC broadcasts to companion |
| Ethernet FC | `tcp:192.168.1.10:5760` | Pixhawk Cube Ethernet |

### SITL test (no airframe)

```bash
# Terminal 1 — ArduPilot SITL
sim_vehicle.py -v ArduCopter --console --map

# Terminal 2 — hivemind node
hivemind node --autopilot udp:127.0.0.1:14550 --profile quad_recon --swarm test

# Terminal 3 — GCS bridge
hivemind gcs --swarm test
```

Swarm mesh uses **port 5777** (hivemind) — separate from MAVLink GCS **port 14550**.

## Project Structure

```
hivemind/
├── core/       # Types, wire protocol
├── agent/      # Per-node runtime + vehicle profiles
├── comms/      # Mesh bus, router, link model, transports, gossip
│   └── adapters/   # memory, UDP, MAVLink, Zenoh
├── hardware/   # Autopilot link, companion node, GCS bridge
├── world/      # Shared battlespace model
├── cortex/     # Swarm brain (allocate, formate, coordinate)
├── command/    # Mission DSL for operators
└── sim/        # Simulation engine + scenarios
```

## Roadmap

- [x] Transport adapters (memory, UDP, MAVLink, Zenoh)
- [x] Multi-hop relay routing
- [x] Link budget model (range, jamming, packet loss)
- [ ] Physics sim integration (JSBSim, Gazebo)
- [ ] Consensus leader election
- [ ] Path planning (RRT*, A*)
- [ ] EW / jamming modeling
- [x] Hardware-in-the-loop bridge (MAVLink + companion node + GCS)
- [ ] Web-based operator dashboard
