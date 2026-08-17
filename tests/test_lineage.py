"""
Tests for LineageResolver.
"""

import pytest

from temporal_codebase.analysis.comparator import V1Comparator
from temporal_codebase.analysis.lineage_resolver import LineageResolver
from temporal_codebase.models.entity import Entity, EntityId
from temporal_codebase.models.graph import CodebaseGraph
from temporal_codebase.models.lineage import LineageRelType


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


class TestLineageResolver:
    def test_same_path_produces_same_link(self):
        ga = _make_graph(("src/", "folder"), ("src/main.py", "file", "h1"))
        gb = _make_graph(("src/", "folder"), ("src/main.py", "file", "h1"))
        diff = V1Comparator().compare(ga, gb, "s1", "s2")
        lg = LineageResolver().resolve(diff, ga, gb)
        links = [lnk for lnk in lg.all_links() if lnk.rel_type == LineageRelType.SAME]
        paths = {ga.get_entity(lnk.from_entity).path for lnk in links}
        assert "src/main.py" in paths

    def test_moved_file_produces_moved_link(self):
        ga = _make_graph(("src/", "folder"), ("src/payment.py", "file", "hp"))
        gb = _make_graph(
            ("src/", "folder"),
            ("src/services/", "folder"),
            ("src/services/payment.py", "file", "hp"),
        )
        diff = V1Comparator().compare(ga, gb, "s1", "s2")
        lg = LineageResolver().resolve(diff, ga, gb)
        moved = [lnk for lnk in lg.all_links() if lnk.rel_type == LineageRelType.MOVED]
        assert len(moved) >= 1
        lnk = moved[0]
        assert ga.get_entity(lnk.from_entity).path == "src/payment.py"
        assert gb.get_entity(lnk.to_entity).path == "src/services/payment.py"

    def test_added_entity_has_no_lineage(self):
        ga = _make_graph(("src/", "folder"))
        gb = _make_graph(("src/", "folder"), ("src/new.py", "file", "hn"))
        diff = V1Comparator().compare(ga, gb, "s1", "s2")
        lg = LineageResolver().resolve(diff, ga, gb)
        new_entity = gb.get_entity_by_path("src/new.py")
        predecessors = lg.predecessors("s2", new_entity.id)
        assert predecessors == []

    def test_removed_entity_has_no_successor(self):
        ga = _make_graph(("src/", "folder"), ("src/old.py", "file", "ho"))
        gb = _make_graph(("src/", "folder"))
        diff = V1Comparator().compare(ga, gb, "s1", "s2")
        lg = LineageResolver().resolve(diff, ga, gb)
        old_entity = ga.get_entity_by_path("src/old.py")
        successors = lg.successors("s1", old_entity.id)
        assert successors == []

    def test_lineage_graph_round_trip(self):
        ga = _make_graph(("src/", "folder"), ("src/main.py", "file", "h1"))
        gb = _make_graph(("src/", "folder"), ("src/main.py", "file", "h2"))
        diff = V1Comparator().compare(ga, gb, "s1", "s2")
        lg = LineageResolver().resolve(diff, ga, gb)
        d = lg.to_dict()
        lg2 = type(lg).from_dict(d)
        assert len(lg2) == len(lg)
