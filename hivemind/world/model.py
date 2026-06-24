"""Shared situational awareness — the hive's collective picture."""

from __future__ import annotations

import time
import uuid

from hivemind.core.types import AgentId, AgentState, Track, Vector3


class WorldModel:
    """
    Fused battlespace picture. Each agent contributes tracks;
    the model deduplicates and scores threat levels.
    """

    def __init__(self):
        self._tracks: dict[str, Track] = {}
        self._agents: dict[AgentId, AgentState] = {}
        self._no_fly_zones: list[tuple[Vector3, float]] = []

    def update_agent(self, state: AgentState) -> None:
        self._agents[state.agent_id] = state

    def ingest_track(self, track: Track) -> Track:
        """Fuse or create track. Proximity-based association."""
        for existing in self._tracks.values():
            if existing.position.distance_to(track.position) < 100:
                return self._fuse(existing, track)
        track.track_id = track.track_id or str(uuid.uuid4())[:8]
        self._tracks[track.track_id] = track
        return track

    def _fuse(self, existing: Track, incoming: Track) -> Track:
        w_new = incoming.confidence
        w_old = existing.confidence
        total = w_old + w_new
        if total == 0:
            total = 1
        existing.position = Vector3(
            x=(existing.position.x * w_old + incoming.position.x * w_new) / total,
            y=(existing.position.y * w_old + incoming.position.y * w_new) / total,
            z=(existing.position.z * w_old + incoming.position.z * w_new) / total,
        )
        existing.confidence = min(1.0, (w_old + w_new) / 2)
        existing.threat_level = max(existing.threat_level, incoming.threat_level)
        existing.last_seen = time.time()
        if incoming.reported_by:
            existing.reported_by = list(set(existing.reported_by + incoming.reported_by))
        return existing

    def get_track(self, track_id: str) -> Track | None:
        return self._tracks.get(track_id)

    @property
    def tracks(self) -> list[Track]:
        return list(self._tracks.values())

    @property
    def agents(self) -> list[AgentState]:
        return list(self._agents.values())

    def threats(self, min_level: int = 5) -> list[Track]:
        return [t for t in self._tracks.values() if t.threat_level >= min_level]

    def add_no_fly_zone(self, center: Vector3, radius_m: float) -> None:
        self._no_fly_zones.append((center, radius_m))

    def is_in_no_fly_zone(self, position: Vector3) -> bool:
        for center, radius in self._no_fly_zones:
            if position.distance_to(center) <= radius:
                return True
        return False

    def nearest_threat_to(self, position: Vector3) -> Track | None:
        threats = self.threats(min_level=1)
        if not threats:
            return None
        return min(threats, key=lambda t: position.distance_to(t.position))
