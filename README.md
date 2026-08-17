# Temporal Codebase Evolution

> A system for understanding how a software repository evolves over time.

## Concept

```
Repository → Git History → Snapshots → Codebase Graph → Entity Lineage → Changes → Evolution → Bubble Views
```

Three orthogonal concepts:

| Concept | Question |
|---------|----------|
| **Snapshot** | *When* — a point-in-time state |
| **Verbosity** | *How deep* — folders (V1) → functions (V2) → classes (V3) → AST (V4) |
| **Bubble** | *Where* — a persistent area of interest, survives renames/moves |

## Current Scope: V1

V1 understands only **folders and files**. No AST, no embeddings, no graph database.

The experiment uses 5 artificially constructed snapshots (`S1`–`S5`) that progressively introduce:

| Snapshot | Events |
|----------|--------|
| S1 | Initial state: `src/`, `src/main.py`, `src/utils.py`, `README.md` |
| S2 | **Added** `src/helpers/` folder, `formatting.py`, `payment.py` |
| S3 | `payment.py` **moved** to `src/services/payment.py`; `main.py` **modified** |
| S4 | `payment.py` **split** into `card_payment.py` + `bank_payment.py` |
| S5 | `utils.py` + `helpers/` **merged** into `src/core/`; `main.py` modified |

## Installation

```bash
pip install -e ".[dev]"
# or with uv:
uv pip install -e ".[dev]"
```

## CLI Usage

```bash
# List all snapshots
temporal snapshot list

# Show the codebase graph at S3
temporal snapshot show s3

# Structural diff between S2 and S3
temporal diff s2 s3

# Show all evolution events across the history
temporal evolution show

# Show evolution events for a specific transition
temporal evolution show --from s3 --to s4

# Track a Bubble (Payment) across all snapshots
temporal bubble define Payment src/payment.py

# Custom data directory
temporal --data path/to/snapshots snapshot list
```

## Architecture

```
src/temporal_codebase/
├── models/
│   ├── entity.py          # Entity (File/Folder) with stable EntityId
│   ├── snapshot.py        # Snapshot + Verbosity
│   ├── graph.py           # CodebaseGraph (networkx) + SnapshotState
│   ├── lineage.py         # LineageGraph — typed identity links across snapshots
│   ├── evolution.py       # EvolutionEvent — semantic change events
│   └── bubble.py          # Bubble + BubbleTracker
├── vcs/
│   └── history.py         # GitHistoryGraph — VCS DAG (separate from code graph)
├── analysis/
│   ├── comparator.py      # V1Comparator — structural diff
│   ├── lineage_resolver.py# Identity engine — SAME/RENAMED/MOVED/SPLIT/MERGED
│   └── evolution_engine.py# Converts diff+lineage → EvolutionEvents
├── io/
│   └── snapshot_loader.py # Load/save SnapshotState from JSON
└── cli/
    └── main.py            # CLI entrypoint
```

### Key Design Principles

1. **Path ≠ Identity** — `EntityId` is a stable UUID; paths are snapshot-local.
2. **Two separate graphs** — Git history DAG vs. Code Evolution graph.
3. **Verbosity is an orthogonal view** — S2 V1 and S2 V2 share the same underlying state.
4. **Bubble = logical subgraph** — not a directory filter; evolves with lineage.
5. **No premature complexity** — V1 has no AST, embeddings, or production DB.

## Tests

```bash
pytest tests/ -v
```

## Future: V2–V4

After V1 is validated, complexity can be introduced progressively:

```
V1 → folders/files  (current)
V2 → + functions
V3 → + classes/methods
V4 → + AST/semantic structure
```
