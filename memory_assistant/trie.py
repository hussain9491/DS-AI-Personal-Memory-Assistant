"""Trie (prefix tree) data structure.

The Trie indexes every word found in memory titles, categories, tags and
keywords.  Each node stores the set of memory ids whose indexed words pass
through it, so any prefix query can return matching ids in O(len(prefix)).

Example
-------
>>> trie = Trie()
>>> trie.insert("Python", "1")
>>> trie.insert("Pythonic", "2")
>>> sorted(trie.search_prefix("Py"))
['1', '2']
"""

from __future__ import annotations


class TrieNode:
    """A single node in the Trie."""

    __slots__ = ("children", "memory_ids", "is_word_end")

    def __init__(self) -> None:
        self.children: dict[str, "TrieNode"] = {}
        self.memory_ids: set[str] = set()   # ids of memories containing a word with this prefix
        self.is_word_end: bool = False      # True when a full inserted word ends here


class Trie:
    """Prefix tree mapping lowercase words -> memory ids."""

    def __init__(self) -> None:
        self.root = TrieNode()
        self._word_count = 0

    # ------------------------------------------------------------------
    # Core operations
    # ------------------------------------------------------------------
    def insert(self, word: str, memory_id: str) -> None:
        """Insert *word* associated with *memory_id*.

        Memory ids are recorded at every node along the path so prefix
        search is a single walk.  Words are stored lowercase.
        """
        word = (word or "").strip().lower()
        if not word or not memory_id:
            return

        node = self.root
        node.memory_ids.add(memory_id)
        for char in word:
            node = node.children.setdefault(char, TrieNode())
            node.memory_ids.add(memory_id)
        if not node.is_word_end:
            node.is_word_end = True
            self._word_count += 1

    def search_prefix(self, prefix: str) -> list[str]:
        """Return all memory ids whose indexed words start with *prefix*.

        Searching "Py" finds memories containing words such as "Python",
        "Python Project" (via its "Python" word) or "Pythonic".
        Returns an empty list when no word matches.
        """
        prefix = (prefix or "").strip().lower()
        if not prefix:
            return []

        node = self.root
        for char in prefix:
            node = node.children.get(char)
            if node is None:
                return []
        return sorted(node.memory_ids)

    def find_words_with_prefix(self, prefix: str, limit: int = 20) -> list[str]:
        """Return complete inserted words that start with *prefix* (for suggestions)."""
        prefix = (prefix or "").strip().lower()
        if not prefix:
            return []
        node = self.root
        for char in prefix:
            node = node.children.get(char)
            if node is None:
                return []
        found: list[str] = []
        self._collect_words(node, prefix, found, limit)
        return sorted(found)

    def _collect_words(self, node: TrieNode, current: str, found: list[str], limit: int) -> None:
        if len(found) >= limit:
            return
        if node.is_word_end:
            found.append(current)
        for char, child in node.children.items():
            if len(found) >= limit:
                return
            self._collect_words(child, current + char, found, limit)

    def contains_word(self, word: str) -> bool:
        """True when *word* (complete, not just prefix) was inserted."""
        word = (word or "").strip().lower()
        if not word:
            return False
        node = self.root
        for char in word:
            node = node.children.get(char)
            if node is None:
                return False
        return node.is_word_end

    # ------------------------------------------------------------------
    # Bulk rebuilding
    # ------------------------------------------------------------------
    def clear(self) -> None:
        """Remove everything from the Trie."""
        self.root = TrieNode()
        self._word_count = 0

    def rebuild(self, entries: list[tuple[str, str]]) -> None:
        """Clear and re-insert (word, memory_id) pairs.  Used after edits/deletes."""
        self.clear()
        for word, memory_id in entries:
            self.insert(word, memory_id)

    # ------------------------------------------------------------------
    # Dunder helpers
    # ------------------------------------------------------------------
    def __len__(self) -> int:
        return self._word_count

    def __contains__(self, word: str) -> bool:
        return self.contains_word(word)
