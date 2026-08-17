"""
Git repository ingestor using zero-checkout `git ls-tree`.
"""

import os
import subprocess
from datetime import datetime
from typing import List, Tuple

from temporal_codebase.models.entity import Entity, EntityId, EntityType
from temporal_codebase.models.graph import CodebaseGraph, SnapshotState
from temporal_codebase.models.snapshot import Snapshot, Verbosity
from temporal_codebase.io.snapshot_loader import SnapshotLoader

def _run_git(args: List[str], cwd: str) -> str:
    """Run a git command and return its stdout as a string. Exits if the command fails."""
    result = subprocess.run(
        ["git"] + args,
        cwd=cwd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace"
    )
    if result.returncode != 0:
        print(f"[error] Git command failed: git {' '.join(args)}")
        print(f"        {result.stderr.strip()}")
        import sys
        sys.exit(1)
    return result.stdout.strip()

def get_commit_history(repo_path: str, branch: str = "HEAD", limit: int = 0) -> List[Tuple[str, str, str]]:
    """
    Returns a list of (commit_hash, timestamp, message) from oldest to newest.
    """
    # %H = commit hash, %cI = strict ISO 8601 format, %s = subject
    cmd = ["log", "--first-parent", "--reverse", "--pretty=format:%H|%cI|%s", branch]
    if limit > 0:
        # Since we want reverse order but limited to N most recent, we do
        # git log -n <limit> and then reverse the output in python.
        cmd = ["log", "--first-parent", f"-n{limit}", "--pretty=format:%H|%cI|%s", branch]
        
    out = _run_git(cmd, cwd=repo_path)
    if not out:
        return []
    
    commits = []
    for line in out.split("\n"):
        parts = line.split("|", 2)
        if len(parts) == 3:
            commits.append((parts[0], parts[1], parts[2]))
            
    if limit > 0:
        commits.reverse()
        
    return commits


def build_snapshot_state(repo_path: str, commit_hash: str, snap_id: str, label: str, timestamp_iso: str, branch: str, parent_ids: List[str]) -> SnapshotState:
    """
    Builds a SnapshotState by reading the git tree for `commit_hash`.
    Uses `git ls-tree -r` to get paths and object hashes without checking out the files.
    """
    # Get all blobs (files). Format: <mode> SP <type> SP <object> TAB <file>
    out = _run_git(["ls-tree", "-r", commit_hash], cwd=repo_path)
    
    graph = CodebaseGraph()
    folders = {}
    
    def get_or_create_folder(path: str) -> Entity:
        if path in folders:
            return folders[path]
        
        # Ensure path ends with /
        if not path.endswith("/"):
            path += "/"
            
        folder = Entity.make_folder(path)
        graph.add_entity(folder)
        folders[path] = folder
        
        # Recursively create parent folders
        parent_path = path.rstrip("/").rsplit("/", 1)
        if len(parent_path) > 1 and parent_path[0]:
            parent_folder = get_or_create_folder(parent_path[0])
            graph.add_contains(parent_folder, folder)
            
        return folder

    # Create root folder explicitly if not created yet
    root_folder = get_or_create_folder("/")
    
    if out:
        for line in out.split("\n"):
            # Format: 100644 blob e69de29bb2d1d6434b8b29ae775ad8c2e48c5391\tfile.txt
            parts = line.split("\t")
            if len(parts) != 2:
                continue
            meta, filepath = parts
            meta_parts = meta.split(" ")
            if len(meta_parts) != 3:
                continue
                
            obj_type = meta_parts[1]
            obj_hash = meta_parts[2]
            
            if obj_type != "blob":
                continue
                
            # Create file entity using the git object hash as our content_hash!
            file_entity = Entity.make_file(filepath, content_hash=obj_hash)
            graph.add_entity(file_entity)
            
            # Attach to parent folder
            parent_dir = filepath.rsplit("/", 1)[0] if "/" in filepath else "/"
            parent_folder = get_or_create_folder(parent_dir)
            graph.add_contains(parent_folder, file_entity)

    # Convert ISO 8601 string to datetime
    # Git output: 2024-08-16T20:30:11+05:30
    timestamp = datetime.fromisoformat(timestamp_iso)
    
    snapshot = Snapshot(
        id=snap_id,
        label=label,
        timestamp=timestamp,
        parent_ids=parent_ids,
        branch=branch
    )
    
    return SnapshotState(snapshot=snapshot, graph=graph, verbosity=Verbosity.V1)

def ingest_repository(repo_path: str, project_name: str, branch: str = "HEAD", limit: int = 0):
    """
    Walks the commit history and ingests snapshots into data/<project_name>/.
    """
    print(f"[Ingest] Discovering commits on branch '{branch}' in {repo_path}...")
    commits = get_commit_history(repo_path, branch, limit)
    
    if not commits:
        print(f"[error] No commits found for branch '{branch}'.")
        return
        
    print(f"[Ingest] Found {len(commits)} commits to process.")
    
    # Ensure data directory exists
    out_dir = os.path.join("data", project_name)
    os.makedirs(out_dir, exist_ok=True)
    
    prev_snap_id = None
    
    for i, (commit_hash, ts, msg) in enumerate(commits):
        snap_id = f"s{i+1}"
        label = f"[{commit_hash[:7]}] {msg[:30]}"
        parent_ids = [prev_snap_id] if prev_snap_id else []
        
        print(f"  Ingesting {snap_id}: {label}")
        
        state = build_snapshot_state(
            repo_path=repo_path,
            commit_hash=commit_hash,
            snap_id=snap_id,
            label=label,
            timestamp_iso=ts,
            branch=branch,
            parent_ids=parent_ids
        )
        
        out_file = os.path.join(out_dir, f"{snap_id}.json")
        SnapshotLoader.save_to_json(state, out_file)
        
        prev_snap_id = snap_id
        
    print(f"\n[Ingest] Successfully ingested {len(commits)} snapshots into '{out_dir}'.")
    print(f"         You can now view this project by running: temporal serve --data {out_dir}")
