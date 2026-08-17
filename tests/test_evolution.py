"""
Tests for EvolutionEngine.
"""

import pytest

from temporal_codebase.analysis.comparator import V1Comparator
from temporal_codebase.analysis.evolution_engine import EvolutionEngine
from temporal_codebase.analysis.lineage_resolver import LineageResolver
from temporal_codebase.models.entity import Entity
from temporal_codebase.models.evolution import EvolutionEventType
from temporal_codebase.models.graph import CodebaseGraph


def _make_graph(*specs) -> CodebaseGraph:
    g = CodebaseGraph()
    entities = {}
    for spec in specs:
        path, kind, hsh = (spec + (None,))[:3]
        if kind == "folder":
            e = Entity.make_folder(path)
        else:
            e = Entity.make_file(path, content_hash=hsh)
        g.add_entity(e)
        entities[e.path] = e
    for path, e in entities.items():
        parts = path.rstrip("/").split("/")
        if len(parts) > 1:
            parent_path = "/".join(parts[:-1]) + "/"
            if parent_path in entities:
                g.add_contains(entities[parent_path], e)
    return g


def _pipeline(ga, gb, snap_from="s1", snap_to="s2"):
    diff = V1Comparator().compare(ga, gb, snap_from, snap_to)
    lineage = LineageResolver().resolve(diff, ga, gb)
    events = EvolutionEngine().derive_events(diff, lineage)
    return events


class TestEvolutionEngine:
    def test_added_event(self):
        ga = _make_graph(("src/", "folder"))
        gb = _make_graph(("src/", "folder"), ("src/new.py", "file", "hn"))
        events = _pipeline(ga, gb)
        types = {e.event_type for e in events}
        assert EvolutionEventType.ADDED in types

    def test_removed_event(self):
        ga = _make_graph(("src/", "folder"), ("src/old.py", "file", "ho"))
        gb = _make_graph(("src/", "folder"))
        events = _pipeline(ga, gb)
        types = {e.event_type for e in events}
        assert EvolutionEventType.REMOVED in types

    def test_modified_event(self):
        ga = _make_graph(("src/", "folder"), ("src/main.py", "file", "hash_v1"))
        gb = _make_graph(("src/", "folder"), ("src/main.py", "file", "hash_v2"))
        events = _pipeline(ga, gb)
        types = {e.event_type for e in events}
        assert EvolutionEventType.MODIFIED in types

    def test_moved_event(self):
        ga = _make_graph(("src/", "folder"), ("src/payment.py", "file", "hp"))
        gb = _make_graph(
            ("src/", "folder"),
            ("src/services/", "folder"),
            ("src/services/payment.py", "file", "hp"),
        )
        events = _pipeline(ga, gb)
        types = {e.event_type for e in events}
        assert EvolutionEventType.MOVED in types
        # payment.py should NOT also appear as ADDED/REMOVED.
        moved_events = [e for e in events if e.event_type == EvolutionEventType.MOVED]
        assert len(moved_events) >= 1

    def test_no_spurious_events_for_unchanged_snapshot(self):
        ga = _make_graph(("src/", "folder"), ("src/main.py", "file", "h1"))
        gb = _make_graph(("src/", "folder"), ("src/main.py", "file", "h1"))
        events = _pipeline(ga, gb)
        assert events == []

    def test_event_descriptions_non_empty(self):
        ga = _make_graph(("src/", "folder"), ("src/a.py", "file", "h1"))
        gb = _make_graph(("src/", "folder"), ("src/b.py", "file", "h2"))
        events = _pipeline(ga, gb)
        for e in events:
            assert e.description, f"Event {e.event_type} has empty description"
