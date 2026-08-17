# Temporal Codebase Evolution

## 1. Project Overview

Temporal Codebase Evolution is a conceptual system for understanding how
a software repository evolves throughout its lifetime.

Instead of treating Git history as only a sequence of commits and diffs,
the project builds a structural representation of the codebase at
different points in time and analyzes how entities and relationships
evolve.

Core idea:

> **Repository → History → Snapshots → Lineage → Changes → Evolution**

A developer should be able to explore the evolution of an entire
repository or focus on a persistent area of interest called a
**Bubble**.

------------------------------------------------------------------------

## 2. Core Concepts

### Snapshot

A **Snapshot** represents the state of the codebase at a particular
point in time.

For the initial experiment:

``` text
S1 → S2 → S3 → S4 → S5
```

This linear sequence is only a simplified experiment. A real repository
must support branching and merging, so snapshots should conceptually
form a DAG rather than requiring a single linear timeline.

### Verbosity

**Verbosity** controls how deeply the codebase is represented or
analyzed.

Notation:

``` text
S2 V1
```

means:

> Snapshot 2 represented at verbosity level 1.

Planned levels:

-   **V1:** folders and files
-   **V2:** functions
-   **V3:** classes and methods
-   **V4:** deeper AST/code/semantic structure

The exact V3/V4 boundaries are intentionally not finalized.

For conceptual purposes, verbosity should be treated as a view/analysis
depth over the same snapshot rather than as independent underlying
snapshots.

### Bubble

A **Bubble** is a persistent area of interest that a developer wants to
follow across repository history.

The three concepts can be remembered as:

``` text
Snapshot = WHEN
Verbosity = HOW DEEP
Bubble = WHERE
```

A Bubble is not necessarily a fixed directory. It should eventually be
able to follow a logical subsystem even when files are moved, renamed,
split, merged, or reorganized.

Example:

``` text
S1: payment/
S2: services/payment/
S3: services/billing/
```

The physical location changes, but the developer may still be following
the same logical **Payment Bubble**.

------------------------------------------------------------------------

## 3. Git History

Git history is fundamentally a DAG.

Branches may diverge:

``` text
        C2 ── C3 ── C4
       /
C1 ───
       \
        C5 ── C6
```

Merge commits may have multiple parents:

``` text
C3 ──┐
     ├── C7
C6 ──┘
```

Therefore the conceptual model must not assume:

``` text
S1 → S2 → S3
```

is always the real repository history.

### Commits

A commit is a version-control event that produces a codebase state.

### Branches

Branches represent parallel lines of development.

### Pull Requests / Merge Requests

A PR/MR is a collaboration/integration construct around a set of
commits. It is not itself a snapshot.

The project should preserve the distinction:

> **Git history tells us what happened in version control. Code
> evolution attempts to explain what happened to the codebase.**

------------------------------------------------------------------------

## 4. Entity Identity and Lineage

Path is not identity.

Example:

``` text
S1: payment.py
S2: services/payment/payment_service.py
```

These may represent one logical entity.

The system therefore needs an eventual concept of **identity/lineage**:

``` text
Logical Entity E42

S1 → payment.py
S2 → services/payment/payment_service.py
```

Lineage must support more than one-to-one mappings.

### Rename / Move

``` text
payment.py
    ↓
payment_service.py

Change: RENAME
```

### Split

``` text
payment.py
     ├──→ card_payment.py
     └──→ bank_payment.py

Change: SPLIT
```

### Merge

``` text
card.py ──┐
          ├──→ payment.py
bank.py ──┘

Change: MERGE
```

Therefore lineage is itself potentially a graph, not a simple ID chain.

------------------------------------------------------------------------

## 5. Evolution

A raw diff is not necessarily the same thing as meaningful evolution.

Potential evolution events include:

-   Added
-   Removed
-   Modified
-   Renamed
-   Moved
-   Split
-   Merged
-   Extracted
-   Consolidated
-   Refactored

The long-term goal is to move from:

> "These files changed."

toward:

> "This subsystem evolved in this way."

------------------------------------------------------------------------

## 6. Initial Experimental Scope

The current experiment intentionally starts at **V1 only**.

V1 understands:

``` text
Repository
├── Folders
└── Files
```

The initial experiment uses five artificially constructed snapshots:

``` text
S1 V1
S2 V1
S3 V1
S4 V1
S5 V1
```

These snapshots gradually introduce:

-   new files
-   removed files
-   new folders
-   moved/renamed concepts
-   increasing structural complexity

The purpose is to validate the conceptual model before introducing
AST-level complexity.

------------------------------------------------------------------------

## 7. Future Scope

After the V1 model is mature, complexity can be introduced gradually:

``` text
V1 → folders/files
V2 → functions
V3 → classes/methods
V4 → deeper AST/semantic representation
```

Potential future capabilities include:

-   semantic search
-   embedding-based similarity
-   stronger entity identity
-   dependency analysis
-   function/class lineage
-   architectural evolution analysis
-   branch-aware Bubble tracking
-   PR/MR-aware evolution analysis
-   visualization
-   repository-wide evolution summaries

------------------------------------------------------------------------

## 8. Design Principles

1.  **Do not over-engineer V1.**
2.  **Do not let V1 assumptions prevent V2--V4.**
3.  **Separate snapshot state from identity/lineage.**
4.  **Separate Git history from code evolution.**
5.  **Do not treat path as permanent identity.**
6.  **Do not force one diff technique onto every verbosity level.**
7.  **Bubble is an integral feature, not merely a directory filter.**
8.  **Identity must support moves, renames, splits and merges.**
9.  **Embeddings may provide evidence for identity, but semantic
    similarity alone should not define identity.**
10. **A real repository must support branches and merges.**

------------------------------------------------------------------------

## 9. Long-Term Vision

The long-term vision is:

> **A temporal representation of a software repository that allows
> developers to understand how the codebase evolved over time, at
> different levels of detail, while following a persistent Bubble around
> the area of the codebase they care about.**
