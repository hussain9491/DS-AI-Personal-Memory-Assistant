"""MemoryStore: the application's in-memory data structure + persistence.

Primary data structures (see agent.md):

* **Dictionary / Hash Table** - ``self.memories`` maps ``memory_id -> Memory``
  for O(1)-average direct lookup by unique id.
* **Trie** - ``self.trie`` indexes every word in titles, categories, tags and
  keywords for efficient *prefix* search.
* **Lists** - all memories, search results, related notes, keywords are
  ordinary Python lists.  ``list_memories()`` returns a list; ``search``
  returns a ranked list; ``related`` returns a list.

Every change (add / update / delete) is saved automatically to local JSON.
The Trie is rebuilt from scratch after mutations - simple and always correct.
"""

from __future__ import annotations

import os
from pathlib import Path

from .keywords import local_keywords, meaningful_tokens, merge_keywords, tokenize
from .models import Memory, normalize_tags
from .storage import JsonStorage, StorageError
from .trie import Trie

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_STORAGE_PATH = PROJECT_ROOT / "memories.json"


def default_storage_path() -> Path:
    """Location of the JSON data file (overridable with MEMORY_DATA_FILE)."""
    override = os.getenv("MEMORY_DATA_FILE", "").strip()
    if override:
        return Path(override).expanduser().resolve()
    return DEFAULT_STORAGE_PATH


# ----------------------------------------------------------------------
# Indexing helpers
# ----------------------------------------------------------------------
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


def rebuild_keywords(memory: Memory) -> None:
    """(Re)compute the searchable keyword list for *memory* (local extraction)."""
    extracted = local_keywords(
        " ".join([memory.title, memory.title, memory.content, memory.category, *memory.tags])
    )
    memory.keywords = merge_keywords(memory.tags, extracted, max_keywords=32)


class MemoryStore:
    """CRUD + search over an in-memory dictionary backed by a JSON file."""

    def __init__(self, storage_path: str | os.PathLike[str] | None = None, autosave: bool = True) -> None:
        self.storage = JsonStorage(storage_path or default_storage_path())
        self.autosave = autosave
        self.memories: dict[str, Memory] = {}     # dictionary: id -> Memory
        self.trie = Trie()                        # prefix index
        self.load_warning: str | None = None
        self.last_error: str | None = None
        self.load()

    # ------------------------------------------------------------------
    # Persistence
    # ------------------------------------------------------------------
    def load(self) -> None:
        """Load memories from JSON (missing/corrupt files start empty)."""
        loaded = self.storage.load()
        self.load_warning = self.storage.warning
        self.memories = {memory.id: memory for memory in loaded}
        self._rebuild_index()
        self._persist_silently_if_needed(loaded)

    def _persist_silently_if_needed(self, loaded: list[Memory]) -> None:
        # Nothing to do on a clean load; kept for clarity/extension.
        return

    def _persist(self) -> None:
        """Autosave current memories to JSON."""
        if not self.autosave:
            return
        try:
            self.storage.save(list(self.memories.values()))
            self.last_error = None
        except StorageError as exc:
            self.last_error = str(exc)
            raise

    def _rebuild_index(self) -> None:
        """Rebuild Trie from scratch; recompute nothing else."""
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
        """Create + save a new memory; returns it."""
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
        self.memories[memory.id] = memory
        self._rebuild_index()
        self._persist()
        return memory

    def get_memory(self, memory_id: str) -> Memory | None:
        """Direct lookup by unique id using the dictionary."""
        return self.memories.get(memory_id)

    def list_memories(self) -> list[Memory]:
        """Return a list of all memories, newest first."""
        return sorted(self.memories.values(), key=lambda m: m.created_at, reverse=True)

    def list_all(self) -> list[Memory]:
        return self.list_memories()

    def update_memory(
        self,
        memory_id: str,
        title: str | None = None,
        content: str | None = None,
        category: str | None = None,
        tags: list[str] | str | None = None,
    ) -> Memory:
        """Edit an existing memory; only provided fields change.  Autosaves."""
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
        self._rebuild_index()
        self._persist()
        return memory

    def delete_memory(self, memory_id: str) -> bool:
        """Delete a memory by id; returns True when something was removed."""
        if memory_id not in self.memories:
            return False
        del self.memories[memory_id]
        self._rebuild_index()
        self._persist()
        return True

    # ------------------------------------------------------------------
    # Search
    # ------------------------------------------------------------------
    def search_title_prefix(self, prefix: str) -> list[Memory]:
        """Pure Trie prefix search over titles + keywords + tags.

        Searching "Py" finds memories containing titles such as
        "Python Project" and "Python Learning Notes".
        """
        ids = self.trie.search_prefix(prefix)
        results = [self.memories[mid] for mid in ids if mid in self.memories]
        results.sort(key=lambda m: m.created_at, reverse=True)
        return results

    def search_keyword(self, query: str, limit: int | None = None) -> list[Memory]:
        """Keyword search by title or keyword (also content/category/tags)."""
        return self.search(query, limit=limit)

    def search(self, query: str, limit: int | None = None) -> list[Memory]:
        """Ranked keyword search.  Returns a list, best match first.

        Scoring rewards matches in titles, tags, category, keywords (incl.
        Trie *prefix* hits on title/keyword words) and then plain substring
        matches in content.  An empty query returns all memories.
        """
        query = (query or "").strip()
        if not query:
            results = self.list_memories()
            return results[:limit] if limit else results

        q = query.lower()
        raw_tokens = tokenize(q)
        query_terms = [t for t in raw_tokens if t not in _QUERY_STOPWORDS] or raw_tokens

        # Candidate ids from the Trie (fast prefix matches), union scan below.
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

    def retrieve_for_ai(self, query: str, limit: int = 5) -> list[Memory]:
        """Return the *limit* most relevant memories for a natural-language query."""
        query = (query or "").strip()
        if not query:
            return []
        results = self.search(query, limit=limit)
        if results:
            return results
        # Fall back to a looser match: any single meaningful token anywhere.
        tokens = meaningful_tokens(query)
        for token in tokens:
            results = self.search(token, limit=limit)
            if results:
                return results
        return []

    def find_relevant(self, query: str, limit: int = 5) -> list[Memory]:
        return self.retrieve_for_ai(query, limit=limit)

    def related(self, memory_id: str, limit: int = 5) -> list[Memory]:
        """Return *limit* other memories related to the memory with *memory_id*.

        Relatedness = shared tags, category, keywords or title words
        (checked with a relevance search seeded from this memory's own words).
        """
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
            # Top-up with content-relevance search seeded by this memory's words.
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

    # ------------------------------------------------------------------
    # Organization
    # ------------------------------------------------------------------
    def categories(self) -> list[str]:
        """Sorted list of distinct categories in use (always includes 'General')."""
        found = {memory.category for memory in self.memories.values() if memory.category}
        found.add("General")
        return sorted(found, key=str.lower)

    def all_tags(self) -> list[str]:
        """Sorted list of distinct tags across all memories."""
        tags: dict[str, str] = {}
        for memory in self.memories.values():
            for tag in memory.tags:
                tags.setdefault(tag.lower(), tag)
        return sorted(tags.values(), key=str.lower)

    def keyword_suggestions(self, prefix: str, limit: int = 20) -> list[str]:
        """Word suggestions from the Trie for UI auto-complete."""
        return self.trie.find_words_with_prefix(prefix, limit=limit)

    def count(self) -> int:
        return len(self.memories)

    def clear(self) -> None:
        self.memories.clear()
        self._rebuild_index()
        self._persist()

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
