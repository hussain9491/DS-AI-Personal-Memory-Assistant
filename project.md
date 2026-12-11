# AI Personal Memory Assistant

## Project Overview

**AI Personal Memory Assistant** is a simple, beginner-friendly desktop application (Python + Tkinter)
that lets a user save personal notes, ideas, reminders, categorized + tagged information and memories,
find them again, and ask AI questions about them. Saved memories live in a single local JSON file -
no database, no cloud sync, no accounts.

The project demonstrates practical Data Structures (**Trie**, **Dictionary / Hash Table**, **Lists**)
in a real application, integrated with **Google Gemini** (Google GenAI SDK) for natural-language
understanding, grounded answering, summarization and keyword extraction. A strict rule is enforced
in every Gemini prompt: **answers and summaries may only use information that exists in the user's
saved memories; nothing may be invented.**

## Final Application Functionality

### Memory management
- **Create memories** - title (required), content (required), category (default *General*),
  free-form comma-separated **tags**. Each memory receives a **unique ID** (UUID4 hex) and a
  **creation date** (ISO timestamp).
- **View all memories** - dashboard lists every saved memory (title, category, created date);
  click any row to read it.
- **Read individual memories** - full title, content, category, tags, keywords, creation date
  shown in the editor + results preview.
- **Edit memories** - change title, content, category, tags of any saved memory; changes autosave
  and the search index is rebuilt.
- **Delete memories** - removes a memory after confirmation; dictionary + Trie + JSON are updated.
- **Autosave** - every create / edit / delete is written to disk immediately; memories are loaded
  automatically when the app starts; data survives restarts.
- **Clear feedback** - status bar shows success / error / info messages for every operation;
  validation errors (empty title / content), storage errors, AI errors and empty results are
  reported, never crash.

### Search
- **Keyword + title search** - case-insensitive matching over titles, content, category, tags and
  auto-extracted keywords; query tokens match content, full phrases match anywhere; ranked results
  (title matches > tag/category/keyword matches > content matches; shorter natural-language
  stopwords are ignored for matching).
- **Prefix search powered by the Trie** - `store.search_title_prefix("Py")` finds memories whose
  titles/keywords/tags contain words starting with `Py`, e.g. *Python Project* and
  *Python Learning Notes*. Searching `Py`, `py`, `Pyt`, `Python`... all work.
- **Natural-language retrieval** - `store.retrieve_for_ai("What did I save about my Python project?")`
  extracts meaningful query terms, returns the most relevant saved memories (best match first),
  returns an empty list for no match; a looser per-token fallback is tried before giving up.
- **Clear + restore search** - *Clear* removes the query and shows all memories again.
- **Search results section** - matching memories listed (title, category, tags) with a full preview;
  selecting a result loads it into the editor.

### AI assistant (Gemini)
In the AI panel the user can type any question, e.g. *"What did I save about my Python project?"*
- **Ask AI** (also **Ask AI** in the top search bar, Enter key, or a question piped from search):
  relevant memories are retrieved locally first; only those retrieved memories are sent to Gemini
  with strict instructions to answer **only** from them, say when information is not in the saved
  memories, and never invent facts. Sources (memory titles used) are shown under each answer.
  Empty retrieval returns a friendly "no relevant saved memories" message; no Gemini call is made.
- **Summarize Selected** - concise summary of the currently selected memory, grounded only in it.
- **Summarize Related** - finds *related* memories (shared tags, category, keywords, title words;
  or query/selected topic retrieval), summarizes them *together*, combining overlapping points
  while keeping what is actually written; lists which related notes were used.
- **Key Points** - extracts the most important points (bullets) from the selected memory + related
  notes, or from memories retrieved for a query, or from recent memories.
- **AI: Extract Keywords** (editor) - Gemini extracts up to 8 concise keywords/short keyphrases
  from the current title + content + tags; merged into the tags field. A local frequency-based
  keyword extractor is used when Gemini is unavailable or errors. Saved keywords are also
  auto-extracted locally for every memory and indexed for search.
- **Find relevant information** - natural-language Q&A + retrieval + *Summarize Related* /
  *Key Points* cover "find what I saved about X"; matching memories always appear in Search Results.
- **Organization** - categories (editable, previously used values suggested) + tags + searchable
  keywords; related-note discovery uses shared metadata.
