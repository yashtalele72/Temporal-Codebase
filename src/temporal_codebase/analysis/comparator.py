"""
V1 Structural Comparator.

Compares two CodebaseGraphs at verbosity V1 (folders and files) and
produces a StructuralDiff containing:

    - added_paths      paths in B but not in A
    - removed_paths    paths in A but not in B
    - content_changed  paths in both, but with different content hashes
    - path_changes     candidate rename/move pairs (name-based heuristic)

The comparator deliberately does *not* resolve identity — that is the
LineageResolver's job.  It only reports structural observations.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Set, Tuple

from temporal_codebase.models.entity import Entity, EntityId, EntityType
from temporal_codebase.models.graph import CodebaseGraph


# ---------------------------------------------------------------------------
# StructuralDiff
# ---------------------------------------------------------------------------


@dataclass
class PathChangePair:
    """A candidate rename/move: entity in A → entity in B."""

    entity_a: Entity  # entity in the source snapshot
    entity_b: Entity  # entity in the destination snapshot
    name_match: bool  # same basename?
    hash_match: bool  # same content hash?
    confidence: float = 0.0  # overall confidence that these are the same entity


@dataclass
class StructuralDiff:
    """
    The raw structural observations between two CodebaseGraph snapshots.

    This is an intermediate data structure consumed by LineageResolver
    and EvolutionEngine.
    """

    snapshot_from: str
    snapshot_to: str

    # Paths that are new in snapshot B.
    added_paths: List[Entity] = field(default_factory=list)
    # Paths that disappeared from snapshot A.
    removed_paths: List[Entity] = field(default_factory=list)
    # Paths present in both with different content hashes.
    content_changed: List[Tuple[Entity, Entity]] = field(default_factory=list)
    # Paths unchanged (same path, same hash).
    unchanged: List[Entity] = field(default_factory=list)
    # Candidate rename/move pairs.
    path_changes: List[PathChangePair] = field(default_factory=list)

    def summary(self) -> str:
        lines = [
            f"StructuralDiff  {self.snapshot_from} → {self.snapshot_to}",
            f"  Added:          {len(self.added_paths)}",
            f"  Removed:        {len(self.removed_paths)}",
            f"  Content changed:{len(self.content_changed)}",
            f"  Unchanged:      {len(self.unchanged)}",
            f"  Path changes:   {len(self.path_changes)}",
        ]
        return "\n".join(lines)


# ---------------------------------------------------------------------------
# V1Comparator
# ---------------------------------------------------------------------------


class V1Comparator:
    """
    Compares two V1 CodebaseGraphs and returns a StructuralDiff.

    Algorithm
    ---------
    1.  Build path → Entity maps for both graphs.
    2.  Compute added / removed / unchanged / content-changed sets by path.
    3.  For each (removed, added) pair of FILE entities, compute a
        similarity score based on:
            - same filename (basename)           → +0.5
            - same content hash                  → +0.5
            - same parent folder name            → +0.1 (bonus)
        Pairs with score ≥ threshold become PathChangePair candidates.
    """

    # Minimum similarity score to consider a pair a rename/move candidate.
    CANDIDATE_THRESHOLD: float = 0.5

    def compare(self, graph_a: CodebaseGraph, graph_b: CodebaseGraph,
                snap_from: str = "A", snap_to: str = "B") -> StructuralDiff:
        """Return a StructuralDiff between *graph_a* and *graph_b*."""
        paths_a: Dict[str, Entity] = {e.path: e for e in graph_a.all_entities()}
        paths_b: Dict[str, Entity] = {e.path: e for e in graph_b.all_entities()}

        keys_a = set(paths_a)
        keys_b = set(paths_b)

        added_keys = keys_b - keys_a
        removed_keys = keys_a - keys_b
        common_keys = keys_a & keys_b

        diff = StructuralDiff(snapshot_from=snap_from, snapshot_to=snap_to)

        # --- Added / removed ---
        diff.added_paths = [paths_b[k] for k in sorted(added_keys)]
        diff.removed_paths = [paths_a[k] for k in sorted(removed_keys)]

        # --- Common: unchanged vs content-changed ---
        for key in sorted(common_keys):
            ea, eb = paths_a[key], paths_b[key]
            if ea.is_file() and eb.is_file():
                if ea.content_hash != eb.content_hash:
                    diff.content_changed.append((ea, eb))
                else:
                    diff.unchanged.append(ea)
            else:
                diff.unchanged.append(ea)

        # --- Candidate rename/move pairs (FILES only) ---
        removed_files = [e for e in diff.removed_paths if e.is_file()]
        added_files = [e for e in diff.added_paths if e.is_file()]

        for r in removed_files:
            for a in added_files:
                score = self._similarity(r, a, graph_a, graph_b)
                if score >= self.CANDIDATE_THRESHOLD:
                    diff.path_changes.append(
                        PathChangePair(
                            entity_a=r,
                            entity_b=a,
                            name_match=(r.name == a.name),
                            hash_match=(r.content_hash == a.content_hash and r.content_hash is not None),
                            confidence=score,
                        )
                    )

        # Sort by descending confidence.
        diff.path_changes.sort(key=lambda p: p.confidence, reverse=True)

        return diff

    # ------------------------------------------------------------------
    # Internal
    # ------------------------------------------------------------------

    @staticmethod
    def _similarity(
        entity_a: Entity,
        entity_b: Entity,
        graph_a: CodebaseGraph,
        graph_b: CodebaseGraph,
    ) -> float:
        """Compute a [0, 1] similarity score for a removed/added file pair."""
        score = 0.0

        # Same filename (basename).
        if entity_a.name == entity_b.name:
            score += 0.5

        # Same content hash.
        if (
            entity_a.content_hash
            and entity_b.content_hash
            and entity_a.content_hash == entity_b.content_hash
        ):
            score += 0.5

        # Same parent folder name (structural hint).
        parent_a = graph_a.get_parent(entity_a.id)
        parent_b = graph_b.get_parent(entity_b.id)
        if parent_a and parent_b and parent_a.name == parent_b.name:
            score = min(1.0, score + 0.1)

        return score
