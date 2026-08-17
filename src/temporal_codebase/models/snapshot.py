"""
Snapshot model.

A Snapshot represents the state of the codebase at a point in time.
It is *not* the same as a Git commit, though it is typically derived
from one.  Multiple parents are supported (merges).

A SnapshotState bundles a Snapshot with its CodebaseGraph — the full
structural representation at a given verbosity level.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import List, Optional


class Verbosity(str, Enum):
    """
    Verbosity controls how deeply a snapshot is observed.

    V1  folders and files only.
    V2  + functions.
    V3  + classes and methods.
    V4  + deeper AST / semantic structure.
    """

    V1 = "V1"
    V2 = "V2"
    V3 = "V3"
    V4 = "V4"


@dataclass
class Snapshot:
    """
    A labelled point in codebase history.

    Attributes
    ----------
    id          Stable identifier (e.g. ``"s1"``, a commit SHA, …).
    label       Human-readable label (e.g. ``"S1"``).
    timestamp   When this snapshot was taken.
    parent_ids  IDs of parent snapshots.  Empty for the root.
                Multiple parents arise from merges.
    branch      Branch name this snapshot belongs to (optional).
    """

    id: str
    label: str
    timestamp: datetime
    parent_ids: List[str] = field(default_factory=list)
    branch: Optional[str] = field(default=None)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "label": self.label,
            "timestamp": self.timestamp.isoformat(),
            "parent_ids": self.parent_ids,
            "branch": self.branch,
        }

    @classmethod
    def from_dict(cls, d: dict) -> "Snapshot":
        ts = datetime.fromisoformat(d["timestamp"])
        if ts.tzinfo is None:
            ts = ts.replace(tzinfo=timezone.utc)
        return cls(
            id=d["id"],
            label=d.get("label", d["id"]),
            timestamp=ts,
            parent_ids=d.get("parent_ids", []),
            branch=d.get("branch"),
        )

    def __repr__(self) -> str:
        parents = f" parents={self.parent_ids}" if self.parent_ids else ""
        return f"Snapshot(id={self.id!r} label={self.label!r}{parents})"