- **Graceful degradation** - without `GEMINI_API_KEY`, without the `google-genai` package, with a
  network/API error, with an empty Gemini response, or with empty search results, a clear message
  is shown; **all local saving, editing, deleting, keyword search and JSON persistence keep
  working.** AI requests run in background threads; the window stays responsive; a busy indicator
  blocks duplicate AI calls. Error messages scrub the API key. Gemini calls are only made when a
  key is configured.

### Interface
Single-window modern (ttk "clam" theme, elevated cards, violet/indigo accent `#635bff`,
brand mark, status pills, icons, refined typography + spacing, clear hierarchy) interface:
1. **Header** - app title, tagline, saved-memory count, Gemini status, current model.
2. **Search bar** - query field + *Search* + *Ask AI* + *Clear*.
3. **Dashboard (left)** - *Saved Memories* list (title / category / created) + *+ New*.
4. **Editor (center top)** - *Create / Edit Memory*: title, category, tags, content, created date;
   *Add Memory* / *Save Changes*, *Delete*, *AI: Extract Keywords*, *Clear*.
5. **Search Results (center bottom)** - results list + preview; count + query shown.
6. **AI Assistant (right)** - scrollable transcript (You / Assistant / Sources); question field +
   *Ask AI*; *Summarize Selected*; *Summarize Related*; *Key Points*.
7. **Status bar** - color-coded feedback (green success / red error / gray info).

## Technologies and Libraries

- **Python 3.10+** (developed on 3.14); no type-checking framework required.
- **Tkinter** (+ `ttk`, `scrolledtext`, `messagebox`) - lightweight standard-library GUI.
- **Google GenAI SDK** (`google-genai`, `from google import genai`) - Gemini API integration.
- **Gemini model** - `gemini-3.5-flash` by default; override with `GEMINI_MODEL`.
- **python-dotenv** - reads `GEMINI_API_KEY` / optional settings from `.env`
  (a tiny built-in `.env` reader is used as fallback); a minimal `.env` reader fallback exists.
- **Python standard library** - `json`, `uuid`, `re`, `dataclasses`, `pathlib`, `os`, `threading`,
  `queue`, `collections.Counter`, `datetime`, `unittest`.
- **No database** - no SQL / PostgreSQL / MongoDB / Firebase / Neon / SQLite; no paid APIs;
  JSON file storage only.

## Data Structures Implemented and Their Actual Roles

### 1. Trie (prefix tree) - `memory_assistant/trie.py`
- `TrieNode.children: dict[str, TrieNode]`, `memory_ids: set[str]`, `is_word_end`.
- `Trie.insert(word, memory_id)` stores each word (lowercased) and records `memory_id` at every
  node along the word's path, so `search_prefix(prefix) -> list[memory_id]` is a single walk
  **O(len(prefix))**; returns matching ids sorted, `[]` when no word starts with the prefix.
- `find_words_with_prefix(prefix)` returns full-word suggestions; `contains_word`;
  `clear()` / `rebuild(entries)`.
- **Fed by `MemoryStore`**: every memory contributes tokens from its **title**, **category**,
  **tags**, and auto-extracted **keywords**. `MemoryStore.search_title_prefix("Py")` returns
  memories whose titles/keywords/tags contain words beginning with `Py`. The phrase example:
  *Py* -> *Python Project*, *Python Learning Notes*.
- The whole Trie is rebuilt from scratch after add / edit / delete, so it can never go stale;
  every id in the Trie always exists in the dictionary.

### 2. Dictionary / Hash Table - `MemoryStore.memories`
- `memories: dict[memory_id -> Memory]`. Unique ids (UUID4 hex).
- `get_memory(id)`, `add_memory(...)`, `update_memory(...)`, `delete_memory(...)`,
  `list_memories()`, `count()`. Direct id lookup is O(1) average; the Trie returns ids which are
  then dereferenced through this dictionary. `MemoryStore` also caches nothing else - JSON is the
  only persistence.

### 3. Lists
- `list_memories() -> list[Memory]`, `search(...) -> list[Memory]`, `search_keyword(...)`,
  `retrieve_for_ai(...) -> list[Memory]`, `related(...) -> list[Memory]`, `related_memories(...)`.
- Search results are scored `list[(score, Memory)]`, sorted, returned as a plain list;
  ranking checks title hits, tag/category hits, keyword hits (exact + Trie **prefix** + substring),
  content hits. `merge_keywords`, `normalize_tags`, keyword lists, tag lists, category lists.
