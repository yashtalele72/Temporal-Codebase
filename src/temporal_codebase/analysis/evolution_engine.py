"""
EvolutionEngine — converts structural diffs + lineage into evolution events.

This layer answers: "What *meaningfully* happened to the codebase?"
(architecture.md §6)

A raw diff might say:
    file A removed
    file B added
    file C added

The evolution engine might interpret that as:
    Entity A SPLIT into B and C

Rules
-----
ADDED       Entity appears in B with no incoming lineage.
REMOVED     Entity disappears in A with no outgoing lineage.
MODIFIED    Same-path entity with different content hash (SAME lineage + hash diff).
RENAMED     Lineage type is RENAMED.
MOVED       Lineage type is MOVED.
SPLIT       Lineage type is SPLIT_FROM (one → many).
MERGED      Lineage type is MERGED_INTO (many → one).
"""

from __future__ import annotations

from typing import Dict, List, Set

from temporal_codebase.analysis.comparator import StructuralDiff
from temporal_codebase.models.entity import Entity, EntityId, EntityType
from temporal_codebase.models.evolution import EvolutionEvent, EvolutionEventType
from temporal_codebase.models.lineage import LineageGraph, LineageLink, LineageRelType


class EvolutionEngine:
    """
    Derives meaningful EvolutionEvents from a StructuralDiff + LineageGraph.
    """

    def derive_events(
        self,
        diff: StructuralDiff,
        lineage: LineageGraph,
    ) -> List[EvolutionEvent]:
        """
        Return a list of EvolutionEvents for the transition described by *diff*,
        enriched with identity information from *lineage*.
        """
        snap_from = diff.snapshot_from
        snap_to = diff.snapshot_to
        events: List[EvolutionEvent] = []

        # Index lineage links by type for quick lookup.
        links_by_from: Dict[str, List[LineageLink]] = {}
        links_by_to: Dict[str, List[LineageLink]] = {}
        for link in lineage.all_links():
            links_by_from.setdefault(str(link.from_entity), []).append(link)
            links_by_to.setdefault(str(link.to_entity), []).append(link)

        # Track which entities have been accounted for.
        explained_removed: Set[str] = set()
        explained_added: Set[str] = set()

        # ----------------------------------------------------------------
        # 1. MODIFIED — same path, content changed
        # ----------------------------------------------------------------
        for (ea, eb) in diff.content_changed:
            events.append(
                EvolutionEvent(
                    event_type=EvolutionEventType.MODIFIED,
                    snapshot_from=snap_from,
                    snapshot_to=snap_to,
                    entity_ids_from=[ea.id],
                    entity_ids_to=[eb.id],
                    description=f"Content of '{ea.path}' changed.",
                )
            )

        # ----------------------------------------------------------------
        # 2. RENAMED / MOVED / SPLIT / MERGED — from lineage
        # ----------------------------------------------------------------
        processed_links: Set[tuple] = set()

        for link in lineage.all_links():
            if link.rel_type == LineageRelType.SAME:
                continue  # Only SAME-path identity; handled by MODIFIED above.

            link_key = (str(link.from_entity), str(link.to_entity), link.rel_type.value)
            if link_key in processed_links:
                continue
            processed_links.add(link_key)

            rid = str(link.from_entity)
            aid = str(link.to_entity)

            if link.rel_type == LineageRelType.RENAMED:
                events.append(
                    EvolutionEvent(
                        event_type=EvolutionEventType.RENAMED,
                        snapshot_from=snap_from,
                        snapshot_to=snap_to,
                        entity_ids_from=[link.from_entity],
                        entity_ids_to=[link.to_entity],
                        description=self._describe_link(link, diff),
                    )
                )
                explained_removed.add(rid)
                explained_added.add(aid)

            elif link.rel_type == LineageRelType.MOVED:
                events.append(
                    EvolutionEvent(
                        event_type=EvolutionEventType.MOVED,
                        snapshot_from=snap_from,
                        snapshot_to=snap_to,
                        entity_ids_from=[link.from_entity],
                        entity_ids_to=[link.to_entity],
                        description=self._describe_link(link, diff),
                    )
                )
                explained_removed.add(rid)
                explained_added.add(aid)

            elif link.rel_type == LineageRelType.SPLIT_FROM:
                # Group all successors of this source entity.
                all_split_links = [
                    lnk for lnk in lineage.all_links()
                    if str(lnk.from_entity) == rid
                    and lnk.rel_type == LineageRelType.SPLIT_FROM
                ]
                if not any(
                    (rid, str(lnk.to_entity), LineageRelType.SPLIT_FROM.value) in processed_links
                    and lnk is not link
                    for lnk in all_split_links
                ):
                    to_ids = [lnk.to_entity for lnk in all_split_links]
                    from_path = self._path_for_entity(link.from_entity, diff, from_side=True)
                    to_paths = [self._path_for_entity(e, diff, from_side=False) for e in to_ids]
                    events.append(
                        EvolutionEvent(
                            event_type=EvolutionEventType.SPLIT,
                            snapshot_from=snap_from,
                            snapshot_to=snap_to,
                            entity_ids_from=[link.from_entity],
                            entity_ids_to=to_ids,
                            description=(
                                f"'{from_path}' split into: "
                                + ", ".join(f"'{p}'" for p in to_paths)
                            ),
                        )
                    )
                    explained_removed.add(rid)
                    for lnk in all_split_links:
                        explained_added.add(str(lnk.to_entity))
                        processed_links.add(
                            (str(lnk.from_entity), str(lnk.to_entity), lnk.rel_type.value)
                        )

            elif link.rel_type == LineageRelType.MERGED_INTO:
                # Group all predecessors of this target entity.
                all_merge_links = [
                    lnk for lnk in lineage.all_links()
                    if str(lnk.to_entity) == aid
                    and lnk.rel_type == LineageRelType.MERGED_INTO
                ]
                if not any(
                    (str(lnk.from_entity), aid, LineageRelType.MERGED_INTO.value) in processed_links
                    and lnk is not link
                    for lnk in all_merge_links
                ):
                    from_ids = [lnk.from_entity for lnk in all_merge_links]
                    from_paths = [self._path_for_entity(e, diff, from_side=True) for e in from_ids]
                    to_path = self._path_for_entity(link.to_entity, diff, from_side=False)
                    events.append(
                        EvolutionEvent(
                            event_type=EvolutionEventType.MERGED,
                            snapshot_from=snap_from,
                            snapshot_to=snap_to,
                            entity_ids_from=from_ids,
                            entity_ids_to=[link.to_entity],
                            description=(
                                ", ".join(f"'{p}'" for p in from_paths)
                                + f" merged into '{to_path}'"
                            ),
                        )
                    )
                    for lnk in all_merge_links:
                        explained_removed.add(str(lnk.from_entity))
                        processed_links.add(
                            (str(lnk.from_entity), str(lnk.to_entity), lnk.rel_type.value)
                        )
                    explained_added.add(aid)

        # ----------------------------------------------------------------
        # 3. ADDED — new entities with no incoming lineage
        # ----------------------------------------------------------------
        for entity in diff.added_paths:
            if str(entity.id) not in explained_added:
                events.append(
                    EvolutionEvent(
                        event_type=EvolutionEventType.ADDED,
                        snapshot_from=snap_from,
                        snapshot_to=snap_to,
                        entity_ids_from=[],
                        entity_ids_to=[entity.id],
                        description=f"'{entity.path}' was added.",
                    )
                )

        # ----------------------------------------------------------------
        # 4. REMOVED — entities that disappeared with no outgoing lineage
        # ----------------------------------------------------------------
        for entity in diff.removed_paths:
            if str(entity.id) not in explained_removed:
                events.append(
                    EvolutionEvent(
                        event_type=EvolutionEventType.REMOVED,
                        snapshot_from=snap_from,
                        snapshot_to=snap_to,
                        entity_ids_from=[entity.id],
                        entity_ids_to=[],
                        description=f"'{entity.path}' was removed.",
                    )
                )

        return events

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _describe_link(self, link: LineageLink, diff: StructuralDiff) -> str:
        from_path = self._path_for_entity(link.from_entity, diff, from_side=True)
        to_path = self._path_for_entity(link.to_entity, diff, from_side=False)
        return f"'{from_path}' → '{to_path}' ({link.rel_type.value})"

    @staticmethod
    def _path_for_entity(
        entity_id: EntityId, diff: StructuralDiff, from_side: bool
    ) -> str:
        """Look up the path for an entity from the diff's removed/added lists."""
        search_list = diff.removed_paths if from_side else diff.added_paths
        for e in search_list:
            if str(e.id) == str(entity_id):
                return e.path
        # Fall back for content-changed entities (same path).
        for ea, eb in diff.content_changed:
            e = ea if from_side else eb
            if str(e.id) == str(entity_id):
                return e.path
        return str(entity_id)[:8] + "…"
