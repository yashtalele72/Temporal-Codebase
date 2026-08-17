"""
Tests for Bubble, BubbleMembership, BubbleTracker.
"""

import pytest

from temporal_codebase.analysis.comparator import V1Comparator
from temporal_codebase.analysis.lineage_resolver import LineageResolver
from temporal_codebase.models.bubble import Bubble, BubbleMembership, BubbleTracker
from temporal_codebase.models.entity import Entity, EntityId
from temporal_codebase.models.graph import CodebaseGraph
from temporal_codebase.models.lineage import LineageGraph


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


class TestBubble:
    def test_create(self):
        b = Bubble.create("Payment", "Handles payment logic")
        assert b.name == "Payment"
        assert b.description == "Handles payment logic"
        assert b.id  # non-empty UUID string

    def test_serialisation_round_trip(self):
        b = Bubble.create("Auth")
        b2 = Bubble.from_dict(b.to_dict())
        assert b.id == b2.id
        assert b.name == b2.name


class TestBubbleMembership:
    def test_set_get(self):
        mem = BubbleMembership()
        eids = {EntityId.new(), EntityId.new()}
        mem.set_members("bubble1", "s1", eids)
        assert mem.get_members("bubble1", "s1") == eids

    def test_empty_if_not_set(self):
        mem = BubbleMembership()
        assert mem.get_members("bubble_x", "sx") == set()

    def test_all_snapshots_for_bubble(self):
        mem = BubbleMembership()
        mem.set_members("b1", "s1", {EntityId.new()})
        mem.set_members("b1", "s2", {EntityId.new()})
        mem.set_members("b2", "s1", {EntityId.new()})
        assert mem.all_snapshots_for_bubble("b1") == ["s1", "s2"]


class TestBubbleTracker:
    def test_tracks_entity_through_move(self):
        """
        A bubble seeded with 'src/payment.py' in s1 should follow the file
        when it moves to 'src/services/payment.py' in s2.
        """
        ga = _make_graph(("src/", "folder"), ("src/payment.py", "file", "hp"))
        gb = _make_graph(
            ("src/", "folder"),
            ("src/services/", "folder"),
            ("src/services/payment.py", "file", "hp"),
        )

        payment_s1 = ga.get_entity_by_path("src/payment.py")
        assert payment_s1 is not None

        diff = V1Comparator().compare(ga, gb, "s1", "s2")
        lineage = LineageResolver().resolve(diff, ga, gb)

        bubble = Bubble.create("Payment")
        tracker = BubbleTracker(bubble)
        tracker.seed("s1", {payment_s1.id})
        tracker.propagate(lineage, ["s1", "s2"])

        members_s1 = tracker.membership.get_members(bubble.id, "s1")
        members_s2 = tracker.membership.get_members(bubble.id, "s2")

        assert payment_s1.id in members_s1
        # After a MOVED link, the new entity should be in s2 membership.
        assert len(members_s2) == 1
        moved_entity = gb.get_entity_by_path("src/services/payment.py")
        assert moved_entity.id in members_s2

    def test_empty_membership_for_removed_entity(self):
        """An entity removed in s2 should leave the bubble empty at s2."""
        ga = _make_graph(("src/", "folder"), ("src/payment.py", "file", "hp"))
        gb = _make_graph(("src/", "folder"))

        payment = ga.get_entity_by_path("src/payment.py")
        diff = V1Comparator().compare(ga, gb, "s1", "s2")
        lineage = LineageResolver().resolve(diff, ga, gb)

        bubble = Bubble.create("Orphan")
        tracker = BubbleTracker(bubble)
        tracker.seed("s1", {payment.id})
        tracker.propagate(lineage, ["s1", "s2"])

        assert tracker.membership.get_members(bubble.id, "s2") == set()
