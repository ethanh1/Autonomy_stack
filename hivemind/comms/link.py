"""Link budget model — range, latency, bandwidth, loss, jamming."""

from __future__ import annotations

import random
from dataclasses import dataclass

from hivemind.core.types import AgentState, Vector3


@dataclass
class LinkQuality:
    reachable: bool
    distance_m: float
    latency_ms: float
    loss_probability: float
    bandwidth_kbps: float


class LinkModel:
    """
    Physics-inspired comms link model.
    Different link types can be layered (UHF mesh, SATCOM, tactical datalink).
    """

    def __init__(
        self,
        jamming_level: float = 0.0,
        base_latency_ms: float = 5.0,
        base_bandwidth_kbps: float = 1000.0,
    ):
        self.jamming_level = max(0.0, min(1.0, jamming_level))
        self.base_latency_ms = base_latency_ms
        self.base_bandwidth_kbps = base_bandwidth_kbps
        self._jammed_zones: list[tuple[Vector3, float]] = []

    def add_jammed_zone(self, center: Vector3, radius_m: float) -> None:
        self._jammed_zones.append((center, radius_m))

    def assess(self, sender: AgentState, receiver: AgentState) -> LinkQuality:
        dist_m = sender.pose.position.distance_to(receiver.pose.position)
        max_range_m = sender.capabilities.comms_range_km * 1000

        if dist_m > max_range_m:
            return LinkQuality(False, dist_m, 0, 1.0, 0)

        # Latency scales with distance (speed-of-light-ish for RF)
        latency = self.base_latency_ms + (dist_m / 1000) * 3.3

        # Free-space path loss approximation → higher loss at edge of range
        range_ratio = dist_m / max_range_m if max_range_m > 0 else 1.0
        loss = 0.01 + range_ratio**2 * 0.15 + self.jamming_level * 0.4

        mid = Vector3(
            x=(sender.pose.position.x + receiver.pose.position.x) / 2,
            y=(sender.pose.position.y + receiver.pose.position.y) / 2,
            z=(sender.pose.position.z + receiver.pose.position.z) / 2,
        )
        for center, radius in self._jammed_zones:
            if mid.distance_to(center) <= radius:
                loss = min(0.95, loss + 0.5)

        # Fighters with datalink get better bandwidth
        bw = self.base_bandwidth_kbps
        if "datalink" in sender.capabilities.sensor_types:
            bw *= 10

        return LinkQuality(True, dist_m, latency, min(loss, 0.95), bw)

    def should_drop(self, quality: LinkQuality) -> bool:
        return random.random() < quality.loss_probability
