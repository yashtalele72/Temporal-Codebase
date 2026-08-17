"""
Tests for core models: Entity, Snapshot, CodebaseGraph, SnapshotState.
"""

import pytest

from temporal_codebase.models.entity import Entity, EntityId, EntityType
from temporal_codebase.models.graph import CodebaseGraph, SnapshotState
from temporal_codebase.models.snapshot import Snapshot, Verbosity
from datetime import datetime, timezone


# ---------------------------------------------------------------------------
# EntityId
# ---------------------------------------------------------------------------

class TestEntityId:
    def test_new_is_unique(self):
        a = EntityId.new()
        b = EntityId.new()
        assert a != b

    def test_round_trip(self):
        eid = EntityId.new()
        assert EntityId.from_str(str(eid)) == eid

    def test_is_string(self):
        eid = EntityId.new()
        assert isinstance(eid, str)


# ---------------------------------------------------------------------------
# Entity
# ---------------------------------------------------------------------------

class TestEntity:
    def test_make_file(self):
        e = Entity.make_file("src/main.py", content_hash="abc")
        assert e.type == EntityType.FILE
        assert e.path == "src/main.py"
        assert e.name == "main.py"
        assert e.content_hash == "abc"

    def test_make_folder(self):
        e = Entity.make_folder("src")
        assert e.type == EntityType.FOLDER
        assert e.path == "src/"  # trailing slash normalised
        assert e.name == "src"
        assert e.content_hash is None

    def test_is_file_is_folder(self):
        f = Entity.make_file("README.md")
        d = Entity.make_folder("docs")
        assert f.is_file() and not f.is_folder()
        assert d.is_folder() and not d.is_file()

    def test_serialisation_round_trip(self):
        e = Entity.make_file("src/utils.py", content_hash="hash123")
        e2 = Entity.from_dict(e.to_dict())
        assert e.id == e2.id
        assert e.type == e2.type
        assert e.path == e2.path
        assert e.content_hash == e2.content_hash

    def test_stable_id_across_construction(self):
        eid = EntityId.new()
        e = Entity.make_file("a.py", entity_id=eid)
        assert e.id == eid


# ---------------------------------------------------------------------------
# Snapshot
# ---------------------------------------------------------------------------

class TestSnapshot:
    def test_basic_attributes(self):
        ts = datetime(2024, 1, 1, tzinfo=timezone.utc)
        s = Snapshot(id="s1", label="S1", timestamp=ts, parent_ids=[], branch="main")
        assert s.id == "s1"
        assert s.branch == "main"

    def test_serialisation_round_trip(self):
        ts = datetime(2024, 6, 15, tzinfo=timezone.utc)
        s = Snapshot(id="s2", label="S2", timestamp=ts, parent_ids=["s1"], branch="feature")
        s2 = Snapshot.from_dict(s.to_dict())
        assert s.id == s2.id
        assert s.parent_ids == s2.parent_ids
        assert s.timestamp == s2.timestamp


# ---------------------------------------------------------------------------
# CodebaseGraph
# ---------------------------------------------------------------------------

class TestCodebaseGraph:
    def _make_graph(self):
        g = CodebaseGraph()
        root = Entity.make_folder("src")
        f1 = Entity.make_file("src/main.py", content_hash="h1")
        f2 = Entity.make_file("src/utils.py", content_hash="h2")
        g.add_contains(root, f1)
        g.add_contains(root, f2)
        return g, root, f1, f2

    def test_add_entities(self):
        g, root, f1, f2 = self._make_graph()
        assert len(g) == 3

    def test_get_entity_by_path(self):
        g, root, f1, f2 = self._make_graph()
        found = g.get_entity_by_path("src/main.py")
        assert found is not None
        assert found.id == f1.id

    def test_get_children(self):
        g, root, f1, f2 = self._make_graph()
        children = g.get_children(root.id)
        assert len(children) == 2
        paths = {c.path for c in children}
        assert paths == {"src/main.py", "src/utils.py"}

    def test_get_parent(self):
        g, root, f1, f2 = self._make_graph()
        parent = g.get_parent(f1.id)
        assert parent is not None
        assert parent.id == root.id

    def test_all_files(self):
        g, root, f1, f2 = self._make_graph()
        files = list(g.all_files())
        assert len(files) == 2

    def test_all_folders(self):
        g, root, f1, f2 = self._make_graph()
        folders = list(g.all_folders())
        assert len(folders) == 1
        assert folders[0].id == root.id

    def test_pretty_print_non_empty(self):
        g, root, f1, f2 = self._make_graph()
        output = g.pretty_print()
        assert "src/" in output
        assert "main.py" in output

    def test_serialisation_round_trip(self):
        g, root, f1, f2 = self._make_graph()
        d = g.to_dict()
        g2 = CodebaseGraph.from_dict(d)
        assert len(g2) == len(g)
        found = g2.get_entity_by_path("src/utils.py")
        assert found is not None
