"""
GitHistoryGraph — the version-control history DAG.

This is intentionally *separate* from the code-evolution graph
(architecture.md §12).  It answers:

    "What happened in version control?"

not:

    "What happened to the codebase?"

Nodes   — Snapshot objects (keyed by snapshot id).
Edges   — parent → child (directed forward in time).

The graph supports:
    - multiple branches (parallel nodes)
    - merge commits (nodes with multiple parents)
    - rebased/rewritten histories (just add snapshots as needed)
"""

from __future__ import annotations

from typing import Dict, Iterator, List, Optional

import networkx as nx

from temporal_codebase.models.snapshot import Snapshot


class GitHistoryGraph:
    """DAG of Snapshots representing VCS history."""

    def __init__(self) -> None:
        self._graph: nx.DiGraph = nx.DiGraph()
        self._snapshots: Dict[str, Snapshot] = {}

    # ------------------------------------------------------------------
    # Mutation
    # ------------------------------------------------------------------

    def add_snapshot(self, snapshot: Snapshot) -> None:
        """
        Register *snapshot* in the history graph.

        Parent edges are created automatically from ``snapshot.parent_ids``.
        Parents must already be present in the graph (or the edge is deferred
        until the parent is added).
        """
        self._snapshots[snapshot.id] = snapshot
        self._graph.add_node(snapshot.id, snapshot=snapshot)

        for parent_id in snapshot.parent_ids:
            # Add the parent node placeholder if it doesn't exist yet.
            if parent_id not in self._graph:
                self._graph.add_node(parent_id)
            self._graph.add_edge(parent_id, snapshot.id)

    # ------------------------------------------------------------------
    # Queries
    # ------------------------------------------------------------------

    def get_snapshot(self, snapshot_id: str) -> Optional[Snapshot]:
        data = self._graph.nodes.get(snapshot_id)
        return data.get("snapshot") if data else None

    def get_parents(self, snapshot_id: str) -> List[Snapshot]:
        return [
            self._snapshots[p]
            for p in self._graph.predecessors(snapshot_id)
            if p in self._snapshots
        ]

    def get_children(self, snapshot_id: str) -> List[Snapshot]:
        return [
            self._snapshots[c]
            for c in self._graph.successors(snapshot_id)
            if c in self._snapshots
        ]

    def roots(self) -> List[Snapshot]:
        """Return all root snapshots (no parents)."""
        return [
            self._snapshots[n]
            for n in self._graph.nodes
            if self._graph.in_degree(n) == 0 and n in self._snapshots
        ]

    def tips(self) -> List[Snapshot]:
        """Return all tip snapshots (no children)."""
        return [
            self._snapshots[n]
            for n in self._graph.nodes
            if self._graph.out_degree(n) == 0 and n in self._snapshots
        ]

    def all_snapshots(self) -> Iterator[Snapshot]:
        for snap in self._snapshots.values():
            yield snap

    def topological_order(self) -> List[Snapshot]:
        """
        Return snapshots in topological order (ancestors before descendants).
        Useful for linear processing when branches are present.
        """
        try:
            order = list(nx.topological_sort(self._graph))
        except nx.NetworkXUnfeasible:
            order = list(self._graph.nodes)
        return [self._snapshots[n] for n in order if n in self._snapshots]

    def linear_history(self, tip_id: Optional[str] = None) -> List[Snapshot]:
        """
        Follow the first-parent chain back from *tip_id* (or the sole tip).
        Returns the chain in chronological order (oldest first).
        """
        if tip_id is None:
            tips = self.tips()
            if not tips:
                return []
            tip_id = tips[0].id

        chain: List[Snapshot] = []
        current_id: Optional[str] = tip_id
        seen: set = set()
        while current_id and current_id not in seen:
            snap = self.get_snapshot(current_id)
            if snap is None:
                break
            seen.add(current_id)
            chain.append(snap)
            parents = self.get_parents(current_id)
            current_id = parents[0].id if parents else None

        chain.reverse()
        return chain

    def __len__(self) -> int:
        return len(self._snapshots)

    def to_dict(self) -> dict:
        return {
            "snapshots": [s.to_dict() for s in self._snapshots.values()],
            "edges": [
                {"from": u, "to": v}
                for u, v in self._graph.edges()
                if u in self._snapshots and v in self._snapshots
            ],
        }
