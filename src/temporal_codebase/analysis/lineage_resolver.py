"""
LineageResolver — resolves entity identity across two snapshots.

Takes a StructuralDiff (from V1Comparator) and the two CodebaseGraphs
and produces a LineageGraph encoding how entities in snapshot A relate
to entities in snapshot B.

Identity Resolution Strategy (V1)
----------------------------------
1.  **Exact path match** → ``SAME`` (confidence 1.0)
2.  **PathChangePair** from the comparator (name or hash similarity):
      - Confidence ≥ 0.9          → ``RENAMED`` or ``MOVED``
      - Confidence ≥ threshold    → candidate, assigned with confidence

3.  **Split detection**: one removed entity maps to ≥2 added entities
    (by shared partial name prefix or same parent folder movement).
    → ``SPLIT_FROM``

4.  **Merge detection**: ≥2 removed entities map to one added entity.
    → ``MERGED_INTO``

Confidence threshold: 0.7 (hardcoded for V1).

The resolver also handles folder identity separately — folders use the
same path-based matching for V1.
"""

from __future__ import annotations

from typing import Dict, List, Optional, Set

from temporal_codebase.analysis.comparator import PathChangePair, StructuralDiff
from temporal_codebase.models.entity import Entity, EntityId, EntityType
from temporal_codebase.models.graph import CodebaseGraph
from temporal_codebase.models.lineage import LineageGraph, LineageLink, LineageRelType


CONFIDENCE_THRESHOLD = 0.7


