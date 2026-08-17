"""
Tests for V1Comparator.
"""

import pytest

from temporal_codebase.analysis.comparator import V1Comparator
from temporal_codebase.models.entity import Entity, EntityId
from temporal_codebase.models.graph import CodebaseGraph


def _make_graph(*specs) -> CodebaseGraph:
    """
    Build a CodebaseGraph from (path, type, hash) tuples.
    ``type`` is 'file' or 'folder'.
    Parent-child edges are inferred from path depth.
    """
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

    # Wire up CONTAINS edges based on path depth.
    for path, e in entities.items():
        # Find immediate parent.
        parts = path.rstrip("/").split("/")
        if len(parts) > 1:
            parent_path = "/".join(parts[:-1]) + "/"
            if parent_path in entities:
                g.add_contains(entities[parent_path], e)
    return g


class TestV1Comparator:
    def test_empty_graphs(self):
        cmp = V1Comparator()
        diff = cmp.compare(CodebaseGraph(), CodebaseGraph())
        assert diff.added_paths == []
        assert diff.removed_paths == []
        assert diff.content_changed == []
        assert diff.unchanged == []

    def test_added_entity(self):
        ga = _make_graph(("src/", "folder"), ("src/main.py", "file", "h1"))
        gb = _make_graph(
            ("src/", "folder"),
            ("src/main.py", "file", "h1"),
            ("src/utils.py", "file", "h2"),
        )
        diff = V1Comparator().compare(ga, gb)
        added_paths = {e.path for e in diff.added_paths}
        assert "src/utils.py" in added_paths

    def test_removed_entity(self):
        ga = _make_graph(("src/", "folder"), ("src/main.py", "file", "h1"), ("src/old.py", "file", "h9"))
        gb = _make_graph(("src/", "folder"), ("src/main.py", "file", "h1"))
        diff = V1Comparator().compare(ga, gb)
        removed_paths = {e.path for e in diff.removed_paths}
        assert "src/old.py" in removed_paths

    def test_content_changed(self):
        ga = _make_graph(("src/", "folder"), ("src/main.py", "file", "hash_v1"))
        gb = _make_graph(("src/", "folder"), ("src/main.py", "file", "hash_v2"))
        diff = V1Comparator().compare(ga, gb)
        assert len(diff.content_changed) == 1
        ea, eb = diff.content_changed[0]
        assert ea.path == "src/main.py"
        assert ea.content_hash == "hash_v1"
        assert eb.content_hash == "hash_v2"

    def test_unchanged(self):
        ga = _make_graph(("src/", "folder"), ("src/main.py", "file", "h1"))
        gb = _make_graph(("src/", "folder"), ("src/main.py", "file", "h1"))
        diff = V1Comparator().compare(ga, gb)
        assert len(diff.unchanged) == 2  # folder + file
        assert diff.added_paths == []
        assert diff.removed_paths == []

    def test_rename_candidate_same_name(self):
        """Rename: same filename, different folder."""
        ga = _make_graph(
            ("src/", "folder"),
            ("src/payment.py", "file", "hp"),
        )
        gb = _make_graph(
            ("src/", "folder"),
            ("src/services/", "folder"),
            ("src/services/payment.py", "file", "hp"),
        )
        diff = V1Comparator().compare(ga, gb)
        assert len(diff.path_changes) >= 1
        pair = diff.path_changes[0]
        assert pair.entity_a.path == "src/payment.py"
        assert pair.entity_b.path == "src/services/payment.py"
        assert pair.confidence >= V1Comparator.CANDIDATE_THRESHOLD

    def test_no_false_candidate_for_dissimilar_files(self):
        """Two files with different names and different hashes should not pair."""
        ga = _make_graph(("src/", "folder"), ("src/alpha.py", "file", "h_alpha"))
        gb = _make_graph(("src/", "folder"), ("src/omega.py", "file", "h_omega"))
        diff = V1Comparator().compare(ga, gb)
        # Neither name nor hash matches → confidence = 0 → no candidates.
        assert diff.path_changes == []
