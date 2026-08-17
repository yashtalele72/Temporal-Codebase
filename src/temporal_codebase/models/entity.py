"""
Entity model.

An Entity is a stable conceptual object in the codebase — a File or a
Folder. Its identity is NOT defined by its path. Paths are merely the
current location of an entity within a given Snapshot.

Key principle (from architecture.md §4):
    Path alone must not define identity.
"""

from __future__ import annotations

import hashlib
import uuid
from dataclasses import dataclass, field
from enum import Enum
from typing import Optional


class EntityType(str, Enum):
    """The kind of codebase entity."""

    FILE = "FILE"
    FOLDER = "FOLDER"


class EntityId(str):
    """
    A stable, snapshot-independent identifier for an entity.

    Implemented as a UUID4 string.  Creating two EntityIds from the
    same string produces equal values — useful for deserialisation.
    """

    @classmethod
    def new(cls) -> "EntityId":
        """Generate a fresh random EntityId."""
        return cls(str(uuid.uuid4()))

    @classmethod
    def from_str(cls, value: str) -> "EntityId":
        """Reconstruct an EntityId from a serialised string."""
        return cls(value)


@dataclass
class Entity:
    """
    A file or folder entity.

    Attributes
    ----------
    id          Stable identity — survives renames and moves.
    type        FILE or FOLDER.
    path        Path of this entity within the snapshot (e.g. ``src/utils.py``).
                May change across snapshots when the entity is moved/renamed.
    name        Basename component of ``path`` (e.g. ``utils.py``).
    content_hash
                SHA-256 (or simulated) hash of the file's content.
                ``None`` for folders (content = structure, not bytes).
    """

    id: EntityId
    type: EntityType
    path: str
    name: str
    content_hash: Optional[str] = field(default=None)

    # ------------------------------------------------------------------
    # Factory helpers
    # ------------------------------------------------------------------

    @classmethod
    def make_file(
        cls,
        path: str,
        content_hash: Optional[str] = None,
        entity_id: Optional[EntityId] = None,
    ) -> "Entity":
        """Create a FILE entity."""
        eid = entity_id or EntityId.new()
        name = path.rstrip("/").rsplit("/", 1)[-1]
        return cls(id=eid, type=EntityType.FILE, path=path, name=name, content_hash=content_hash)

    @classmethod
    def make_folder(
        cls,
        path: str,
        entity_id: Optional[EntityId] = None,
    ) -> "Entity":
        """Create a FOLDER entity."""
        eid = entity_id or EntityId.new()
        # Normalise trailing slash for folders.
        norm = path if path.endswith("/") else path + "/"
        name = norm.rstrip("/").rsplit("/", 1)[-1]
        return cls(id=eid, type=EntityType.FOLDER, path=norm, name=name, content_hash=None)

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def is_file(self) -> bool:
        return self.type == EntityType.FILE

    def is_folder(self) -> bool:
        return self.type == EntityType.FOLDER

    def to_dict(self) -> dict:
        return {
            "id": str(self.id),
            "type": self.type.value,
            "path": self.path,
            "name": self.name,
            "content_hash": self.content_hash,
        }

    @classmethod
    def from_dict(cls, d: dict) -> "Entity":
        return cls(
            id=EntityId.from_str(d["id"]),
            type=EntityType(d["type"]),
            path=d["path"],
            name=d["name"],
            content_hash=d.get("content_hash"),
        )

    def __repr__(self) -> str:
        return f"Entity({self.type.value} id={self.id[:8]}… path={self.path!r})"
