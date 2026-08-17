"""
REST API blueprint.

All routes are prefixed with /api and return JSON.

Routes
------
GET  /api/snapshots              List of all snapshots in topological order.
GET  /api/snapshot/<id>          Snapshot entities + CONTAINS edges.
GET  /api/diff/<from>/<to>       Structural diff between two snapshots.
GET  /api/evolution              All evolution events (optional ?from=&to= filter).
POST /api/bubble                 Define and track a bubble across snapshots.
"""

from __future__ import annotations

from flask import Blueprint, current_app, jsonify, request

from temporal_codebase.analysis.comparator import V1Comparator
from temporal_codebase.analysis.evolution_engine import EvolutionEngine
from temporal_codebase.analysis.lineage_resolver import LineageResolver
from temporal_codebase.io.snapshot_loader import SnapshotLoader
from temporal_codebase.models.bubble import Bubble, BubbleTracker
from temporal_codebase.models.graph import SnapshotState
from temporal_codebase.models.lineage import LineageGraph
from temporal_codebase.vcs.history import GitHistoryGraph

api = Blueprint("api", __name__, url_prefix="/api")


# ---------------------------------------------------------------------------
# Shared helpers
# ---------------------------------------------------------------------------

_STATES_CACHE = None
_PIPELINE_CACHE = None

def _get_states() -> dict[str, SnapshotState]:
    global _STATES_CACHE
    if _STATES_CACHE is not None:
        return _STATES_CACHE
        
    data_dir = current_app.config["DATA_DIR"]
    states_list = SnapshotLoader.load_experiment(data_dir)
    _STATES_CACHE = {s.snapshot.id: s for s in states_list}
    return _STATES_CACHE


def _get_ordered_ids(states: dict[str, SnapshotState]) -> list[str]:
    history = GitHistoryGraph()
    for state in states.values():
        history.add_snapshot(state.snapshot)
    return [s.id for s in history.topological_order()]


def _run_pipeline(states: dict, ordered_ids: list[str]):
    """Run the full comparator → lineage → evolution pipeline over the history."""
    global _PIPELINE_CACHE
    if _PIPELINE_CACHE is not None:
        return _PIPELINE_CACHE
        
    comparator = V1Comparator()
    resolver = LineageResolver()
    engine = EvolutionEngine()

    combined_lineage = LineageGraph()
    all_events = []
    diffs: dict = {}

    for i in range(len(ordered_ids) - 1):
        sid_a, sid_b = ordered_ids[i], ordered_ids[i + 1]
        if sid_a not in states or sid_b not in states:
            continue

        diff = comparator.compare(states[sid_a].graph, states[sid_b].graph, sid_a, sid_b)
        lineage = resolver.resolve(diff, states[sid_a].graph, states[sid_b].graph)

        for link in lineage.all_links():
            combined_lineage.add_link(link)

        events = engine.derive_events(diff, lineage)
        all_events.extend(events)
        diffs[(sid_a, sid_b)] = (diff, lineage)

    _PIPELINE_CACHE = (diffs, combined_lineage, all_events)
    return _PIPELINE_CACHE


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------

@api.get("/snapshots")
def list_snapshots():
    limit = request.args.get("limit", default=50, type=int)
    offset = request.args.get("offset", default=0, type=int)

    states = _get_states()
    ordered_ids = _get_ordered_ids(states)
    total = len(ordered_ids)

    page_ids = ordered_ids[offset : offset + limit] if limit > 0 else ordered_ids
    
    result = []
    for sid in page_ids:
        state = states[sid]
        snap = state.snapshot
        result.append({
            "id": snap.id,
            "label": snap.label,
            "timestamp": snap.timestamp.isoformat(),
            "branch": snap.branch,
            "parent_ids": snap.parent_ids,
            "entity_count": len(state.graph),
            "file_count": sum(1 for _ in state.graph.all_files()),
            "folder_count": sum(1 for _ in state.graph.all_folders()),
        })
    return jsonify({
        "snapshots": result, 
        "ordered_ids": page_ids,
        "pagination": {"total": total, "limit": limit, "offset": offset}
    })


