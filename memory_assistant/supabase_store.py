"""Supabase-backed storage for AI Personal Memory Assistant.

Replaces JSON file storage with Supabase PostgreSQL. All data is scoped to
authenticated users via user_id and Row Level Security (RLS) enforced at the
database level.

Primary data structures:
* Dictionary / Hash Table - self.memories maps memory_id -> Memory for current user
* Trie - self.trie indexes words per user for efficient prefix search
* Lists - all collections are ordinary Python lists

Every change is persisted to Supabase PostgreSQL. The Trie is rebuilt from
scratch after mutations for the current user.

IMPORTANT: This class is designed for per-request instantiation. Each request
creates its own SupabaseMemoryStore instance with the authenticated user's JWT,
ensuring complete isolation between concurrent requests. Do NOT share a single
instance across multiple users.
"""

from __future__ import annotations

import os
import uuid
from datetime import datetime, timezone
from typing import Any

from supabase import create_client, Client
from postgrest import APIError
from supabase.lib.client_options import SyncClientOptions
from supabase.lib.client_options import ClientOptions

from .keywords import local_keywords, meaningful_tokens, merge_keywords, tokenize
from .models import Memory, normalize_tags
from .trie import Trie


class SupabaseStorageError(Exception):
    """Raised when Supabase operations fail."""


