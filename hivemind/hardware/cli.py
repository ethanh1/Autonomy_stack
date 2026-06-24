#!/usr/bin/env python3
"""
Run a hivemind node on real hardware (companion computer).

Usage:
  # From config file
  python -m hivemind.hardware.cli node --config config/hardware.example.yaml

  # From environment
  set HIVEMIND_AUTOPILOT=udp:127.0.0.1:14550
  set HIVEMIND_PROFILE=quad_recon
  python -m hivemind.hardware.cli node

  # GCS bridge on operator laptop
  python -m hivemind.hardware.cli gcs --swarm alpha
"""

from __future__ import annotations

import argparse
import asyncio
import logging
import sys


def main():
    parser = argparse.ArgumentParser(prog="hivemind", description="Hivemind hardware CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    node_p = sub.add_parser("node", help="Run companion-computer agent node")
    node_p.add_argument("--config", "-c", help="Path to hardware YAML/JSON config")
    node_p.add_argument("--autopilot", help="MAVLink connection string")
    node_p.add_argument("--profile", default="quad_recon")
    node_p.add_argument("--swarm", default="default")
    node_p.add_argument("--role", default="scout")
    node_p.add_argument("-v", "--verbose", action="store_true")

    gcs_p = sub.add_parser("gcs", help="Run GCS bridge on operator laptop")
    gcs_p.add_argument("--swarm", default="default")
    gcs_p.add_argument("--group", default="239.0.0.1")
    gcs_p.add_argument("--port", type=int, default=5777)
    gcs_p.add_argument("-v", "--verbose", action="store_true")

    args = parser.parse_args()
    level = logging.DEBUG if args.verbose else logging.INFO
    logging.basicConfig(level=level, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")

    if args.command == "node":
        asyncio.run(_run_node(args))
    elif args.command == "gcs":
        asyncio.run(_run_gcs(args))


async def _run_node(args):
    from hivemind.hardware.config import HardwareConfig
    from hivemind.hardware.node import HardwareNode

    if args.config:
        config = HardwareConfig.from_file(args.config)
    else:
        config = HardwareConfig.from_env()
        if args.autopilot:
            config.autopilot_connection = args.autopilot
        config.profile = args.profile
        config.swarm_id = args.swarm
        config.role = args.role

    node = HardwareNode(config)
    try:
        await node.run()
    except KeyboardInterrupt:
        await node.shutdown()


async def _run_gcs(args):
    from hivemind.hardware.gcs import GcsBridge

    gcs = GcsBridge(swarm_id=args.swarm, udp_group=args.group, udp_port=args.port)
    await gcs.start()
    print(f"GCS bridge active — swarm={args.swarm} udp={args.group}:{args.port}")
    print("Press Ctrl+C to stop")
    try:
        while True:
            s = gcs.status()
            print(f"\rAgents: {s['agents']}  Tracks: {s['tracks']}  Threats: {s['threats']}  ", end="")
            await asyncio.sleep(2.0)
    except KeyboardInterrupt:
        await gcs.stop()
        print()


if __name__ == "__main__":
    main()