class LineageResolver:
    """
    Resolves entity identity between two snapshots and returns a LineageGraph.
    """

    def resolve(
        self,
        diff: StructuralDiff,
        graph_a: CodebaseGraph,
        graph_b: CodebaseGraph,
    ) -> LineageGraph:
        """
        Produce a LineageGraph for the transition from *diff.snapshot_from*
        to *diff.snapshot_to*.
        """
        lg = LineageGraph()

        snap_from = diff.snapshot_from
        snap_to = diff.snapshot_to

        # Track which added entities have been "claimed" by a lineage link.
        claimed_added: Set[str] = set()
        # Track which removed entities have been "claimed".
        claimed_removed: Set[str] = set()

        # ----------------------------------------------------------------
        # 0. Same EntityId, different path → definitive MOVED/RENAMED
        #    (handles experiment data where IDs are stable across snapshots)
        # ----------------------------------------------------------------
        ids_a: Dict[str, Entity] = {str(e.id): e for e in graph_a.all_entities()}
        ids_b: Dict[str, Entity] = {str(e.id): e for e in graph_b.all_entities()}

        for eid_str, ea in ids_a.items():
            if eid_str not in ids_b:
                continue
            eb = ids_b[eid_str]
            if ea.path == eb.path:
                # Same path → handled by step 1 (SAME link).
                continue
            # Different path, same ID → MOVED or RENAMED.
            rel_type = self._rename_or_move(ea, eb, graph_a, graph_b)
            lg.add_link(
                LineageLink(
                    from_snapshot=snap_from,
                    from_entity=ea.id,
                    to_snapshot=snap_to,
                    to_entity=eb.id,
                    rel_type=rel_type,
                    confidence=1.0,
                )
            )
            claimed_removed.add(eid_str)
            claimed_added.add(eid_str)

        # ----------------------------------------------------------------
        # 1. Exact path match → SAME
        # ----------------------------------------------------------------
        paths_a: Dict[str, Entity] = {e.path: e for e in graph_a.all_entities()}
        paths_b: Dict[str, Entity] = {e.path: e for e in graph_b.all_entities()}

        for path, ea in paths_a.items():
            if path in paths_b:
                eb = paths_b[path]
                # Determine if content changed (MODIFIED is handled by EvolutionEngine)
                lg.add_link(
                    LineageLink(
                        from_snapshot=snap_from,
                        from_entity=ea.id,
                        to_snapshot=snap_to,
                        to_entity=eb.id,
                        rel_type=LineageRelType.SAME,
                        confidence=1.0,
                    )
                )

        # ----------------------------------------------------------------
        # 2. Rename / Move detection from PathChangePairs
        # ----------------------------------------------------------------
        # Build: removed_entity_id → list of pairs
        removed_to_pairs: Dict[str, List[PathChangePair]] = {}
        # Build: added_entity_id → list of pairs
        added_to_pairs: Dict[str, List[PathChangePair]] = {}

        for pair in diff.path_changes:
            if pair.confidence < CONFIDENCE_THRESHOLD:
                continue
            rid = str(pair.entity_a.id)
            aid = str(pair.entity_b.id)
            removed_to_pairs.setdefault(rid, []).append(pair)
            added_to_pairs.setdefault(aid, []).append(pair)

        # ----------------------------------------------------------------
        # 2a. One-to-one: exactly one removed maps to exactly one added
        #     → RENAMED or MOVED
        # ----------------------------------------------------------------
        for rid, pairs in removed_to_pairs.items():
            if rid in claimed_removed:
                continue
            if len(pairs) == 1:
                pair = pairs[0]
                aid = str(pair.entity_b.id)
                if aid in claimed_added:
                    continue
                if len(added_to_pairs.get(aid, [])) == 1:
                    # Determine RENAMED vs MOVED.
                    rel_type = self._rename_or_move(pair.entity_a, pair.entity_b, graph_a, graph_b)
                    lg.add_link(
                        LineageLink(
                            from_snapshot=snap_from,
                            from_entity=pair.entity_a.id,
                            to_snapshot=snap_to,
                            to_entity=pair.entity_b.id,
                            rel_type=rel_type,
                            confidence=pair.confidence,
                        )
                    )
                    claimed_removed.add(rid)
                    claimed_added.add(aid)

        # ----------------------------------------------------------------
        # 2b. One-to-many: one removed maps to multiple added → SPLIT_FROM
        # ----------------------------------------------------------------
        for rid, pairs in removed_to_pairs.items():
            if rid in claimed_removed:
                continue
            unclaimed_pairs = [p for p in pairs if str(p.entity_b.id) not in claimed_added]
            if len(unclaimed_pairs) >= 2:
                for pair in unclaimed_pairs:
                    lg.add_link(
                        LineageLink(
                            from_snapshot=snap_from,
                            from_entity=pair.entity_a.id,
                            to_snapshot=snap_to,
                            to_entity=pair.entity_b.id,
                            rel_type=LineageRelType.SPLIT_FROM,
                            confidence=pair.confidence,
                        )
                    )
                    claimed_added.add(str(pair.entity_b.id))
                claimed_removed.add(rid)

        # ----------------------------------------------------------------
        # 2c. Many-to-one: multiple removed map to one added → MERGED_INTO
        # ----------------------------------------------------------------
        for aid, pairs in added_to_pairs.items():
            if aid in claimed_added:
                continue
            unclaimed_pairs = [p for p in pairs if str(p.entity_a.id) not in claimed_removed]
            if len(unclaimed_pairs) >= 2:
                for pair in unclaimed_pairs:
                    lg.add_link(
                        LineageLink(
                            from_snapshot=snap_from,
                            from_entity=pair.entity_a.id,
                            to_snapshot=snap_to,
                            to_entity=pair.entity_b.id,
                            rel_type=LineageRelType.MERGED_INTO,
                            confidence=pair.confidence,
                        )
                    )
                    claimed_removed.add(str(pair.entity_a.id))
                claimed_added.add(aid)

        return lg

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _rename_or_move(
        entity_a: Entity,
        entity_b: Entity,
        graph_a: CodebaseGraph,
        graph_b: CodebaseGraph,
    ) -> LineageRelType:
        """
        Distinguish RENAMED (same parent folder) from MOVED (different parent).
        """
        parent_a = graph_a.get_parent(entity_a.id)
        parent_b = graph_b.get_parent(entity_b.id)

        parent_path_a = parent_a.path if parent_a else ""
        parent_path_b = parent_b.path if parent_b else ""

        if entity_a.name != entity_b.name and parent_path_a == parent_path_b:
            return LineageRelType.RENAMED
        elif parent_path_a != parent_path_b:
            return LineageRelType.MOVED
        else:
            return LineageRelType.SAME