@api.get("/snapshot/<snap_id>")
def get_snapshot(snap_id: str):
    states = _get_states()
    if snap_id not in states:
        return jsonify({"error": f"Unknown snapshot: {snap_id}"}), 404

    state = states[snap_id]
    entities = [e.to_dict() for e in state.graph.all_entities()]
    edges = []
    for entity in state.graph.all_entities():
        for child in state.graph.get_children(entity.id):
            edges.append({"parent": str(entity.id), "child": str(child.id)})

    return jsonify({
        "snapshot": state.snapshot.to_dict(),
        "entities": entities,
        "edges": edges,
        "verbosity": state.verbosity.value,
    })


@api.get("/diff/<snap_from>/<snap_to>")
def get_diff(snap_from: str, snap_to: str):
    states = _get_states()
    for sid in (snap_from, snap_to):
        if sid not in states:
            return jsonify({"error": f"Unknown snapshot: {sid}"}), 404

    comparator = V1Comparator()
    resolver = LineageResolver()
    diff = comparator.compare(states[snap_from].graph, states[snap_to].graph, snap_from, snap_to)
    lineage = resolver.resolve(diff, states[snap_from].graph, states[snap_to].graph)

    # Annotate path_changes with resolved lineage type.
    path_changes = []
    for pair in diff.path_changes:
        link_type = "CANDIDATE"
        for link in lineage.all_links():
            if str(link.from_entity) == str(pair.entity_a.id):
                link_type = link.rel_type.value
                break
        path_changes.append({
            "from": pair.entity_a.to_dict(),
            "to": pair.entity_b.to_dict(),
            "confidence": pair.confidence,
            "name_match": pair.name_match,
            "hash_match": pair.hash_match,
            "type": link_type,
        })

    # Also collect definitive MOVED/RENAMED links from same-ID detection.
    definitive_moves = []
    for link in lineage.all_links():
        if link.rel_type.value in ("MOVED", "RENAMED"):
            from_entity = states[snap_from].graph.get_entity(link.from_entity)
            to_entity = states[snap_to].graph.get_entity(link.to_entity)
            if from_entity and to_entity:
                # Only include if not already in path_changes.
                already = any(
                    str(p["from"]["id"]) == str(link.from_entity) for p in path_changes
                )
                if not already:
                    definitive_moves.append({
                        "from": from_entity.to_dict(),
                        "to": to_entity.to_dict(),
                        "confidence": link.confidence,
                        "name_match": from_entity.name == to_entity.name,
                        "hash_match": from_entity.content_hash == to_entity.content_hash,
                        "type": link.rel_type.value,
                    })

    all_moves = definitive_moves + path_changes

    return jsonify({
        "snapshot_from": snap_from,
        "snapshot_to": snap_to,
        "summary": {
            "added": len(diff.added_paths),
            "removed": len(diff.removed_paths),
            "content_changed": len(diff.content_changed),
            "unchanged": len(diff.unchanged),
            "path_changes": len(all_moves),
        },
        "added": [e.to_dict() for e in diff.added_paths],
        "removed": [e.to_dict() for e in diff.removed_paths],
        "content_changed": [
            {"from": ea.to_dict(), "to": eb.to_dict()}
            for ea, eb in diff.content_changed
        ],
        "unchanged": [e.to_dict() for e in diff.unchanged],
        "path_changes": all_moves,
    })


