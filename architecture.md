# Architecture --- Temporal Codebase Evolution

## 1. Architectural Goal

The architecture should represent software repositories as evolving
structures rather than treating Git commits as the final analytical
model.

The conceptual pipeline is:

``` text
Repository
    ↓
Git History
    ↓
Snapshots
    ↓
Codebase Graph
    ↓
Entity Identity / Lineage
    ↓
Changes
    ↓
Evolution
    ↓
Bubble / Analysis Views
```

Verbosity operates as an orthogonal depth/view concept.

------------------------------------------------------------------------

## 2. Major Conceptual Layers

### Layer 1 --- Version-Control History

Represents the source-control world:

``` text
Repository
├── Branches
├── Commits
└── Pull Requests / Merge Requests
```

Git history is a DAG.

It must support:

-   multiple branches
-   divergent histories
-   merge commits
-   multiple parents
-   potentially rebased or rewritten histories

This layer answers:

> **What happened in version control?**

------------------------------------------------------------------------

### Layer 2 --- Snapshot State

A Snapshot represents a codebase state at a point in history.

A simplified model:

``` text
Snapshot
├── identifier
├── timestamp
├── source commit
├── branch/context
└── parent snapshot(s)
```

A snapshot can have multiple parents in the presence of merges.

The snapshot is a state representation, not a PR/MR.

------------------------------------------------------------------------

### Layer 3 --- Codebase Graph

A snapshot contains a structural graph of entities and relationships.

At V1:

``` text
Repository
    │
    └── CONTAINS
          ↓
        Folder
          │
          └── CONTAINS
                ↓
              File
```

Future verbosity levels progressively add deeper entities.

### V1

``` text
Repository → Folder → File
```

### V2

``` text
Repository → Folder → File → Function
```

### V3

``` text
File → Class → Method
```

### V4

Potentially:

``` text
Function / Method
    ↓
AST
    ↓
Statements / Expressions / semantic structures
```

The exact structure of V3/V4 remains open.

------------------------------------------------------------------------

## 3. Verbosity as an Orthogonal View

Verbosity should conceptually be a lens over a snapshot.

``` text
                 Snapshot S2
                     │
          ┌──────────┼──────────┐
          ↓          ↓          ↓
         V1         V2         V3
      folders     +functions  +classes
```

This avoids treating:

``` text
S2 V1
S2 V2
S2 V3
```

as completely independent underlying states.

Instead:

> **S2 is the state; V1/V2/V3 determine how deeply it is observed or
> represented.**

Different verbosity levels may legitimately require different
change-detection techniques.

------------------------------------------------------------------------

## 4. Entity Identity / Lineage Layer

This layer is essential for temporal reasoning.

Path alone must not define identity.

Example:

``` text
S1:
payment.py

S2:
services/billing/payment_service.py
```

Possible interpretation:

``` text
Entity E42

S1 → payment.py
S2 → services/billing/payment_service.py
```

The lineage model must support:

### One-to-one

``` text
E1(S1) → E1(S2)
```

### Rename / Move

``` text
E1:
old path → new path
```

### Split

``` text
E1
├──→ E2
└──→ E3
```

### Merge

``` text
E1 ──┐
     ├──→ E3
E2 ──┘
```

Therefore lineage is a graph of identity relationships across snapshots.

------------------------------------------------------------------------

## 5. Change Detection

Change detection should be selected according to verbosity.

### V1

Primary concern:

-   folder existence
-   file existence
-   hierarchy
-   path changes
-   file content changes

Potential techniques:

-   structural comparison
-   hashes for content-change detection
-   similarity/identity analysis for move/rename detection

### V2

Potentially:

-   AST-aware function comparison
-   function signatures
-   function movement
-   function addition/removal
-   function content changes

### V3

Potentially:

-   class identity
-   method identity
-   inheritance changes
-   structural refactoring

### V4

Potentially:

-   AST-level diff
-   semantic similarity
-   deeper code transformation analysis

There should not be a requirement that one universal diff algorithm work
equally well for all verbosity levels.

------------------------------------------------------------------------

## 6. Evolution Layer

The evolution layer converts lower-level differences into meaningful
events.

Examples:

``` text
ADDED
REMOVED
MODIFIED
RENAMED
MOVED
SPLIT
MERGED
EXTRACTED
CONSOLIDATED
REFACTORED
```

A raw Git diff may say:

``` text
file A removed
file B added
file C added
```

The evolution layer may eventually interpret that as:

``` text
Major refactoring
    └── Entity A split into B and C
```

The system should therefore distinguish:

``` text
Raw version-control change
        ↓
Structural change
        ↓
Entity lineage
        ↓
Meaningful evolution event
```

------------------------------------------------------------------------

## 7. Bubble Layer

Bubble is an integral architectural concept.

A Bubble represents a persistent area of interest across snapshots.

It should not fundamentally be modeled as:

``` text
Bubble = folder path
```

Instead:

``` text
Bubble = logical subgraph / set of tracked entities
```

Example:

