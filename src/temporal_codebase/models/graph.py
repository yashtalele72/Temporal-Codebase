"""
CodebaseGraph — the structural graph of a snapshot at a given verbosity.

At V1 the graph contains:

    Repository (root)
        └── CONTAINS → Folder
                          └── CONTAINS → File

Implemented on top of ``networkx.DiGraph``.  Nodes are Entity objects;
edges carry a ``relationship`` attribute (currently only ``"CONTAINS"``).

A SnapshotState pairs a Snapshot with its CodebaseGraph.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, Iterable, Iterator, List, Optional

import networkx as nx

from temporal_codebase.models.entity import Entity, EntityId, EntityType
from temporal_codebase.models.snapshot import Snapshot, Verbosity


# ---------------------------------------------------------------------------
# CodebaseGraph
# ---------------------------------------------------------------------------


class CodebaseGraph:
    """
    Directed graph of codebase entities at a given Verbosity level.

    Nodes   — Entity objects, keyed by EntityId.
    Edges   — CONTAINS relationships (parent → child).
    """

    CONTAINS = "CONTAINS"

    def __init__(self) -> None:
        self._graph: nx.DiGraph = nx.DiGraph()
        # Quick path → EntityId lookup for V1 operations.
        self._path_index: Dict[str, EntityId] = {}

    # ------------------------------------------------------------------
    # Mutation
    # ------------------------------------------------------------------

    def add_entity(self, entity: Entity) -> None:
        """Add a node for *entity*.  Idempotent if the same id is added twice."""
        if entity.id not in self._graph:
            self._graph.add_node(entity.id, entity=entity)
            self._path_index[entity.path] = entity.id

    def add_contains(self, parent: Entity, child: Entity) -> None:
        """Add a CONTAINS edge from *parent* to *child*."""
        self.add_entity(parent)
        self.add_entity(child)
        self._graph.add_edge(parent.id, child.id, relationship=self.CONTAINS)

    # ------------------------------------------------------------------
    # Queries
    # ------------------------------------------------------------------

    def get_entity(self, entity_id: EntityId) -> Optional[Entity]:
        """Return the entity for *entity_id*, or ``None``."""
        data = self._graph.nodes.get(entity_id)
        return data["entity"] if data else None

    def get_entity_by_path(self, path: str) -> Optional[Entity]:
        """Return the entity at *path*, or ``None``."""
        eid = self._path_index.get(path)
        return self.get_entity(eid) if eid else None

    def get_children(self, entity_id: EntityId) -> List[Entity]:
        """Return direct CONTAINS children of *entity_id*."""
        return [
            self._graph.nodes[c]["entity"]
            for c in self._graph.successors(entity_id)
            if self._graph.edges[entity_id, c].get("relationship") == self.CONTAINS
        ]

    def get_parent(self, entity_id: EntityId) -> Optional[Entity]:
        """Return the direct CONTAINS parent, or ``None`` for root."""
        for p in self._graph.predecessors(entity_id):
            if self._graph.edges[p, entity_id].get("relationship") == self.CONTAINS:
                return self._graph.nodes[p]["entity"]
        return None

    def all_entities(self) -> Iterator[Entity]:
        """Yield every entity in the graph."""
        for _, data in self._graph.nodes(data=True):
            yield data["entity"]

    def all_files(self) -> Iterator[Entity]:
        """Yield all FILE entities."""
        for e in self.all_entities():
            if e.is_file():
                yield e

    def all_folders(self) -> Iterator[Entity]:
        """Yield all FOLDER entities."""
        for e in self.all_entities():
            if e.is_folder():
                yield e

    def path_to_id(self) -> Dict[str, EntityId]:
        """Return a copy of the path → EntityId index."""
        return dict(self._path_index)

    def __len__(self) -> int:
        return self._graph.number_of_nodes()

    def __contains__(self, entity_id: EntityId) -> bool:
        return entity_id in self._graph

    # ------------------------------------------------------------------
    # Serialisation
    # ------------------------------------------------------------------

    def to_dict(self) -> dict:
        return {
            "entities": [e.to_dict() for e in self.all_entities()],
            "edges": [
                {"from": str(u), "to": str(v), "relationship": d["relationship"]}
                for u, v, d in self._graph.edges(data=True)
            ],
        }

    @classmethod
    def from_dict(cls, d: dict) -> "CodebaseGraph":
        g = cls()
        entities: Dict[str, Entity] = {}
        for ed in d.get("entities", []):
            e = Entity.from_dict(ed)
            g.add_entity(e)
            entities[str(e.id)] = e
        for edge in d.get("edges", []):
            parent = entities[edge["from"]]
            child = entities[edge["to"]]
            g.add_contains(parent, child)
        return g

    # ------------------------------------------------------------------
    # Display
    # ------------------------------------------------------------------

    def pretty_print(self, indent: int = 2) -> str:
        """Return a tree-style string of the graph (roots first)."""
        roots = [
            self._graph.nodes[n]["entity"]
            for n in self._graph.nodes
            if self._graph.in_degree(n) == 0
        ]

        lines: List[str] = []

        def _render(eid: EntityId, depth: int) -> None:
            e = self.get_entity(eid)
            if e is None:
                return
            prefix = " " * (depth * indent)
            icon = "📁" if e.is_folder() else "📄"
            lines.append(f"{prefix}{icon} {e.path}")
            for child in sorted(self.get_children(eid), key=lambda x: x.path):
                _render(child.id, depth + 1)

        for root in sorted(roots, key=lambda x: x.path):
            _render(root.id, 0)

        return "\n".join(lines)


# ---------------------------------------------------------------------------
# SnapshotState — snapshot + its graph
# ---------------------------------------------------------------------------


@dataclass
class SnapshotState:
    """A Snapshot paired with its CodebaseGraph at a specific Verbosity."""

    snapshot: Snapshot
    graph: CodebaseGraph
    verbosity: Verbosity = Verbosity.V1

    def to_dict(self) -> dict:
        return {
            "snapshot": self.snapshot.to_dict(),
            "verbosity": self.verbosity.value,
            "graph": self.graph.to_dict(),
        }

    @classmethod
    def from_dict(cls, d: dict) -> "SnapshotState":
        return cls(
            snapshot=Snapshot.from_dict(d["snapshot"]),
            graph=CodebaseGraph.from_dict(d["graph"]),
            verbosity=Verbosity(d.get("verbosity", "V1")),
        )
