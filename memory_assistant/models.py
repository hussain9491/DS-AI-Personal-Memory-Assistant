"""Data model for a single memory."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime


def new_memory_id() -> str:
    """Generate a unique id for a memory (UUID4 hex)."""
    return uuid.uuid4().hex


def current_timestamp() -> str:
    """Creation timestamp in readable ISO format (local time, seconds)."""
    return datetime.now().isoformat(timespec="seconds")


def normalize_tags(tags: list[str] | str | None) -> list[str]:
    """Clean a tag list.

    Accepts a comma-separated string (from the UI) or a list.  Tags are
    trimmed, emptied entries removed, duplicates removed case-insensitively
    (first occurrence wins), e.g. "Python, python, ideas" -> ["Python", "ideas"].
    """
    if tags is None:
        return []
    if isinstance(tags, str):
        raw = tags.split(",")
    else:
        raw = []
        for item in tags:
            if item is None:
                continue
            raw.extend(str(item).split(","))

    cleaned: list[str] = []
    seen: set[str] = set()
    for tag in raw:
        tag = tag.strip()
        if not tag:
            continue
        key = tag.lower()
        if key in seen:
            continue
        seen.add(key)
        cleaned.append(tag)
    return cleaned


@dataclass
class Memory:
    """One saved memory.

    Fields
    ------
    id:         unique identifier (UUID hex)
    title:      short title
    content:    full note text
    category:   category such as "Ideas", "Reminder", "Personal" ...
    tags:       list of free-form tags
    created_at: creation date/time (ISO format string)
    keywords:   searchable keywords extracted from title + content + tags
                (indexed in the Trie in addition to titles/tags)
    """

    id: str = field(default_factory=new_memory_id)
    title: str = ""
    content: str = ""
    category: str = "General"
    tags: list[str] = field(default_factory=list)
    created_at: str = field(default_factory=current_timestamp)
    keywords: list[str] = field(default_factory=list)

    # ------------------------------------------------------------------
    # Serialization (JSON safe)
    # ------------------------------------------------------------------
    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "title": self.title,
            "content": self.content,
            "category": self.category,
            "tags": list(self.tags),
            "created_at": self.created_at,
            "keywords": list(self.keywords),
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Memory":
        """Build a Memory from saved JSON, tolerating missing/invalid fields."""
        if not isinstance(data, dict):
            raise ValueError("memory entry must be a JSON object")

        memory_id = str(data.get("id") or "").strip() or new_memory_id()
        title = str(data.get("title") or "").strip()
        content = str(data.get("content") or "")
        category = str(data.get("category") or "General").strip() or "General"
        tags = normalize_tags(data.get("tags") if isinstance(data.get("tags"), (list, str)) else [])
        created_at = str(data.get("created_at") or "").strip() or current_timestamp()

        keywords_raw = data.get("keywords") or []
        if isinstance(keywords_raw, str):
            keywords_raw = [keywords_raw]
        keywords = (
            [str(k).strip() for k in keywords_raw if k is not None and str(k).strip()]
            if isinstance(keywords_raw, list)
            else []
        )

        return cls(
            id=memory_id,
            title=title,
            content=content,
            category=category,
            tags=tags,
            created_at=created_at,
            keywords=keywords,
        )

    # ------------------------------------------------------------------
    # Convenience
    # ------------------------------------------------------------------
    def searchable_text(self) -> str:
        """All text used for keyword scanning (lowercased copy not returned)."""
        return " ".join([self.title, self.content, self.category, *self.tags, *self.keywords])

    def display_title(self) -> str:
        return self.title or "(untitled)"