``` text
Payment Bubble

S1:
{E1, E2}

S2:
{E1, E2, E7}

S3:
{E4, E5, E7, E9}
```

The Bubble persists even though its physical membership may change.

This allows the system to answer:

-   What happened to my area of interest?
-   Which files/entities belong to it at each snapshot?
-   Did the area move?
-   Did it split?
-   Did it merge with another area?
-   How did its architecture evolve?
-   What happened to it on different branches?

------------------------------------------------------------------------

## 8. Bubble and Lineage

Bubble tracking depends heavily on entity lineage.

Conceptually:

``` text
Bubble
   ↓
Tracked entities
   ↓
Entity lineage
   ↓
Snapshot-specific membership
```

Therefore:

> **Bubble is a persistent analytical view over evolving entity
> identity.**

This is more powerful than a static filter.

------------------------------------------------------------------------

## 9. Semantic Similarity

Semantic search and embeddings may later assist entity identity and
Bubble tracking.

Potential evidence:

``` text
Path similarity
Filename similarity
Content similarity
Structural relationships
Rename/move evidence
Dependency relationships
Semantic embedding similarity
```

These signals can contribute to an identity-confidence decision.

However:

> **Embedding similarity must not automatically equal entity identity.**

Generic files can be semantically similar while being unrelated.

Semantic evidence should complement deterministic and structural
evidence.

------------------------------------------------------------------------

## 10. Branch-Aware Temporal Model

A real repository should be represented as a graph rather than a single
timeline.

Example:

``` text
                    S2 ── S3 ── S4
                   /
S1 ───────────────
                   \
                    S5 ── S6
```

Merge:

``` text
S3 ──┐
     ├── S7
S6 ──┘
```

Therefore:

-   a snapshot may have multiple parents
-   branches represent parallel evolution
-   merge commits represent integration
-   abandoned branches remain part of history if the source-control
    history preserves them

------------------------------------------------------------------------

## 11. PR / MR Model

Pull Requests and Merge Requests should be treated as
collaboration/integration metadata, not snapshots.

Conceptually:

``` text
Feature Branch
    │
    ├── Commit A
    ├── Commit B
    └── Commit C
          │
          ▼
       PR / MR
          │
          ▼
       Merge
          │
          ▼
      Main branch
```

This allows later analysis such as:

-   Which changes were proposed?
-   Which changes were merged?
-   Which Bubble was affected?
-   Which branch introduced an architectural change?
-   What evolved before and after integration?

------------------------------------------------------------------------

## 12. Two Different Graphs

A crucial architectural distinction is:

### Git History Graph

``` text
Branches
   ↓
Commits
   ↓
Parents / merges
   ↓
PR / MR context
```

Answers:

> **What happened in version control?**

### Code Evolution Graph

``` text
Snapshots
   ↓
Entities
   ↓
Relationships
   ↓
Lineage
   ↓
Changes
   ↓
Evolution
```

Answers:

> **What happened to the codebase?**

The second graph may be derived partly from the first, but they should
not be conceptually conflated.

------------------------------------------------------------------------

## 13. Future High-Level Architecture

The conceptual architecture can eventually become:

``` text
                         REPOSITORY
                             │
                             ▼
                      VERSION CONTROL
                             │
                 ┌───────────┼───────────┐
                 ▼           ▼           ▼
              Branches    Commits     PR / MR
                 │           │
                 └─────┬─────┘
                       ▼
                    Snapshots
                       │
                       ▼
                 Codebase Graph
                       │
              ┌────────┴────────┐
              ▼                 ▼
          Entity Identity    Relationships
              │                 │
              └────────┬────────┘
                       ▼
                    Lineage
                       │
                       ▼
                     Changes
                       │
                       ▼
                   Evolution
                       │
              ┌────────┴────────┐
              ▼                 ▼
           Bubbles           Analysis
              │
              ▼
        Developer Views
```

Verbosity is an orthogonal lens:

``` text
                         VERBOSITY
                       ┌─────┼─────┐
                       ▼     ▼     ▼
                      V1    V2    V3/V4
                       │     │     │
                       └─────┴─────┘
                             │
                       Codebase Graph
```

------------------------------------------------------------------------

## 14. Current Design Boundary

The project should currently remain conceptual.

The immediate experiment is:

``` text
S1 V1
S2 V1
S3 V1
S4 V1
S5 V1
```

V1 contains only folders and files.

Do not prematurely implement:

-   AST processing
-   embedding pipelines
-   Neo4j schema
-   semantic identity
-   complex database architecture
-   production-scale visualization

First validate:

``` text
Snapshot
+
Structural graph
+
Comparison
+
Lineage concept
+
Evolution concept
+
Bubble concept
```

Then progressively introduce V2, V3 and V4.

------------------------------------------------------------------------

## 15. Architectural Principle

The most important principle is:

> **The system should model the codebase as an evolving graph of
> entities and relationships, anchored to version-control history but
> not limited to Git's representation of change.**

The system should preserve enough separation between:

``` text
State
Identity
History
Change
Evolution
View
```

that future features do not require redesigning the conceptual
foundation.
