"""
Evolution model.

The evolution layer converts raw structural diffs and lineage information
into *meaningful* change events (architecture.md §6).

A raw Git diff might say "file A removed, file B added".
The evolution layer interprets this as "Entity A was renamed to B".

Evolution event types (V1 scope)
---------------------------------
ADDED         A new entity appeared; no predecessor.
REMOVED       An entity disappeared; no successor.
MODIFIED      Same logical entity, content changed.
RENAMED       Same parent folder, different name.
MOVED         Moved to a different folder (may also be renamed).
SPLIT         One entity split into two or more.
MERGED        Two or more entities merged into one.
REFACTORED    Catch-all for complex structural changes.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import List, Optional

from temporal_codebase.models.entity import EntityId


class EvolutionEventType(str, Enum):
    """High-level semantic classification of a codebase change."""

    ADDED = "ADDED"
    REMOVED = "REMOVED"
    MODIFIED = "MODIFIED"
    RENAMED = "RENAMED"
    MOVED = "MOVED"
    SPLIT = "SPLIT"
    MERGED = "MERGED"
    REFACTORED = "REFACTORED"


@dataclass
class EvolutionEvent:
    """
    A single meaningful change between two consecutive snapshots.

    Attributes
    ----------
    event_type      The semantic classification.
    snapshot_from   The source snapshot id.
    snapshot_to     The destination snapshot id.
    entity_ids_from Entity ids in the *source* snapshot (may be empty for ADDED).
    entity_ids_to   Entity ids in the *destination* snapshot (may be empty for REMOVED).
    description     Human-readable summary.
    """

    event_type: EvolutionEventType
    snapshot_from: str
    snapshot_to: str
    entity_ids_from: List[EntityId] = field(default_factory=list)
    entity_ids_to: List[EntityId] = field(default_factory=list)
    description: str = ""

    def to_dict(self) -> dict:
        return {
            "event_type": self.event_type.value,
            "snapshot_from": self.snapshot_from,
            "snapshot_to": self.snapshot_to,
            "entity_ids_from": [str(e) for e in self.entity_ids_from],
            "entity_ids_to": [str(e) for e in self.entity_ids_to],
            "description": self.description,
        }

    @classmethod
    def from_dict(cls, d: dict) -> "EvolutionEvent":
        return cls(
            event_type=EvolutionEventType(d["event_type"]),
            snapshot_from=d["snapshot_from"],
            snapshot_to=d["snapshot_to"],
            entity_ids_from=[EntityId.from_str(e) for e in d.get("entity_ids_from", [])],
            entity_ids_to=[EntityId.from_str(e) for e in d.get("entity_ids_to", [])],
            description=d.get("description", ""),
        )

    def __repr__(self) -> str:
        return (
            f"EvolutionEvent({self.event_type.value} "
            f"{self.snapshot_from}→{self.snapshot_to}: {self.description!r})"
        )