class SupabaseMemoryStore:
    """CRUD + search over Supabase-backed storage with per-user isolation.

    Each instance is bound to a single authenticated user via user_id.
    All operations are scoped to that user via RLS-enforced Supabase queries.
    The Trie and in-memory dictionary are populated on demand for the current
    user only.

    Thread-safe: Each request should create its own instance. Do not share
    a single instance across multiple users or requests.
    """

    def __init__(
        self,
        supabase_url: str,
        supabase_key: str,
        user_id: str | None = None,
        access_token: str | None = None,
        client: Client | None = None,  # Optional pre-configured client for testing
    ) -> None:
        # Build headers for RLS enforcement. When a user JWT is provided,
        # Supabase will enforce Row Level Security as that user.
        headers: dict[str, str] = {}
        if access_token:
            headers["Authorization"] = f"Bearer {access_token}"

        if client is not None:
            self.client = client
        else:
            self.client: Client = create_client(
                supabase_url,
                supabase_key,
                options=SyncClientOptions(headers=headers),
            )
        self._user_id = user_id
        self.memories: dict[str, Memory] = {}     # dictionary: id -> Memory (current user only)
        self.trie = Trie()                          # prefix index (current user only)
        self.load_warning: str | None = None
        self.last_error: str | None = None

        if user_id:
            self._load_from_supabase()

    @property
    def user_id(self) -> str | None:
        return self._user_id

    @property
    def count(self) -> int:
        return len(self.memories)

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------
    def _memory_to_row(self, memory: Memory) -> dict[str, Any]:
        """Convert a Memory to a Supabase row dict."""
        return {
            "id": memory.id,
            "user_id": self._user_id,
            "title": memory.title,
            "content": memory.content,
            "category": memory.category,
            "tags": memory.tags,
            "keywords": memory.keywords,
            "created_at": memory.created_at,
            "updated_at": memory.created_at,
        }

    def _row_to_memory(self, row: dict[str, Any]) -> Memory:
        """Convert a Supabase row dict to a Memory object."""
        return Memory(
            id=str(row["id"]),
            title=str(row.get("title") or ""),
            content=str(row.get("content") or ""),
            category=str(row.get("category") or "General"),
            tags=list(row.get("tags") or []),
            created_at=str(row.get("created_at") or ""),
            keywords=list(row.get("keywords") or []),
        )

    def _load_from_supabase(self) -> None:
        """Load all memories for the current user from Supabase."""
        if not self._user_id:
            return
        try:
            result = (
                self.client.table("memories")
                .select("*")
                .eq("user_id", self._user_id)
                .order("created_at", desc=True)
                .execute()
            )
            rows = result.data or []
            for row in rows:
                memory = self._row_to_memory(row)
                self.memories[memory.id] = memory
            self._rebuild_index()
        except Exception as exc:  # noqa: BLE001
            self.last_error = str(exc)
            self.load_warning = f"Could not load memories from Supabase: {exc}"

    def _rebuild_index(self) -> None:
        """Rebuild Trie from scratch for the current user's memories."""
        self.trie = Trie()
        for memory in self.memories.values():
            for word in memory_index_words(memory):
                self.trie.insert(word, memory.id)

    # ------------------------------------------------------------------
    # CRUD
    # ------------------------------------------------------------------
    def add_memory(
        self,
        title: str,
        content: str,
        category: str = "General",
        tags: list[str] | str | None = None,
    ) -> Memory:
        """Create + save a new memory for the current user."""
        if not self._user_id:
            raise SupabaseStorageError("No authenticated user.")
        title = (title or "").strip()
        if not title:
            raise ValueError("Title is required.")
        if content is None or not str(content).strip():
            raise ValueError("Content is required.")

        memory = Memory(
            title=title,
            content=str(content).strip(),
            category=(category or "General").strip() or "General",
            tags=normalize_tags(tags),
        )
        rebuild_keywords(memory)

        try:
            result = (
                self.client.table("memories")
                .insert(self._memory_to_row(memory))
                .execute()
            )
            if result.data:
                row = result.data[0]
                memory.id = str(row["id"])
                memory.created_at = str(row.get("created_at") or memory.created_at)
            self.memories[memory.id] = memory
            self._rebuild_index()
            self.last_error = None
            return memory
        except Exception as exc:  # noqa: BLE001
            self.last_error = str(exc)
            raise SupabaseStorageError(f"Could not save memory: {exc}") from exc

    def get_memory(self, memory_id: str) -> Memory | None:
        """Direct lookup by unique id from in-memory dictionary."""
        return self.memories.get(memory_id)

    def list_memories(self) -> list[Memory]:
        """Return all memories for the current user, newest first."""
        return sorted(self.memories.values(), key=lambda m: m.created_at, reverse=True)

    def update_memory(
        self,
        memory_id: str,
        title: str | None = None,
        content: str | None = None,
        category: str | None = None,
        tags: list[str] | str | None = None,
    ) -> Memory:
        """Edit an existing memory; only provided fields change."""
        memory = self.memories.get(memory_id)
        if memory is None:
            raise KeyError(f"No memory with id {memory_id!r}")

        if title is not None:
            title = title.strip()
            if not title:
                raise ValueError("Title cannot be empty.")
            memory.title = title
        if content is not None:
            if not str(content).strip():
                raise ValueError("Content cannot be empty.")
            memory.content = str(content).strip()
        if category is not None:
            memory.category = category.strip() or "General"
        if tags is not None:
            memory.tags = normalize_tags(tags)

        rebuild_keywords(memory)

        try:
            update_data: dict[str, Any] = {}
            if title is not None:
                update_data["title"] = memory.title
            if content is not None:
                update_data["content"] = memory.content
            if category is not None:
                update_data["category"] = memory.category
            if tags is not None:
                update_data["tags"] = memory.tags
            update_data["keywords"] = memory.keywords
            update_data["updated_at"] = datetime.now(timezone.utc).isoformat()

            self.client.table("memories").update(update_data).eq("id", memory_id).eq(
                "user_id", self._user_id
            ).execute()
            self._rebuild_index()
            self.last_error = None
            return memory
        except Exception as exc:  # noqa: BLE001
            self.last_error = str(exc)
            raise SupabaseStorageError(f"Could not update memory: {exc}") from exc

    def delete_memory(self, memory_id: str) -> bool:
        """Delete a memory by id for the current user."""
        memory = self.memories.get(memory_id)
        if memory is None:
            return False
        try:
            self.client.table("memories").delete().eq("id", memory_id).eq(
                "user_id", self._user_id
            ).execute()
            del self.memories[memory_id]
            self._rebuild_index()
            self.last_error = None
            return True
        except Exception as exc:  # noqa: BLE001
            self.last_error = str(exc)
            raise SupabaseStorageError(f"Could not delete memory: {exc}") from exc

    # ------------------------------------------------------------------
    # Search
    # ------------------------------------------------------------------
    def search_title_prefix(self, prefix: str) -> list[Memory]:
        """Pure Trie prefix search over titles + keywords + tags for current user."""
        ids = self.trie.search_prefix(prefix)
        results = [self.memories[mid] for mid in ids if mid in self.memories]
        results.sort(key=lambda m: m.created_at, reverse=True)
        return results

    def search_keyword(self, query: str, limit: int | None = None) -> list[Memory]:
        """Keyword search by title or keyword (also content/category/tags)."""
        return self.search(query, limit=limit)

    def search(self, query: str, limit: int | None = None) -> list[Memory]:
        """Ranked keyword search over current user's memories."""
        query = (query or "").strip()
        if not query:
            results = self.list_memories()
            return results[:limit] if limit else results

        q = query.lower()
        raw_tokens = tokenize(q)
        query_terms = [t for t in raw_tokens if t not in _QUERY_STOPWORDS] or raw_tokens

        trie_ids: set[str] = set()
        for token in query_terms:
            trie_ids.update(self.trie.search_prefix(token))

        scored: list[tuple[int, Memory]] = []
        for memory in self.memories.values():
            title_l = memory.title.lower()
            content_l = memory.content.lower()
            category_l = memory.category.lower()
            tags_l = [tag.lower() for tag in memory.tags]
            keywords_l = [kw.lower() for kw in memory.keywords]
            title_tokens = tokenize(memory.title)
            keyword_tokens = [tokenize(kw) for kw in memory.keywords]

            score = 0
            if q in title_l:
                score += 8
            if q in content_l:
                score += 4
            if q in category_l:
                score += 3
            if any(q in tag for tag in tags_l):
                score += 3
            if memory.id in trie_ids:
                score += 3

            for token in query_terms:
                if any(word.startswith(token) for word in title_tokens):
                    score += 4
                if token in title_l:
                    score += 3
                if token in tags_l or any(tag.startswith(token) for tag in tags_l):
                    score += 3
                if token in keywords_l or any(
                    word.startswith(token) for words in keyword_tokens for word in words
                ):
                    score += 2
                if token in content_l:
                    score += 1
                if token in category_l:
                    score += 1

            if score > 0:
                scored.append((score, memory))

        scored.sort(key=lambda pair: (pair[0], pair[1].created_at), reverse=True)
        results = [memory for _score, memory in scored]
        return results[:limit] if limit else results

    def retrieve_for_ai(self, query: str, limit: int = 50) -> list[Memory]:
        """Return saved memories for AI-powered natural-language queries.

        Unlike keyword/Trie search, this returns all saved memories (sorted
        newest first, capped at *limit*) so that Gemini can perform semantic
        matching over the full context rather than being restricted to exact
        keyword matches. The Trie remains dedicated to the Search Bar via
        search_title_prefix() and search_keyword().
        """
        if not self.memories:
            return []
        return self.list_memories()[:limit]

    def find_relevant(self, query: str, limit: int = 5) -> list[Memory]:
        return self.retrieve_for_ai(query, limit=limit)

    def related(self, memory_id: str, limit: int = 5) -> list[Memory]:
        """Return *limit* other memories related to the memory with *memory_id*."""
        memory = self.memories.get(memory_id)
        if memory is None:
            return []

        seed_terms = merge_keywords(
            memory.tags,
            tokenize(memory.title),
            [kw for kw in memory.keywords[:16] if kw.lower() not in _RELATED_IGNORE],
        )
        seed_terms = [t for t in seed_terms if len(t) > 2 and t.lower() not in _RELATED_IGNORE]
        scored: list[tuple[int, Memory]] = []
        my_tags = {tag.lower() for tag in memory.tags}
        my_keywords = {kw.lower() for kw in memory.keywords} - _RELATED_IGNORE
        my_title_words = set(tokenize(memory.title)) - _RELATED_IGNORE

        for other in self.memories.values():
            if other.id == memory_id:
                continue
            score = 0
            if other.category.lower() == memory.category.lower() and memory.category.lower() != "general":
                score += 2
            other_tags = {tag.lower() for tag in other.tags}
            other_keywords = {kw.lower() for kw in other.keywords} - _RELATED_IGNORE
            other_title_words = set(tokenize(other.title)) - _RELATED_IGNORE
            score += 3 * len(my_tags & other_tags)
            score += 2 * len(my_keywords & other_keywords)
            score += 2 * len(my_title_words & other_title_words)
            score += 1 * len(my_keywords & other_title_words)
            if score > 0:
                scored.append((score, other))

        scored.sort(key=lambda pair: (pair[0], pair[1].created_at), reverse=True)
        results = [m for _s, m in scored]

        if len(results) < limit and seed_terms:
            seeded = self.search(" ".join(seed_terms[:12]), limit=limit + 1)
            seen = {m.id for m in results} | {memory_id}
            for candidate in seeded:
                if candidate.id not in seen:
                    results.append(candidate)
                    seen.add(candidate.id)
                    if len(results) >= limit:
                        break
        return results[:limit]

    def related_memories(self, memory_id: str, limit: int = 5) -> list[Memory]:
        return self.related(memory_id, limit=limit)

    def categories(self) -> list[str]:
        """Sorted list of distinct categories in use by current user."""
        found = {memory.category for memory in self.memories.values() if memory.category}
        found.add("General")
        return sorted(found, key=str.lower)

    def all_tags(self) -> list[str]:
        """Sorted list of distinct tags across current user's memories."""
        tags: dict[str, str] = {}
        for memory in self.memories.values():
            for tag in memory.tags:
                tags.setdefault(tag.lower(), tag)
        return sorted(tags.values(), key=str.lower)

    def keyword_suggestions(self, prefix: str, limit: int = 20) -> list[str]:
        """Word suggestions from the Trie for UI auto-complete."""
        return self.trie.find_words_with_prefix(prefix, limit=limit)

    def clear(self) -> None:
        """Delete all memories for the current user."""
        if not self._user_id:
            return
        try:
            self.client.table("memories").delete().eq("user_id", self._user_id).execute()
        except Exception as exc:  # noqa: BLE001
            self.last_error = str(exc)
            raise SupabaseStorageError(f"Could not clear memories: {exc}") from exc
        self.memories.clear()
        self._rebuild_index()
        self.last_error = None

    def __len__(self) -> int:
        return len(self.memories)


