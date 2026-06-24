#!/usr/bin/env python3
"""Run hivemind scenarios — drones to fighters."""

import argparse
import asyncio
import logging
import sys

from hivemind.sim.engine import SimEngine
from hivemind.sim.scenarios import (
    drone_recon_swarm,
    fighter_intercept_package,
    mixed_swarm_strike,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)

SCENARIOS = {
    "drones": drone_recon_swarm,
    "fighters": fighter_intercept_package,
    "mixed": mixed_swarm_strike,
}


async def main():
    parser = argparse.ArgumentParser(description="Hivemind autonomy simulation")
    parser.add_argument(
        "scenario",
        choices=SCENARIOS.keys(),
        nargs="?",
        default="drones",
        help="Scenario to run",
    )
    parser.add_argument("--duration", type=float, default=15.0, help="Sim duration (seconds)")
    parser.add_argument("--hz", type=float, default=10.0, help="Tick rate")
    args = parser.parse_args()

    print(f"\n{'='*60}")
    print(f"  HIVEMIND AUTONOMY STACK — scenario: {args.scenario}")
    print(f"{'='*60}\n")

    coord = SCENARIOS[args.scenario]()
    engine = SimEngine(coord)
    result = await engine.run(duration_sec=args.duration, tick_hz=args.hz)

    print(f"\n{'='*60}")
    print("  SIMULATION COMPLETE")
    print(f"{'='*60}")
    print(f"  Ticks:      {result['ticks']}")
    print(f"  Duration:   {result['duration_sec']:.1f}s")
    print(f"  Messages:   {result['messages_sent']}")
    status = result["final_status"]
    print(f"  Agents:     {status['agents']}")
    print(f"  Tracks:     {status['tracks']}")
    print(f"  Threats:    {status['threats']}")
    print(f"  Pending:    {status['pending_tasks']}")
    print(f"{'='*60}\n")


if __name__ == "__main__":
    asyncio.run(main())