@api.get("/evolution")
def get_evolution():
    limit = request.args.get("limit", default=50, type=int)
    offset = request.args.get("offset", default=0, type=int)

    states = _get_states()
    ordered_ids = _get_ordered_ids(states)
    _, _, all_events = _run_pipeline(states, ordered_ids)

    filtered = []
    if limit > 0:
        page_ids = set(ordered_ids[offset : offset + limit])
        filtered = [evt.to_dict() for evt in all_events if evt.snapshot_from in page_ids and evt.snapshot_to in page_ids]
    else:
        snap_from = request.args.get("from")
        snap_to = request.args.get("to")
        for evt in all_events:
            if snap_from and evt.snapshot_from != snap_from:
                continue
            if snap_to and evt.snapshot_to != snap_to:
                continue
            filtered.append(evt.to_dict())

    return jsonify({"events": filtered})


@api.post("/bubble")
def track_bubble():
    data = request.get_json(force=True)
    name = data.get("name", "Unnamed")
    paths = data.get("paths", [])

    states = _get_states()
    ordered_ids = _get_ordered_ids(states)
    _, combined_lineage, _ = _run_pipeline(states, ordered_ids)

    bubble = Bubble.create(name=name)
    tracker = BubbleTracker(bubble)

    seed_ids: set = set()
    seed_snap_id: str | None = None
    path_info = []

    for path in paths:
        path = path.strip()
        if not path:
            continue
        for snap_id in ordered_ids:
            entity = states[snap_id].graph.get_entity_by_path(path)
            if entity:
                seed_ids.add(entity.id)
                seed_snap_id = seed_snap_id or snap_id
                path_info.append({"path": path, "snapshot": snap_id, "entity_id": str(entity.id)})
                break

    if not seed_snap_id:
        return jsonify({"error": "No entities found for the given paths"}), 404

    tracker.seed(seed_snap_id, seed_ids)
    tracker.propagate(combined_lineage, ordered_ids)

    membership = {}
    for snap_id in ordered_ids:
        members = tracker.membership.get_members(bubble.id, snap_id)
        membership[snap_id] = []
        for eid in members:
            entity = states[snap_id].graph.get_entity(eid)
            if entity:
                membership[snap_id].append(entity.to_dict())

    return jsonify({
        "bubble": bubble.to_dict(),
        "seeded_paths": path_info,
        "membership": membership,
        "ordered_ids": ordered_ids,
    })


# ---------------------------------------------------------------------------
# Graph endpoints
# ---------------------------------------------------------------------------

@api.get("/graph/snapshot/<snap_id>")
def graph_snapshot(snap_id: str):
    states = _get_states()
    if snap_id not in states:
        return jsonify({"error": f"Unknown snapshot: {snap_id}"}), 404

    state = states[snap_id]
    entities = list(state.graph.all_entities())

    by_id: dict = {str(e.id): {
        "id": str(e.id), "name": e.name, "path": e.path,
        "type": e.type.value, "content_hash": e.content_hash, "children": [],
    } for e in entities}

    child_ids: set = set()
    for entity in entities:
        for child in state.graph.get_children(entity.id):
            pid, cid = str(entity.id), str(child.id)
            if pid in by_id and cid in by_id:
                by_id[pid]["children"].append(by_id[cid])
                child_ids.add(cid)

    roots = [by_id[str(e.id)] for e in entities if str(e.id) not in child_ids]
    root = roots[0] if len(roots) == 1 else {
        "id": "__root__", "name": state.snapshot.label, "path": "/",
        "type": "ROOT", "content_hash": None, "children": roots,
    }
    return jsonify({"root": root, "snapshot": state.snapshot.to_dict()})