# Stopwords removed from *query* matching for natural-language questions.
_QUERY_STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "be", "by", "did", "do", "for",
    "from", "have", "how", "i", "in", "is", "it", "me", "my", "of", "on",
    "or", "saved", "save", "that", "the", "this", "to", "was", "what",
    "when", "where", "which", "who", "with", "you", "your", "about",
    "find", "show", "tell", "note", "notes", "memory", "memories",
}

# Words too generic to establish that two memories are "related".
_RELATED_IGNORE = _QUERY_STOPWORDS | {"personal", "general", "information"}


def rebuild_keywords(memory: Memory) -> None:
    """(Re)compute the searchable keyword list for *memory* (local extraction)."""
    extracted = local_keywords(
        " ".join([memory.title, memory.title, memory.content, memory.category, *memory.tags])
    )
    memory.keywords = merge_keywords(memory.tags, extracted, max_keywords=32)


def memory_index_words(memory: Memory) -> list[str]:
    """Words inserted into the Trie for *memory*: title + keyword + tag words."""
    words: list[str] = []
    words.extend(tokenize(memory.title))
    words.extend(tokenize(memory.category))
    for tag in memory.tags:
        words.extend(tokenize(tag))
    for keyword in memory.keywords:
        words.extend(tokenize(keyword))
    return words
