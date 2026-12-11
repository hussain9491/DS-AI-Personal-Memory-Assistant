"""Gemini AI integration (Google GenAI SDK).

Features powered by Gemini
--------------------------
* natural-language query understanding,
* answer generation grounded ONLY in retrieved saved memories,
* memory summarization (single memory, multiple related notes, key points),
* finding relevant information from saved memories,
* extracting useful keywords from notes when appropriate.

Configuration
-------------
GEMINI_API_KEY   required for AI features (read from environment / .env).
GEMINI_MODEL     optional model name; default "gemini-3.5-flash".

The API key is read at construction time; it is never hardcoded.  Missing
keys, missing SDK, API errors and empty results are all handled gracefully:
local keyword search / CRUD keep working, AI calls raise/feed back a clear
friendly message instead of crashing.

Grounding rule: the assistant must NOT invent information that does not
exist in the user's saved memories.
"""

from __future__ import annotations

import json
import os
import re

from .keywords import local_keywords
from .models import Memory

try:  # Google GenAI SDK - https://pypi.org/project/google-genai/
    from google import genai
except ImportError:  # pragma: no cover - SDK optional at runtime
    genai = None  # type: ignore[assignment]

DEFAULT_MODEL = "gemini-3.5-flash"

NO_KEY_MESSAGE = (
    "AI features need a Gemini API key. Add GEMINI_API_KEY=your_api_key_here "
    "to the .env file. Local saving, editing, deleting and keyword search "
    "still work without it."
)

NO_SDK_MESSAGE = (
    "The Google GenAI SDK is not installed. Run: pip install google-genai. "
    "Local memories and keyword search still work."
)

EMPTY_RESULTS_MESSAGE = (
    "I couldn't find any saved memories related to that. "
    "Try different keywords, or save a note first - I can only answer "
    "from information in your saved memories."
)

GROUNDING_RULES = """You are "AI Personal Memory Assistant", helping a user explore their own saved memories.

STRICT RULES:
1. Answer ONLY using the saved memories provided in the prompt. Never invent, guess, or add
   facts, names, dates, events, or details that are not explicitly present in those memories.
2. If the saved memories do not contain enough information, say clearly that you don't have
   that information in the saved memories, and suggest what kind of note would help.
3. You may reorganize, condense, and explain what is written, but you must not create new
   information. You may quote short phrases from the memories.
4. If only part of the answer is supported, answer that part and clearly mark what is missing.
5. Keep answers concise, well-organized, and beginner-friendly. Use short bullet points when
   listing several points. Refer to memories by their title when helpful.
6. Never claim to remember anything outside the provided memories.
"""


class AIUnavailable(Exception):
    """Raised when a Gemini request cannot be completed."""


def format_memory_context(memories: list[Memory], max_chars_per_memory: int = 3000) -> str:
    """Render retrieved memories as a plain-text context block for Gemini."""
    blocks: list[str] = []
    for index, memory in enumerate(memories, start=1):
        content = memory.content.strip()
        if len(content) > max_chars_per_memory:
            content = content[:max_chars_per_memory].rstrip() + "\n[...truncated...]"
        tags = ", ".join(memory.tags) if memory.tags else "(none)"
        blocks.append(
            "\n".join(
                [
                    f"--- Saved Memory {index} ---",
                    f"Title: {memory.title}",
                    f"Category: {memory.category}",
                    f"Tags: {tags}",
                    f"Created: {memory.created_at}",
                    "Content:",
                    content or "(empty)",
                ]
            )
        )
    return "\n\n".join(blocks)


