"""Hardware integration — companion computer to autopilot + swarm mesh."""

from hivemind.hardware.config import HardwareConfig
from hivemind.hardware.autopilot import AutopilotLink, TelemetrySnapshot
from hivemind.hardware.agent import HardwareAgent
from hivemind.hardware.node import HardwareNode
from hivemind.hardware.frame import LocalFrame
from hivemind.hardware.gcs import GcsBridge

__all__ = [
    "HardwareConfig",
    "AutopilotLink",
    "TelemetrySnapshot",
    "HardwareAgent",
    "HardwareNode",
    "LocalFrame",
    "GcsBridge",
]