- AI context is `list[Memory]`; related-note groups are `list[Memory]`; results shown in the UI
  are lists rendered into Treeviews.
- `Memory.tags: list[str]`, `Memory.keywords: list[str]`; internally `search` uses id **sets**
  for trie candidates + **dicts** for fast checks, but collections returned are lists.

### Supporting classes
- `Memory` (dataclass): `id`, `title`, `content`, `category`, `tags`, `created_at`, `keywords`;
  `to_dict()` / `from_dict()` (robust, fills defaults, rejects junk); `display_title`.
- `MemoryStore`: owns `memories` + `trie` + `storage`; `rebuild_keywords(memory)` uses
  `local_keywords(...)` frequency extraction + title/tag weighting; keywords are refreshed on
  add/edit; `related()` scores shared tags/category/keywords/title words (generic stopwords
  filtered) + relevance-search top-up; `categories()`, `all_tags()`, `keyword_suggestions()`.

## AI Integration (Gemini API)

- **SDK + client**: `genai.Client(api_key=os.environ["GEMINI_API_KEY"])`;
  calls `client.models.generate_content(model=..., contents=prompt)`; reads `response.text`.
- **Key configuration**: `.env` file in project root with `GEMINI_API_KEY=your_api_key_here`
  (see `.env.example`); `load_environment()` loads it without overwriting existing environment
  variables; key is **never hardcoded** in source; not printed or sent anywhere except Gemini;
  error strings are scrubbed of the key. `GEMINI_MODEL` optionally overrides the model;
  `MEMORY_DATA_FILE` optionally relocates `memories.json`.
- **Grounding**: `GROUNDING_RULES` prepended to every prompt. Gemini is instructed:
  answer ONLY from provided memories; never invent facts, names, dates or details; say when
  information is not in saved memories; mark partial answers; suggest what note would help;
  stay concise; attribute memory titles; refer to memories by title; no claims outside provided
  memories. Retrieved memory blocks include title, category, tags, created date, content
  (truncated per-memory); nothing from outside the user's memories is added.
- **Answer generation**: `answer(query, memories)` / `answer_query` / `natural_language_search`;
  natural-language queries are first matched locally; top-N relevant memories passed in;
  no retrieval -> `EMPTY_RESULTS_MESSAGE`, no API call; missing key / SDK error / API error /
  empty response -> `AIUnavailable` with a friendly message.
- **Summarization**: `summarize_memory(memory, mode="summary"|"key_points")`;
  `summarize_many(memories, query="", mode="summary"|"key_points"|"find", max_memories=...)`;
  `key_points(memories, query="")`; `find_relevant(query, memories)`. Prompts require staying
  strictly inside the provided notes; summarizing one note; summarizing multiple related notes;
  combining overlaps; extracting important points; finding relevant information; `max_memories`
  caps context size. Empty memories -> friendly message; no invention instructions repeated.
- **Keyword extraction**: `extract_keywords(text, max_keywords=8, fallback=True)` returns
  `list[str]`; Gemini is asked for a JSON list of concise keywords/short keyphrases that appear
  in / clearly describe the note, no invented topics; response parsing tolerates code fences,
  JSON lists, numbered/bulleted lists, comma-separated output, duplicates, case; local
  `local_keywords(...)` frequency extraction is used as fallback (and always used for on-disk
  `memory.keywords` indexing). Every memory's `keywords` field is auto-populated; users can merge
  AI-extracted keywords into tags.
- **Natural-language query understanding**: stopword filtering + tokenization + prefix/substring
  retrieval + relevance scoring feed Gemini; Gemini itself re-reads the user's question and
  answers in plain language; nothing outside saved memories is added.
- **Error handling**: missing `GEMINI_API_KEY`, missing `google-genai`, client construction
  failure, network/API exceptions, empty responses, invalid keyword JSON, empty results,
  invalid queries - all handled gracefully with status + transcript messages. Local features
  are independent of Gemini. `AIAssistant.status_message()`, `available`, `unavailable_reason`,
  `last_error`. Conversation context isn't sent across turns; each query retrieves fresh context.

## Local JSON Storage

- **File**: `memories.json` in project root (created automatically on first save; existing file
  loaded on startup); relocate with `MEMORY_DATA_FILE`.