def _parse_keyword_list(raw: str, max_keywords: int) -> list[str]:
    """Best-effort parse of a Gemini keyword response into a clean list."""
    text = (raw or "").strip()
    if not text:
        return []

    # Strip markdown code fences if present.
    if text.startswith("```"):
        text = re.sub(r"^```[a-zA-Z]*\s*", "", text)
        text = re.sub(r"\s*```$", "", text).strip()

    candidates: list[str] = []
    try:
        data = json.loads(text)
        if isinstance(data, list):
            candidates = [str(item) for item in data]
        elif isinstance(data, dict):
            for value in data.values():
                if isinstance(value, list):
                    candidates = [str(item) for item in value]
                    break
    except json.JSONDecodeError:
        match = re.search(r"\[[\s\S]*\]", text)
        if match:
            try:
                data = json.loads(match.group(0))
                if isinstance(data, list):
                    candidates = [str(item) for item in data]
            except json.JSONDecodeError:
                candidates = []
        if not candidates:
            # Fall back: split lines / commas.
            pieces = re.split(r"[\n,;]", text)
            candidates = [p.strip(" -*\"'\t") for p in pieces]

    keywords: list[str] = []
    seen: set[str] = set()
    for candidate in candidates:
        word = candidate.strip().strip("\"'").strip()
        word = re.sub(r"^[\-\*\d\.\)\s]+", "", word).strip()
        if not word or len(word) > 60:
            continue
        key = word.lower()
        if key in seen:
            continue
        seen.add(key)
        keywords.append(word)
        if len(keywords) >= max_keywords:
            break
    return keywords


