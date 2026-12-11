"""Local JSON persistence (no database).

The whole memory collection is stored in one human-readable JSON file:

    {
      "memories": [ {memory...}, ... ],
      "saved_at": "..."
    }

A plain list at the top level is also accepted when loading (older exports).
Missing files start empty; invalid/corrupt JSON is handled safely: the bad
file is backed up to ``<name>.bak`` (when possible) and an empty collection
is returned.  Writes are atomic (temp file + os.replace).
"""

from __future__ import annotations

import json
import os
import shutil
from datetime import datetime
from pathlib import Path

from .models import Memory, current_timestamp


class StorageError(Exception):
    """Raised when saving or loading persistent data fails."""


class JsonStorage:
    """Read/write a list of memories to a local JSON file."""

    def __init__(self, path: str | os.PathLike[str]) -> None:
        self.path = Path(path)
        self.warning: str | None = None      # non-fatal problem from last load
        self.last_error: str | None = None   # error message from last failed save

    # ------------------------------------------------------------------
    # Load
    # ------------------------------------------------------------------
    def load(self) -> list[Memory]:
        """Return saved memories; never raises for missing/corrupt files."""
        self.warning = None
        if not self.path.exists():
            return []

        try:
            raw_text = self.path.read_text(encoding="utf-8")
        except OSError as exc:
            self.warning = f"Could not read {self.path.name}: {exc}. Starting with no memories."
            return []
        except UnicodeDecodeError as exc:
            self.warning = f"Could not decode {self.path.name}: {exc}. Starting with no memories."
            self._backup_corrupt_file()
            return []

        if not raw_text.strip():
            return []

        try:
            data = json.loads(raw_text)
        except json.JSONDecodeError as exc:
            self.warning = (
                f"{self.path.name} contains invalid JSON ({exc}). "
                "Starting with no memories; a backup was saved."
            )
            self._backup_corrupt_file()
            return []

        if isinstance(data, dict):
            items = data.get("memories", [])
        elif isinstance(data, list):
            items = data
        else:
            self.warning = f"{self.path.name} has unexpected content. Starting with no memories."
            self._backup_corrupt_file()
            return []

        if not isinstance(items, list):
            self.warning = f"{self.path.name}: 'memories' is not a list. Starting with no memories."
            return []

        memories: list[Memory] = []
        skipped = 0
        for item in items:
            try:
                memories.append(Memory.from_dict(item))
            except (ValueError, TypeError, AttributeError):
                skipped += 1
        if skipped:
            self.warning = f"Skipped {skipped} invalid memories in {self.path.name}."

        # Keep first occurrence of any duplicated ids.
        seen_ids: set[str] = set()
        unique: list[Memory] = []
        for memory in memories:
            if memory.id in seen_ids:
                continue
            seen_ids.add(memory.id)
            unique.append(memory)
        return unique

    def _backup_corrupt_file(self) -> None:
        """Copy a corrupt file to <name>.bak without destroying user data."""
        try:
            backup = self.path.with_name(self.path.name + ".bak")
            shutil.copyfile(self.path, backup)
        except OSError:
            pass  # backup is best-effort

    # ------------------------------------------------------------------
    # Save
    # ------------------------------------------------------------------
    def save(self, memories: list[Memory]) -> None:
        """Write *memories* atomically.  Raises StorageError on failure."""
        payload = {
            "memories": [memory.to_dict() for memory in memories],
            "saved_at": current_timestamp(),
        }
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp_path = self.path.with_name(self.path.name + ".tmp")
            tmp_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
            os.replace(tmp_path, self.path)
        except OSError as exc:
            self.last_error = str(exc)
            raise StorageError(f"Could not save memories to {self.path}: {exc}") from exc
        self.last_error = None

    def exists(self) -> bool:
        return self.path.exists()

    def timestamp_saved(self) -> str:
        return datetime.now().isoformat(timespec="seconds")
