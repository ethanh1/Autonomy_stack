"""Simulation engine — run the full stack without hardware."""

from __future__ import annotations

import asyncio
import logging
import time

from hivemind.cortex.coordinator import SwarmCoordinator
from hivemind.core.types import Vector3

logger = logging.getLogger(__name__)


class SimEngine:
    """Tick-based simulation wrapper around SwarmCoordinator."""

    def __init__(self, coordinator: SwarmCoordinator):
        self.coordinator = coordinator
        self.tick = 0
        self._start_time = 0.0

    async def run(self, duration_sec: float = 30.0, tick_hz: float = 10.0) -> dict:
        await self.coordinator.start()
        self._start_time = time.time()
        interval = 1.0 / tick_hz
        elapsed = 0.0

        while elapsed < duration_sec:
            self.tick += 1
            await asyncio.sleep(interval)
            elapsed = time.time() - self._start_time

            if self.tick % int(tick_hz * 5) == 0:
                status = self.coordinator.status
                logger.info(
                    "t=%.1fs | agents=%d tracks=%d threats=%d pending=%d",
                    elapsed, status["agents"], status["tracks"],
                    status["threats"], status["pending_tasks"],
                )

        await self.coordinator.stop()
        return {
            "ticks": self.tick,
            "duration_sec": elapsed,
            "final_status": self.coordinator.status,
            "messages_sent": len(self.coordinator.bus.message_log),
        }