- **Shape**:
  ```json
  {
    "memories": [
      {
        "id": "unique-hex-id",
        "title": "...",
        "content": "...",
        "category": "General",
        "tags": ["python", "exam"],
        "created_at": "2024-01-02T10:00:00",
        "keywords": ["python", "exam", "..."]
      }
    ],
    "saved_at": "2024-01-02T10:05:00"
  }
  ```
  A bare top-level list is also accepted on load. `saved_at` is informational.
- **Autosave**: `add_memory`, `update_memory`, `delete_memory` (and `clear`) call `_persist()`
  -> `JsonStorage.save(...)`, which writes JSON `indent=2`, `ensure_ascii=False`, creates parent
  directories, writes `memories.json.tmp`, then `os.replace(...)` for an **atomic** update.
  Changes are flushed immediately; nothing depends on in-memory-only state; data persists after
  closing. Save failure raises `StorageError`, shown to user; in-memory data isn't corrupted.
- **Load**: `JsonStorage.load()` returns `[]` when the file is **missing**, **empty**,
  **corrupt**, **wrong shape**, or unreadable; individual invalid entries are skipped;
  duplicate ids de-duplicated; missing fields are defaulted (new id, *General*, empty
  tags/keywords, current timestamp); a **backup** `memories.json.bak` is copied aside for
  invalid-JSON / undecodable / wrong-shape files when possible; a non-fatal `warning` is shown
  in the status bar; the app starts empty rather than crashing. Loaded memories rebuild the
  Trie + dictionary; keywords saved in JSON are retained.
- **No secrets in storage**: only memories + tags + keywords + timestamps; no API key is written
  to `memories.json`. The API key lives only in `.env` / environment.

## User Experience

