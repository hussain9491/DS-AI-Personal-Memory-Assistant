"""Simple keyword extraction and text tokenization helpers.

Only Python standard-library regex is used.  The Gemini API can additionally
extract smarter keywords (see ai_assistant.py); this module provides a local
fallback so search indexing and keyword extraction work offline.
"""

from __future__ import annotations

import re
from collections import Counter

# Common English words that carry little search meaning.
STOPWORDS: set[str] = {
    "a", "an", "and", "are", "as", "at", "be", "been", "but", "by", "can",
    "could", "did", "do", "does", "for", "from", "had", "has", "have", "how",
    "i", "if", "in", "into", "is", "it", "its", "me", "my", "no", "not", "of",
    "on", "or", "our", "she", "so", "than", "that", "the", "their", "them",
    "then", "there", "these", "they", "this", "to", "was", "we", "were",
    "what", "when", "where", "which", "who", "will", "with", "would", "you",
    "your", "about", "after", "all", "also", "any", "because", "been",
    "before", "being", "between", "both", "each", "few", "more", "most",
    "other", "over", "own", "same", "some", "such", "through", "under",
    "again", "once", "here", "out", "off", "down", "up", "just", "only",
    # words typical in natural-language queries against this app
    "save", "saved", "saving", "find", "found", "show", "tell", "give",
    "list", "memory", "memories", "note", "notes", "remember", "remembered",
    "know", "want", "need", "please", "anything", "something", "everything",
}

_WORD_RE = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9'\-]*")


def tokenize(text: str) -> list[str]:
    """Split *text* into lowercase word tokens."""
    if not text:
        return []
    return [match.group(0).lower().strip("'-") for match in _WORD_RE.finditer(text) if match.group(0).strip("'-")]


def meaningful_tokens(text: str) -> list[str]:
    """Tokens with stopwords removed (falls back to all tokens if none remain)."""
    tokens = tokenize(text)
    filtered = [t for t in tokens if t not in STOPWORDS and len(t) > 1]
    return filtered or tokens


def local_keywords(text: str, max_keywords: int = 8) -> list[str]:
    """Extract up to *max_keywords* keywords from *text* by word frequency.

    Words shorter than 3 characters and stopwords are skipped.  Titles/tags
    can simply be included in *text* by the caller to weight them.
    """
    counts: Counter[str] = Counter(
        token
        for token in tokenize(text)
        if len(token) > 2 and token not in STOPWORDS and not token.isdigit()
    )
    return [word for word, _count in counts.most_common(max_keywords)]


def merge_keywords(*groups: list[str] | str | None, max_keywords: int = 32) -> list[str]:
    """Merge keyword groups, removing case-insensitive duplicates, preserving order."""
    merged: list[str] = []
    seen: set[str] = set()
    for group in groups:
        if not group:
            continue
        items = [group] if isinstance(group, str) else group
        for item in items:
            word = str(item).strip()
            if not word:
                continue
            key = word.lower()
            if key in seen:
                continue
            seen.add(key)
            merged.append(word)
            if len(merged) >= max_keywords:
                return merged
    return merged
