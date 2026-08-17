"""
Bubble model.

A Bubble is a *persistent area of interest* that a developer tracks
across repository history (project.md §2, architecture.md §7).

Key insight (architecture.md §7):
    Bubble ≠ folder path.
    Bubble = logical subgraph / set of tracked entities.

The Bubble persists even when the physical files move, are renamed,
split, or merged.  Membership is resolved per-snapshot via the Lineage
layer.

Three orthogonal concepts (project.md §2):
    Snapshot  = WHEN
    Verbosity = HOW DEEP
    Bubble    = WHERE
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Set

from temporal_codebase.models.entity import EntityId
from temporal_codebase.models.lineage import LineageGraph, LineageRelType


# ---------------------------------------------------------------------------
# Bubble
# ---------------------------------------------------------------------------


@dataclass
class Bubble:
    """
    A named, persistent area of interest.

    Attributes
    ----------
    id          Stable UUID identifier.
    name        Human-readable name (e.g. ``"Payment"``).
    description Optional free-text description.
    """

    id: str
    name: str
    description: str = ""

    @classmethod
    def create(cls, name: str, description: str = "") -> "Bubble":
        return cls(id=str(uuid.uuid4()), name=name, description=description)

    def to_dict(self) -> dict:
        return {"id": self.id, "name": self.name, "description": self.description}

    @classmethod
    def from_dict(cls, d: dict) -> "Bubble":
        return cls(id=d["id"], name=d["name"], description=d.get("description", ""))


# ---------------------------------------------------------------------------
# BubbleMembership
# ---------------------------------------------------------------------------


@dataclass
class BubbleMembership:
    """
    Records which entities belong to a Bubble at each snapshot.

    membership[(snapshot_id, bubble_id)] = set of EntityIds
    """

    _data: Dict[tuple, Set[EntityId]] = field(default_factory=dict)

    def set_members(self, bubble_id: str, snapshot_id: str, entity_ids: Set[EntityId]) -> None:
        self._data[(snapshot_id, bubble_id)] = set(entity_ids)

    def get_members(self, bubble_id: str, snapshot_id: str) -> Set[EntityId]:
        return set(self._data.get((snapshot_id, bubble_id), set()))

    def all_snapshots_for_bubble(self, bubble_id: str) -> List[str]:
        return sorted(
            snap_id for (snap_id, bub_id) in self._data if bub_id == bubble_id
        )


# ---------------------------------------------------------------------------
# BubbleTracker
# ---------------------------------------------------------------------------


class BubbleTracker:
    """
    Propagates Bubble membership forward through snapshots using Lineage.

    Usage
    -----
    1.  Seed the tracker with an initial entity set for the first snapshot.
    2.  Call ``propagate`` with the LineageGraph to produce membership for
        subsequent snapshots.
    """

    def __init__(self, bubble: Bubble) -> None:
        self.bubble = bubble
        self.membership = BubbleMembership()

    def seed(self, snapshot_id: str, entity_ids: Set[EntityId]) -> None:
        """Manually set the starting membership for ``snapshot_id``."""
        self.membership.set_members(self.bubble.id, snapshot_id, entity_ids)

    def propagate(
        self,
        lineage: LineageGraph,
        ordered_snapshot_ids: List[str],
    ) -> BubbleMembership:
        """
        Walk forward through *ordered_snapshot_ids* and propagate membership.

        For each entity in the current snapshot's membership, follow all
        outgoing lineage links to determine membership in the next snapshot.

        Uses union semantics so manually seeded snapshots retain their members
        even when an earlier empty snapshot would otherwise overwrite them.
        """
        for i in range(len(ordered_snapshot_ids) - 1):
            from_snap = ordered_snapshot_ids[i]
            to_snap = ordered_snapshot_ids[i + 1]

            current_members = self.membership.get_members(self.bubble.id, from_snap)
            # Start with any already-seeded members for to_snap (union semantics).
            next_members: Set[EntityId] = self.membership.get_members(self.bubble.id, to_snap)

            for eid in current_members:
                for link in lineage.successors(from_snap, eid):
                    if link.to_snapshot == to_snap:
                        next_members = next_members | {link.to_entity}

            self.membership.set_members(self.bubble.id, to_snap, next_members)

        return self.membership

    def report(self, ordered_snapshot_ids: List[str]) -> str:
        """Return a formatted membership report across all snapshots."""
        lines = [f"Bubble: {self.bubble.name!r}"]
        for snap_id in ordered_snapshot_ids:
            members = self.membership.get_members(self.bubble.id, snap_id)
            if members:
                entity_list = ", ".join(sorted(str(e)[:8] + "…" for e in members))
                lines.append(f"  {snap_id}: [{entity_list}]")
            else:
                lines.append(f"  {snap_id}: (empty)")
        return "\n".join(lines)
