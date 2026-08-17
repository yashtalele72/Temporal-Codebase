"""
Temporal Codebase Evolution — CLI entrypoint (Windows UTF-8 safe).

Temporal Codebase Evolution — CLI entrypoint.

Usage
-----
    temporal snapshot show <id>
    temporal snapshot list
    temporal diff <snap_from> <snap_to>
    temporal lineage show <entity_id>
    temporal evolution show [--from <snap_id>] [--to <snap_id>]
    temporal bubble define <name> <path1> [<path2> ...]
    temporal bubble track <name>

All commands default to the experiment data in ``data/experiment_v1/``.
Use ``--data <path>`` to point at a different snapshot directory.
"""

from __future__ import annotations

import argparse
import io
import os
import sys
# Force UTF-8 output on Windows so emoji print without UnicodeEncodeError.
if sys.stdout.encoding and sys.stdout.encoding.lower() not in ("utf-8", "utf8"):
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
from typing import Dict, List, Optional

from temporal_codebase.analysis.comparator import V1Comparator
from temporal_codebase.analysis.evolution_engine import EvolutionEngine
from temporal_codebase.analysis.lineage_resolver import LineageResolver
from temporal_codebase.io.snapshot_loader import SnapshotLoader
from temporal_codebase.models.bubble import Bubble, BubbleTracker
from temporal_codebase.models.entity import EntityId
from temporal_codebase.models.graph import SnapshotState
from temporal_codebase.models.lineage import LineageGraph
from temporal_codebase.vcs.history import GitHistoryGraph


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _default_data_dir() -> str:
    """Locate the experiment data relative to this file or CWD."""
    candidates = [
        os.path.join(os.getcwd(), "data", "experiment_v1"),
        os.path.join(os.path.dirname(__file__), "..", "..", "..", "..", "data", "experiment_v1"),
    ]
    for c in candidates:
        if os.path.isdir(c):
            return os.path.abspath(c)
    return os.path.join(os.getcwd(), "data", "experiment_v1")


def _load_states(data_dir: str) -> Dict[str, SnapshotState]:
    states = SnapshotLoader.load_experiment(data_dir)
    return {s.snapshot.id: s for s in states}


def _build_history(states: Dict[str, SnapshotState]) -> GitHistoryGraph:
    history = GitHistoryGraph()
    for state in states.values():
        history.add_snapshot(state.snapshot)
    return history


def _run_pipeline(
    states: Dict[str, SnapshotState],
    ordered_ids: List[str],
) -> tuple:
    """
    Run the full V1 pipeline over *ordered_ids* and return
    (all_diffs, combined_lineage, all_events).
    """
    comparator = V1Comparator()
    resolver = LineageResolver()
    engine = EvolutionEngine()

    combined_lineage = LineageGraph()
    all_events = []
    all_diffs = []

    for i in range(len(ordered_ids) - 1):
        sid_a = ordered_ids[i]
        sid_b = ordered_ids[i + 1]

        if sid_a not in states or sid_b not in states:
            continue

        state_a = states[sid_a]
        state_b = states[sid_b]

        diff = comparator.compare(
            state_a.graph, state_b.graph,
            snap_from=sid_a, snap_to=sid_b,
        )
        all_diffs.append(diff)

        lineage = resolver.resolve(diff, state_a.graph, state_b.graph)

        # Accumulate into combined lineage.
        for link in lineage.all_links():
            combined_lineage.add_link(link)

        events = engine.derive_events(diff, lineage)
        all_events.extend(events)

    return all_diffs, combined_lineage, all_events


# ---------------------------------------------------------------------------
# Sub-commands
# ---------------------------------------------------------------------------

def cmd_snapshot_list(args: argparse.Namespace, states: Dict[str, SnapshotState]) -> None:
    history = _build_history(states)
    print("\n[Snapshots] (topological order)\n" + "-" * 40)
    for snap in history.topological_order():
        parents = f"  parents={snap.parent_ids}" if snap.parent_ids else ""
        branch = f"  [{snap.branch}]" if snap.branch else ""
        print(f"  {snap.label} ({snap.id}){branch}{parents}")
    print()


def cmd_snapshot_show(args: argparse.Namespace, states: Dict[str, SnapshotState]) -> None:
    snap_id = args.id
    if snap_id not in states:
        print(f"[error] Unknown snapshot id: {snap_id!r}")
        print(f"  Available: {list(states.keys())}")
        sys.exit(1)
    state = states[snap_id]
    snap = state.snapshot
    print(f"\n[Snapshot] {snap.label} ({snap.id})  [{snap.branch}]  {snap.timestamp.date()}")
    print(f"  Parents: {snap.parent_ids or '(root)'}")
    print(f"  Entities: {len(state.graph)}")
    print()
    print(state.graph.pretty_print())
    print()