- **Simple, clean, modern** styling; clear section titles; readable fonts; padded cards;
  scrollable lists + content; disabled *Delete* until something is selected; button labels change
  (*Add Memory* vs *Save Changes*); *New*/*Clear* reset the form; category combobox with
  existing categories; comma-separated tags; placeholder hints; transcript of AI conversation
  with **You** / **Assistant** / **Sources**; dashboard + results stay in sync after every
  change; search results preview; creation date shown; Gemini status + memory count in header;
  status bar feedback (success green / error red / info gray); confirmation dialog before
  delete; friendly empty states; graceful messages for missing key / API error / no results;
  window 1320x840, minimum 1040x680; runs offline for local features.
- **Typical interaction**:
  1. `python main.py`
  2. *+ New* -> title *Python Project*, category *Education*, tags *python, university*,
     content *"Building a memory assistant with a Trie + dictionary; submit Friday."* ->
     *Add Memory* -> status *Memory "Python Project" saved.*
  3. Search `Py` -> *Python Project*, *Python Learning Notes*; or `python project`.
  4. Ask AI *"What did I save about my Python project?"* -> grounded answer + sources.
  5. *Summarize Selected* / *Summarize Related* / *Key Points*.
  6. Edit title/tags/content + *Save Changes*; *Delete* + confirm; restart - data still there.

### Example interactions
```
User: Save "Python Project": building a Trie + dictionary app for Data Structures; tag python, exam
App : Memory "Python Project" saved.  (category, tags, created date shown; keywords auto-extracted)

User: Py
App : Search Results: Python Project, Python Learning Notes      (Trie prefix match)

User: What did I save about my Python project?
AI  : Based on your saved memories ... Trie prefix search, dictionary id lookup, lists for
      results, local JSON, deadline Friday ... Sources: Python Project
      (only what is actually in your notes; if it's not saved, it says so)

User: Summarize Selected
AI  : concise summary of the selected note only

User: Summarize Related
AI  : combined summary of related notes (shared tags/category/keywords); lists notes used

User: Key Points
AI  : bullet list of important points from selected + related memories

User: What did I save about my submarine holiday in Antarctica?
AI  : No relevant saved memories / not in your saved memories - nothing is invented

(no GEMINI_API_KEY)
App : AI features need a Gemini API key... Local saving, editing, deleting, keyword search
      still work.   (nothing crashes)
```

## How to Run

```bash
pip install -r requirements.txt      # google-genai + python-dotenv (tkinter ships with Python)
cp .env.example .env                 # then set GEMINI_API_KEY=your_api_key_here
python main.py
```

- Python 3.10+; Tkinter must be installed (Windows/macOS usually; Linux: `sudo apt install python3-tk`).
- Without `GEMINI_API_KEY`, everything local works; AI buttons show a clear message.
- Optional: `GEMINI_MODEL=...`, `MEMORY_DATA_FILE=...`.

### Tests
```bash
python -m unittest discover -s tests -v
```
28 tests: Trie correctness incl. the *Py* / *Python Project* + *Python Learning Notes* example;
keyword + tag normalization; dictionary CRUD; validation; search incl. natural-language retrieval;
related notes; categories/tags; Trie<->dictionary consistency; prefix + keyword + phrase search;
persistence reload; missing / empty / corrupt / wrong-shape / partially-invalid JSON + backup;
autosave; Gemini grounding prompts; query + memory inclusion; no-invention instructions;
summarization modes; keyword parsing + local fallback; API error conversion; secret scrubbing;
missing key; empty results; fake-Gemini + real Tkinter GUI tests (create / view / edit / delete /
search / AI ask / summarize widgets / async flow / graceful errors); GUI tests skipped
automatically when no display is available. A live check against the Gemini API was performed
with a real key (answer, summarize, related, key-points, keyword extraction, no-invention,
end-to-end GUI) when network + key were available.

## Project Structure

```
main.py                          entry point: python main.py
memory_assistant/
    __init__.py
    app.py                       Tkinter GUI + .env loading + main()
    memory_store.py              MemoryStore: dictionary + Trie + lists + search + CRUD
    trie.py                      Trie / TrieNode prefix index
    models.py                    Memory dataclass, ids, timestamps, tag normalization
    keywords.py                  tokenize, stopwords, local keyword extraction, merge
    storage.py                   JsonStorage: atomic JSON load/save, corrupt-file handling
    ai_assistant.py              AIAssistant: Gemini prompts + calls + keyword extraction
tests/test_core.py               unittest suite
requirements.txt                 google-genai, python-dotenv
.env.example                     configuration template
memories.json                    created automatically; your saved memories
project.md                       this documentation
Readme.md                        user-facing documentation
agent.md                         original project instructions
```

## Project Highlights

- Real Data Structures, not decoration: Trie prefix lookup + dictionary id lookup + list results
  drive actual search/retrieval; tested against the spec examples.
- Retrieval-augmented Gemini: only relevant *retrieved* memories are sent; strict no-invention
  grounding; sources shown; empty results + missing key + API errors handled.
- Full local CRUD + organization + autosave + safe JSON with atomic writes + corrupt backups.
- Honest local retrieval ranking; related-note discovery; keyword auto-extraction (local + Gemini).
- Responsive async Gemini calls; thread-safe Tkinter updates; clean modern simple UI with
  complete feedback; beginner-readable code; no database; no paid API; single `.env` key.

## Limitations

- **Retrieval is keyword/prefix + scoring, not embeddings/vector search**; a query that shares
  no words with a memory may miss it (Gemini only sees what retrieval finds). Best match
  quality depends on clear titles + tags + keywords.
- **Retrieval sends only top-N relevant memories** (default 5; related summaries up to ~8); not
  your entire database in one prompt; very long memories are truncated in AI context
  (local search still sees full content); no multi-turn memory inside Gemini - context is
  re-fetched per question; no conversation-history persistence for the AI transcript.
- **AI needs internet + valid `GEMINI_API_KEY`**; model availability/rate limits/quality depend
  on the Gemini account/region; `GEMINI_MODEL` may need adjusting; answers are not guaranteed
  correct even when grounded - verify important information; Gemini cannot know anything not in
  your saved memories (by design).
- **Simple local JSON** - single user, single file; no encryption, no authentication, no
  concurrent multi-process safety, no backups schedule, no cloud sync; concurrent edits from two
  windows can overwrite. Atomic write protects against partial writes; `.bak` only for
  corrupt-load scenarios.
- **Creation date only** (no last-edited timestamp); category + tag matching is exact-word /
  prefix + keyword based; local keyword extraction is frequency-based (Gemini extraction is
  better when keyed); stopword list is English-oriented; search matching is case-insensitive
  but not spelling-tolerant or synonym-based; content substring matching complements Trie
  prefix search.
- Summarization/key-points quality depends on Gemini; local `extract_keywords` fallback is
  simple; no image/audio memories; no reminders scheduling; no import/export beyond plain JSON;
  no dark-mode toggle (fixed light modern theme); no undo (delete confirmation instead);
  keyword extraction button relies on Gemini when configured but never blocks local tagging.
