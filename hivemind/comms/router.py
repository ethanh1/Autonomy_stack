"""Multi-hop mesh router — direct links and relay paths."""

from __future__ import annotations

from collections import deque

from hivemind.comms.link import LinkModel
from hivemind.core.messages import Message
from hivemind.core.types import AgentId, AgentState


class MeshRouter:
    """
    Routes messages across the mesh using BFS over link-quality graph.
    Relay-capable agents extend the graph beyond direct radio range.
    """

    def __init__(self, link_model: LinkModel | None = None):
        self.link_model = link_model or LinkModel()
        self._agents: dict[AgentId, AgentState] = {}

    def register(self, state: AgentState) -> None:
        self._agents[state.agent_id] = state

    def update(self, state: AgentState) -> None:
        self._agents[state.agent_id] = state

    def neighbors(self, agent_id: AgentId) -> list[AgentId]:
        """Direct radio neighbors."""
        sender = self._agents.get(agent_id)
        if not sender:
            return []
        result = []
        for rid, receiver in self._agents.items():
            if rid == agent_id:
                continue
            q = self.link_model.assess(sender, receiver)
            if q.reachable:
                result.append(rid)
        return result

    def route(
        self,
        msg: Message,
        origin: AgentId,
        exclude: set[AgentId] | None = None,
    ) -> list[tuple[AgentId, list[AgentId]]]:
        """
        Return list of (next_hop, full_path) for all reachable subscribers.
        Uses BFS with hop limit = msg.ttl_hops.
        """
        if msg.ttl_hops <= 0:
            return []

        exclude = exclude or set()
        exclude.add(origin)

        results: list[tuple[AgentId, list[AgentId]]] = []
        # BFS from origin
        queue: deque[tuple[AgentId, list[AgentId], int]] = deque()
        visited: set[AgentId] = {origin}

        for n in self.neighbors(origin):
            if n not in visited:
                queue.append((n, [origin, n], 1))

        while queue:
            node, path, hops = queue.popleft()
            if node in exclude:
                continue
            visited.add(node)

            # Deliver to this node (unless it's just a relay hop)
            results.append((node, path))

            if hops >= msg.ttl_hops:
                continue

            node_state = self._agents.get(node)
            if not node_state or not node_state.capabilities.can_relay:
                continue

            for n in self.neighbors(node):
                if n not in visited:
                    queue.append((n, path + [n], hops + 1))

        return results

    def agents_in_range(self, agent_id: AgentId) -> list[AgentId]:
        return self.neighbors(agent_id)

    def shortest_path(self, src: AgentId, dst: AgentId, max_hops: int = 8) -> list[AgentId] | None:
        if src == dst:
            return [src]
        queue: deque[tuple[AgentId, list[AgentId]]] = deque([(src, [src])])
        visited = {src}
        while queue:
            node, path = queue.popleft()
            if len(path) > max_hops:
                continue
            for n in self.neighbors(node):
                if n == dst:
                    return path + [n]
                if n not in visited:
                    visited.add(n)
                    queue.append((n, path + [n]))
        return None