def cmd_diff(args: argparse.Namespace, states: Dict[str, SnapshotState]) -> None:
    sid_a, sid_b = args.snap_from, args.snap_to
    for sid in (sid_a, sid_b):
        if sid not in states:
            print(f"[error] Unknown snapshot id: {sid!r}")
            sys.exit(1)

    comparator = V1Comparator()
    diff = comparator.compare(
        states[sid_a].graph, states[sid_b].graph,
        snap_from=sid_a, snap_to=sid_b,
    )
    print(f"\n[Diff] {sid_a} -> {sid_b}\n" + "-" * 40)
    print(diff.summary())

    if diff.added_paths:
        print("\n  [+] Added:")
        for e in diff.added_paths:
            print(f"    + {e.path}")

    if diff.removed_paths:
        print("\n  [-] Removed:")
        for e in diff.removed_paths:
            print(f"    - {e.path}")

    if diff.content_changed:
        print("\n  [~] Content changed:")
        for ea, eb in diff.content_changed:
            print(f"    ~ {ea.path}  ({ea.content_hash} → {eb.content_hash})")

    if diff.path_changes:
        print("\n  [>>] Rename/Move candidates:")
        for pair in diff.path_changes:
            tag = "RENAMED" if pair.name_match and not pair.hash_match else (
                "HASH-MATCH" if pair.hash_match else "CANDIDATE"
            )
            print(f"    {pair.entity_a.path} → {pair.entity_b.path}  [{tag}  conf={pair.confidence:.2f}]")
    print()


def cmd_lineage_show(args: argparse.Namespace, states: Dict[str, SnapshotState]) -> None:
    history = _build_history(states)
    ordered_ids = [s.id for s in history.topological_order()]
    _, combined_lineage, _ = _run_pipeline(states, ordered_ids)

    entity_id = EntityId.from_str(args.entity_id)
    print(f"\n[Lineage] entity {str(entity_id)[:8]}...\n" + "-" * 40)
    found = False
    for link in combined_lineage.all_links():
        if str(link.from_entity) == str(entity_id) or str(link.to_entity) == str(entity_id):
            print(
                f"  {link.from_snapshot}:{str(link.from_entity)[:8]}... "
                f"--[{link.rel_type.value} {link.confidence:.2f}]--> "
                f"{link.to_snapshot}:{str(link.to_entity)[:8]}..."
            )
            found = True
    if not found:
        print(f"  (No lineage links found for entity {args.entity_id})")
    print()


def cmd_evolution_show(args: argparse.Namespace, states: Dict[str, SnapshotState]) -> None:
    history = _build_history(states)
    ordered_ids = [s.id for s in history.topological_order()]
    _, _, all_events = _run_pipeline(states, ordered_ids)

    snap_from = getattr(args, "from_snap", None)
    snap_to = getattr(args, "to_snap", None)

    if snap_from:
        all_events = [e for e in all_events if e.snapshot_from == snap_from]
    if snap_to:
        all_events = [e for e in all_events if e.snapshot_to == snap_to]

    icons = {
        "ADDED": "[+]",
        "REMOVED": "[-]",
        "MODIFIED": "[~]",
        "RENAMED": "[R]",
        "MOVED": "[M]",
        "SPLIT": "[S]",
        "MERGED": "[G]",
        "REFACTORED": "[F]",
    }

    print(f"\n[Evolution] {len(all_events)} events\n" + "-" * 40)
    for evt in all_events:
        icon = icons.get(evt.event_type.value, " ")
        print(f"  {icon} [{evt.snapshot_from}->{evt.snapshot_to}] {evt.event_type.value}: {evt.description}")
    print()


def cmd_ingest(args: argparse.Namespace) -> None:
    """Ingest a Git repository into Temporal Codebase."""
    from temporal_codebase.cli.git_ingest import ingest_repository
    
    repo_path = os.path.abspath(args.repo_path)
    if not os.path.isdir(os.path.join(repo_path, ".git")):
        print(f"[error] Not a valid git repository: {repo_path}")
        sys.exit(1)
        
    ingest_repository(
        repo_path=repo_path,
        project_name=args.name,
        branch=args.branch,
        limit=args.limit
    )

def cmd_bubble_define(args: argparse.Namespace, states: Dict[str, SnapshotState]) -> None:
    """Define a bubble seeded with entities matching the given paths."""
    history = _build_history(states)
    ordered_ids = [s.id for s in history.topological_order()]

    bubble = Bubble.create(name=args.name)
    seed_ids = set()
    seed_snap_id: Optional[str] = None

    # Search all snapshots (in order) for the requested paths.
    for path in args.paths:
        found = False
        for snap_id in ordered_ids:
            state = states[snap_id]
            entity = state.graph.get_entity_by_path(path)
            if entity:
                seed_ids.add(entity.id)
                seed_snap_id = seed_snap_id or snap_id
                print(f"  Seeded: {path} -> entity {str(entity.id)[:8]}... (in {snap_id})")
                found = True
                break
        if not found:
            print(f"  [warn] Path not found in any snapshot: {path!r}")

    if not seed_snap_id:
        print("  [error] No seed entities found.")
        return

    tracker = BubbleTracker(bubble)
    tracker.seed(seed_snap_id, seed_ids)

    _, combined_lineage, _ = _run_pipeline(states, ordered_ids)
    tracker.propagate(combined_lineage, ordered_ids)

    print(f"\n[Bubble] {args.name!r}\n" + "-" * 40)
    print(tracker.report(ordered_ids))
    print()


