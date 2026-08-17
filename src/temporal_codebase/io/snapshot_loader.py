"""
SnapshotLoader — loads SnapshotState objects from JSON.

JSON format for a single snapshot file
---------------------------------------
{
  "id": "s1",
  "label": "S1",
  "timestamp": "2024-01-01T00:00:00Z",
  "parent_ids": [],
  "branch": "main",
  "verbosity": "V1",
  "entities": [
    {"id": "<uuid>", "type": "FOLDER", "path": "src/", "name": "src"},
    {"id": "<uuid>", "type": "FILE", "path": "src/main.py", "name": "main.py",
     "content_hash": "abc123"}
  ],
  "contains": [
    {"parent": "<uuid>", "child": "<uuid>"}
  ]
}

The ``contains`` array explicitly lists CONTAINS edges, so the graph
structure is fully preserved without inferring it from paths.
"""

from __future__ import annotations

import json
import os
from typing import Dict, List

from temporal_codebase.models.entity import Entity, EntityId
from temporal_codebase.models.graph import CodebaseGraph, SnapshotState
from temporal_codebase.models.snapshot import Snapshot, Verbosity


class SnapshotLoader:
    """Load SnapshotState objects from JSON files on disk."""

    # ------------------------------------------------------------------
    # Single-file loading
    # ------------------------------------------------------------------

    @staticmethod
    def load_from_json(path: str) -> SnapshotState:
        """Load a single SnapshotState from *path*."""
        with open(path, "r", encoding="utf-8") as fh:
            raw = json.load(fh)

        return SnapshotLoader._parse(raw)

    @staticmethod
    def _parse(raw: dict) -> SnapshotState:
        # --- Snapshot metadata ---
        snapshot = Snapshot.from_dict(raw)
        verbosity = Verbosity(raw.get("verbosity", "V1"))

        # --- Entities ---
        entities: Dict[str, Entity] = {}
        for ed in raw.get("entities", []):
            e = Entity.from_dict(ed)
            entities[str(e.id)] = e

        # --- Build graph ---
        graph = CodebaseGraph()
        for e in entities.values():
            graph.add_entity(e)

        for edge in raw.get("contains", []):
            parent = entities[edge["parent"]]
            child = entities[edge["child"]]
            graph.add_contains(parent, child)

        return SnapshotState(snapshot=snapshot, graph=graph, verbosity=verbosity)

    # ------------------------------------------------------------------
    # Experiment loading (directory of numbered JSON files)
    # ------------------------------------------------------------------

    @staticmethod
    def load_experiment(data_dir: str) -> List[SnapshotState]:
        """
        Load all ``s*.json`` files from *data_dir* in lexicographic order.

        Returns a list of SnapshotState objects sorted by filename.
        """
        files = sorted(
            f for f in os.listdir(data_dir) if f.endswith(".json") and f.startswith("s")
        )
        states: List[SnapshotState] = []
        for fname in files:
            full = os.path.join(data_dir, fname)
            states.append(SnapshotLoader.load_from_json(full))
        return states

    # ------------------------------------------------------------------
    # Serialisation (write back)
    # ------------------------------------------------------------------

    @staticmethod
    def save_to_json(state: SnapshotState, path: str) -> None:
        """Serialise *state* back to *path*."""
        snapshot_dict = state.snapshot.to_dict()
        snapshot_dict["verbosity"] = state.verbosity.value

        entities = []
        contains = []

        for entity in state.graph.all_entities():
            entities.append(entity.to_dict())

        for u, v, d in state.graph._graph.edges(data=True):
            if d.get("relationship") == CodebaseGraph.CONTAINS:
                contains.append({"parent": str(u), "child": str(v)})

        snapshot_dict["entities"] = entities
        snapshot_dict["contains"] = contains

        with open(path, "w", encoding="utf-8") as fh:
            json.dump(snapshot_dict, fh, indent=2)