@api.get("/graph/diff/<snap_from>/<snap_to>")
def graph_diff(snap_from: str, snap_to: str):
    states = _get_states()
    for sid in (snap_from, snap_to):
        if sid not in states:
            return jsonify({"error": f"Unknown snapshot: {sid}"}), 404

    comparator = V1Comparator()
    resolver = LineageResolver()
    diff = comparator.compare(states[snap_from].graph, states[snap_to].graph, snap_from, snap_to)
    lineage = resolver.resolve(diff, states[snap_from].graph, states[snap_to].graph)

    removed_ids      = {str(e.id) for e in diff.removed_paths}
    added_ids        = {str(e.id) for e in diff.added_paths}
    changed_from_ids = {str(ea.id) for ea, _ in diff.content_changed}
    changed_to_ids   = {str(eb.id) for _, eb in diff.content_changed}

    moved_from: dict = {}
    moved_to:   dict = {}
    link_types: dict = {}
    for link in lineage.all_links():
        if link.rel_type.value in ("MOVED", "RENAMED"):
            fid, tid = str(link.from_entity), str(link.to_entity)
            moved_from[fid] = tid
            moved_to[tid]   = fid
            link_types[(fid, tid)] = link.rel_type.value

    nodes: list = []
    for e in states[snap_from].graph.all_entities():
        eid = str(e.id)
        ltype = link_types.get((eid, moved_from.get(eid, "")), "MOVED")
        if eid in moved_from:          change = f"{ltype}_FROM"
        elif eid in removed_ids:       change = "REMOVED"
        elif eid in changed_from_ids:  change = "MODIFIED"
        else:                          change = "UNCHANGED"
        nodes.append({**e.to_dict(), "side": "from", "snap": snap_from, "change": change, "node_id": f"from:{eid}"})

    for e in states[snap_to].graph.all_entities():
        eid = str(e.id)
        ltype = link_types.get((moved_to.get(eid, ""), eid), "MOVED")
        if eid in moved_to:           change = f"{ltype}_TO"
        elif eid in added_ids:        change = "ADDED"
        elif eid in changed_to_ids:   change = "MODIFIED"
        else:                         change = "UNCHANGED"
        nodes.append({**e.to_dict(), "side": "to", "snap": snap_to, "change": change, "node_id": f"to:{eid}"})

    links: list = [{"source": f"from:{fid}", "target": f"to:{tid}", "type": ltype} for (fid, tid), ltype in link_types.items()]

    return jsonify({
        "snapshot_from": snap_from, "snapshot_to": snap_to,
        "nodes": nodes, "links": links,
        "summary": {
            "added": len(diff.added_paths), "removed": len(diff.removed_paths),
            "content_changed": len(diff.content_changed),
            "unchanged": len(diff.unchanged), "moves": len(links),
        },
    })


@api.get("/graph/lineage")
def graph_lineage():
    limit = request.args.get("limit", default=50, type=int)
    offset = request.args.get("offset", default=0, type=int)

    states = _get_states()
    ordered_ids = _get_ordered_ids(states)
    _, combined_lineage, _ = _run_pipeline(states, ordered_ids)

    page_ids = ordered_ids[offset : offset + limit] if limit > 0 else ordered_ids
    page_id_set = set(page_ids)

    nodes: list = []
    node_key: dict = {}

    for snap_idx, snap_id in enumerate(page_ids):
        for entity in states[snap_id].graph.all_entities():
            eid = str(entity.id)
            key = f"{snap_id}:{eid}"
            node_key[(snap_id, eid)] = key
            nodes.append({
                "id": key, "entity_id": eid,
                "path": entity.path, "name": entity.name,
                "type": entity.type.value, "content_hash": entity.content_hash,
                "snapshot": snap_id, "snap_index": snap_idx,
            })

    links: list = []
    for link in combined_lineage.all_links():
        if link.from_snapshot in page_id_set and link.to_snapshot in page_id_set:
            src = node_key.get((link.from_snapshot, str(link.from_entity)))
            tgt = node_key.get((link.to_snapshot, str(link.to_entity)))
            if src and tgt:
                links.append({"source": src, "target": tgt, "type": link.rel_type.value, "confidence": link.confidence})

    return jsonify({
        "nodes": nodes, "links": links, "ordered_ids": page_ids,
        "snapshots": [{"id": sid, "label": states[sid].snapshot.label} for sid in page_ids],
    })