def cmd_bubble_track(args: argparse.Namespace, states: Dict[str, SnapshotState]) -> None:
    print("[info] Use 'bubble define' to track a bubble interactively.")
    print("       Persistent bubble storage is a future feature.")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="temporal",
        description="Temporal Codebase Evolution — V1",
    )
    parser.add_argument(
        "--data",
        metavar="DIR",
        default=None,
        help="Path to snapshot data directory (default: data/experiment_v1/)",
    )

    sub = parser.add_subparsers(dest="command", required=True)

    # --- snapshot ---
    snap_p = sub.add_parser("snapshot", help="Snapshot commands")
    snap_sub = snap_p.add_subparsers(dest="snap_command", required=True)
    snap_sub.add_parser("list", help="List all snapshots")
    snap_show = snap_sub.add_parser("show", help="Show a snapshot's graph")
    snap_show.add_argument("id", help="Snapshot id (e.g. s1)")

    # --- diff ---
    diff_p = sub.add_parser("diff", help="Structural diff between two snapshots")
    diff_p.add_argument("snap_from", help="Source snapshot id")
    diff_p.add_argument("snap_to", help="Destination snapshot id")

    # --- lineage ---
    lin_p = sub.add_parser("lineage", help="Lineage commands")
    lin_sub = lin_p.add_subparsers(dest="lin_command", required=True)
    lin_show = lin_sub.add_parser("show", help="Show lineage for an entity")
    lin_show.add_argument("entity_id", help="Entity UUID")

    # --- evolution ---
    evo_p = sub.add_parser("evolution", help="Evolution event commands")
    evo_sub = evo_p.add_subparsers(dest="evo_command", required=True)
    evo_show = evo_sub.add_parser("show", help="Show all evolution events")
    evo_show.add_argument("--from", dest="from_snap", metavar="SNAP", default=None)
    evo_show.add_argument("--to", dest="to_snap", metavar="SNAP", default=None)

    # --- bubble ---
    bub_p = sub.add_parser("bubble", help="Bubble commands")
    bub_sub = bub_p.add_subparsers(dest="bub_command", required=True)
    bub_def = bub_sub.add_parser("define", help="Define and track a bubble")
    bub_def.add_argument("name", help="Bubble name (e.g. Payment)")
    bub_def.add_argument("paths", nargs="+", help="Seed entity paths in the first snapshot")

    # --- ingest ---
    ingest_p = sub.add_parser("ingest", help="Ingest a Git repository using zero-checkout `git ls-tree`.")
    ingest_p.add_argument("repo_path", help="Path to the Git repository")
    ingest_p.add_argument("--name", required=True, help="Name of the project (data will be saved to data/<name>/)")
    ingest_p.add_argument("--branch", default="HEAD", help="Branch to ingest (default: HEAD)")
    ingest_p.add_argument("--limit", type=int, default=0, help="Limit to N most recent commits (0 = all)")

    # --- serve ---
    serve_p = sub.add_parser("serve", help="Launch the visual web UI")
    serve_p.add_argument("--port", type=int, default=5000, help="Port to listen on (default: 5000)")
    serve_p.add_argument("--no-browser", action="store_true", help="Do not open a browser automatically")

    return parser


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()

    if args.command == "ingest":
        cmd_ingest(args)
        sys.exit(0)

    data_dir = args.data or _default_data_dir()

    if not os.path.isdir(data_dir):
        print(f"[error] Data directory not found: {data_dir!r}")
        print("  Run from the project root or use --data <path>")
        sys.exit(1)

    states = _load_states(data_dir)

    if args.command == "snapshot":
        if args.snap_command == "list":
            cmd_snapshot_list(args, states)
        elif args.snap_command == "show":
            cmd_snapshot_show(args, states)

    elif args.command == "diff":
        cmd_diff(args, states)

    elif args.command == "lineage":
        if args.lin_command == "show":
            cmd_lineage_show(args, states)

    elif args.command == "evolution":
        if args.evo_command == "show":
            cmd_evolution_show(args, states)

    elif args.command == "bubble":
        if args.bub_command == "define":
            cmd_bubble_define(args, states)
        elif args.bub_command == "track":
            cmd_bubble_track(args, states)

    elif args.command == "serve":
        from temporal_codebase.server.app import serve
        serve(
            data_dir=data_dir,
            port=args.port,
            open_browser=not args.no_browser,
        )


if __name__ == "__main__":
    main()