class AIAssistant:
    """Thin wrapper around the Gemini API with graceful error handling."""

    def __init__(self, api_key: str | None = None, model: str | None = None) -> None:
        self.api_key = (api_key if api_key is not None else os.getenv("GEMINI_API_KEY", "")) or ""
        self.api_key = self.api_key.strip()
        self.model = (model or os.getenv("GEMINI_MODEL", "").strip() or DEFAULT_MODEL).strip()
        self.client = None
        self.init_error: str | None = None
        self.last_error: str | None = None

        if genai is None:
            self.init_error = NO_SDK_MESSAGE
            return
        if not self.api_key:
            self.init_error = NO_KEY_MESSAGE
            return
        try:
            self.client = genai.Client(api_key=self.api_key)
        except Exception as exc:  # noqa: BLE001 - degrade gracefully
            self.init_error = f"Could not initialize Gemini client: {self._safe_error(exc)}"
            self.client = None

    # ------------------------------------------------------------------
    # Status
    # ------------------------------------------------------------------
    @property
    def available(self) -> bool:
        """True when an API key + SDK are ready (does not guarantee network)."""
        return self.client is not None

    @property
    def unavailable_reason(self) -> str:
        return self.init_error or NO_KEY_MESSAGE

    # ------------------------------------------------------------------
    # Low-level call
    # ------------------------------------------------------------------
    def _safe_error(self, exc: Exception | str) -> str:
        message = str(exc)
        if self.api_key:
            message = message.replace(self.api_key, "***")
        # Keep messages short for UI display.
        return message.strip()[:500]

    def _generate(self, prompt: str) -> str:
        if self.client is None:
            raise AIUnavailable(self.unavailable_reason)
        try:
            response = self.client.models.generate_content(model=self.model, contents=prompt)
        except Exception as exc:  # noqa: BLE001 - convert SDK errors
            self.last_error = self._safe_error(exc)
            raise AIUnavailable(f"Gemini API error: {self.last_error}") from exc

        try:
            text = (getattr(response, "text", None) or "").strip()
        except (ValueError, AttributeError) as exc:
            raise AIUnavailable(
                f"Gemini returned no readable text ({self._safe_error(exc)}). Please try again."
            ) from exc
        if not text:
            raise AIUnavailable("Gemini returned an empty response. Please try again.")
        self.last_error = None
        return text

    # ------------------------------------------------------------------
    # Feature 1: Natural-language Q&A over retrieved memories
    # ------------------------------------------------------------------
    def answer(self, query: str, memories: list[Memory]) -> str:
        """Answer *query* grounded ONLY in *memories* (retrieved saved notes)."""
        query = (query or "").strip()
        if not query:
            raise ValueError("Please enter a question.")
        if not memories:
            return EMPTY_RESULTS_MESSAGE

        context = format_memory_context(memories)
        prompt = f"""{GROUNDING_RULES}

The user asked (natural language): {query}

Relevant saved memories retrieved from the user's local notes:

{context}

Using ONLY the saved memories above, answer the user's question helpfully.
If nothing relevant is present, say you don't have that in your saved memories."""
        return self._generate(prompt)

    # Alias matching the project's terminology.
    def answer_query(self, query: str, memories: list[Memory]) -> str:
        return self.answer(query, memories)

    def natural_language_search(self, query: str, memories: list[Memory]) -> str:
        return self.answer(query, memories)

    # ------------------------------------------------------------------
    # Feature 2: Summarization
    # ------------------------------------------------------------------
    def summarize_memory(self, memory: Memory, mode: str = "summary") -> str:
        """Summarize a single memory.  *mode*: 'summary' or 'key_points'."""
        if memory is None:
            return "No memory selected."
        return self.summarize_many([memory], query=memory.title, mode=mode, max_memories=1)

    def summarize_many(
        self,
        memories: list[Memory],
        query: str = "",
        mode: str = "summary",
        max_memories: int = 10,
    ) -> str:
        """Summarize multiple (related) memories.

        *mode*:
          - "summary"    concise overall summary,
          - "key_points" extract important points as bullets,
          - "find"       find relevant information matching *query*.
        """
        if not memories:
            return EMPTY_RESULTS_MESSAGE

        chosen = memories[:max_memories]
        context = format_memory_context(chosen)

        if mode == "key_points":
            task = (
                "Extract the most important points from the saved memories below. "
                "Return a short introductory sentence if helpful, then bullet points. "
                "Include only points that are actually written in the memories; "
                "attribute points to memory titles when useful. Do not invent details."
            )
        elif mode == "find":
            question = query.strip() or "relevant information"
            task = (
                f"From the saved memories below, find and report information relevant to: {question}\n"
                "Only report what is present in the memories. If nothing matches, say so."
            )
        else:
            if len(chosen) == 1:
                task = (
                    "Summarize the saved memory below in a few concise sentences. "
                    "Keep every claim grounded in the memory; do not add outside information."
                )
            else:
                related_note = (
                    f"These memories are related to: {query.strip()}\n" if query.strip() else ""
                )
                task = (
                    related_note
                    + "Summarize the following related saved notes together. Combine overlapping points, "
                    "keep important differences, and stay strictly within what the memories say. "
                    "Do not invent anything."
                )

        prompt = f"""{GROUNDING_RULES}

{task}

Saved memories:

{context}"""
        return self._generate(prompt)

    def key_points(self, memories: list[Memory], query: str = "") -> str:
        return self.summarize_many(memories, query=query, mode="key_points")

    def find_relevant(self, query: str, memories: list[Memory]) -> str:
        return self.summarize_many(memories, query=query, mode="find")

    # ------------------------------------------------------------------
    # Feature 3: Keyword extraction
    # ------------------------------------------------------------------
    def extract_keywords(self, text: str, max_keywords: int = 8, fallback: bool = True) -> list[str]:
        """Extract up to *max_keywords* useful keywords from *text*.

        Uses Gemini when available; otherwise (missing key / API error /
        disabled *fallback*) uses a simple local frequency-based extractor.
        Keywords are returned as a plain list of strings.
        """
        text = (text or "").strip()
        if not text:
            return []

        if self.client is None:
            return local_keywords(text, max_keywords) if fallback else []

        prompt = f"""Extract up to {max_keywords} concise, useful keywords or short keyphrases
from the note below. Keywords should help search and organize the note.
Only use words/phrases that actually appear in or clearly describe the note.
Do not invent unrelated topics.

Return ONLY a JSON list of strings, e.g. ["python", "project plan", "exam"].

Note:
{text[:4000]}"""
        try:
            raw = self._generate(prompt)
        except AIUnavailable:
            return local_keywords(text, max_keywords) if fallback else []

        keywords = _parse_keyword_list(raw, max_keywords)
        if not keywords and fallback:
            return local_keywords(text, max_keywords)
        return keywords

    # ------------------------------------------------------------------
    # Diagnostics
    # ------------------------------------------------------------------
    def status_message(self) -> str:
        if self.available:
            return f"Gemini ready ({self.model})"
        return self.unavailable_reason
