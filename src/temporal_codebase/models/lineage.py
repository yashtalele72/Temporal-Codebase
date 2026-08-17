"""
Lineage model.

The lineage layer answers: *"Is entity E in snapshot S2 the same logical
thing as entity F in snapshot S1?"*

Path alone cannot answer that question (architecture.md §4).

Lineage is modelled as a directed graph:

    nodes — (snapshot_id, entity_id) pairs
    edges — typed relationships with a confidence score

Relationship types
------------------
SAME          Path and identity are unchanged.
RENAMED       Same location (parent folder), different name.
MOVED         Different parent folder (may also be renamed).
SPLIT_FROM    This entity originated from a single predecessor.
MERGED_INTO   Multiple predecessors merged into this entity.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Dict, List, Optional, Tuple

import networkx as nx

from temporal_codebase.models.entity import EntityId


# ---------------------------------------------------------------------------
# Types
# ---------------------------------------------------------------------------


class LineageRelType(str, Enum):
    """The nature of the relationship between two entity incarnations."""

    SAME = "SAME"
    RENAMED = "RENAMED"
    MOVED = "MOVED"
    SPLIT_FROM = "SPLIT_FROM"
    MERGED_INTO = "MERGED_INTO"


# A node key in the lineage graph: (snapshot_id, entity_id)
LineageNodeKey = Tuple[str, str]  # (snapshot_id, entity_id)


def _key(snapshot_id: str, entity_id: EntityId) -> LineageNodeKey:
    return (snapshot_id, str(entity_id))


# ---------------------------------------------------------------------------
# LineageLink
# ---------------------------------------------------------------------------


@dataclass
class LineageLink:
    """
    A typed, confidence-scored connection between two entity incarnations.

    Attributes
    ----------
    from_snapshot   Source snapshot id.
    from_entity     Source entity id.
    to_snapshot     Destination snapshot id.
    to_entity       Destination entity id.
    rel_type        Nature of the relationship.
    confidence      Score in [0.0, 1.0].
    """

    from_snapshot: str
    from_entity: EntityId
    to_snapshot: str
    to_entity: EntityId
    rel_type: LineageRelType
    confidence: float = 1.0

    def to_dict(self) -> dict:
        return {
            "from_snapshot": self.from_snapshot,
            "from_entity": str(self.from_entity),
            "to_snapshot": self.to_snapshot,
            "to_entity": str(self.to_entity),
            "rel_type": self.rel_type.value,
            "confidence": self.confidence,
        }

    @classmethod
    def from_dict(cls, d: dict) -> "LineageLink":
        return cls(
            from_snapshot=d["from_snapshot"],
            from_entity=EntityId.from_str(d["from_entity"]),
            to_snapshot=d["to_snapshot"],
            to_entity=EntityId.from_str(d["to_entity"]),
            rel_type=LineageRelType(d["rel_type"]),
            confidence=d.get("confidence", 1.0),
        )


# ---------------------------------------------------------------------------
# LineageGraph
# ---------------------------------------------------------------------------


class LineageGraph:
    """
    A directed graph of entity incarnations across snapshots.

    Nodes   — (snapshot_id, entity_id) tuples.
    Edges   — LineageLink objects stored as edge attributes.

    This allows tracking an entity across any number of snapshots,
    supporting splits, merges, renames and moves.
    """

    def __init__(self) -> None:
        self._graph: nx.DiGraph = nx.DiGraph()

    # ------------------------------------------------------------------
    # Mutation
    # ------------------------------------------------------------------

    def add_link(self, link: LineageLink) -> None:
        """Record a lineage relationship."""
        src = _key(link.from_snapshot, link.from_entity)
        dst = _key(link.to_snapshot, link.to_entity)
        self._graph.add_node(src)
        self._graph.add_node(dst)
        self._graph.add_edge(src, dst, link=link)

    # ------------------------------------------------------------------
    # Queries
    # ------------------------------------------------------------------

    def successors(self, snapshot_id: str, entity_id: EntityId) -> List[LineageLink]:
        """Return all outgoing lineage links from this incarnation."""
        node = _key(snapshot_id, entity_id)
        links = []
        for _, dst in self._graph.out_edges(node):
            links.append(self._graph.edges[node, dst]["link"])
        return links

    def predecessors(self, snapshot_id: str, entity_id: EntityId) -> List[LineageLink]:
        """Return all incoming lineage links to this incarnation."""
        node = _key(snapshot_id, entity_id)
        links = []
        for src, _ in self._graph.in_edges(node):
            links.append(self._graph.edges[src, node]["link"])
        return links

    def all_links(self) -> List[LineageLink]:
        """Return all LineageLink objects in the graph."""
        return [d["link"] for _, _, d in self._graph.edges(data=True)]

    def entity_history(
        self, snapshot_id: str, entity_id: EntityId
    ) -> List[LineageNodeKey]:
        """
        Walk backwards through all ancestors of this entity incarnation.
        Returns nodes in reverse-chronological order (most recent first).
        """
        start = _key(snapshot_id, entity_id)
        if start not in self._graph:
            return [start]
        visited = []
        stack = [start]
        seen = set()
        while stack:
            node = stack.pop()
            if node in seen:
                continue
            seen.add(node)
            visited.append(node)
            for pred, _ in self._graph.in_edges(node):
                stack.append(pred)
        return visited

    def __len__(self) -> int:
        return self._graph.number_of_edges()

    def to_dict(self) -> dict:
        return {"links": [lnk.to_dict() for lnk in self.all_links()]}

    @classmethod
    def from_dict(cls, d: dict) -> "LineageGraph":
        lg = cls()
        for ld in d.get("links", []):
            lg.add_link(LineageLink.from_dict(ld))
        return lg
