# AI Personal Memory Assistant

A simple, modern **Python + Tkinter** desktop app that saves your personal notes, ideas,
reminders, tagged + categorized information and memories, lets you search them instantly,
and uses **Google Gemini** to answer natural-language questions, summarize notes, extract
key points, and pull out keywords - **answering only from what you actually saved; nothing
is invented.** Everything stays on your machine in a local JSON file. No database, no cloud,
no paid API, only a free Gemini API key for AI features.

Built as a university **Data Structures** project. Runs as `python main.py`.

---

## Final outcome

A fully working application in which you can:

- **Save memories** - title, content, category, comma-separated tags; auto unique ID +
  creation date; auto-extracted searchable keywords. Title + content required; clear
  success / error feedback.
- **View memories** - dashboard of all saved memories (title, category, created); click to
  read full details in the editor + results preview.
- **Edit memories** - change title, content, category, tags; *Save Changes*; autosaved.
- **Delete memories** - *Delete* + confirmation; removes from memory, search index and JSON.
- **Search** - keyword + title search; case-insensitive; **Trie prefix search** (`Py` finds
  *Python Project*, *Python Learning Notes*); ranked results (title / tag / category /
  keyword / content); natural-language retrieval; results list + preview; *Clear* restores
  everything.
- **Ask AI** - natural-language questions such as *"What did I save about my Python
  project?"*; relevant memories are retrieved locally; Gemini answers **only** from those
  memories; **Sources** (memory titles used) are shown; says when nothing relevant is saved
  instead of inventing; transcript view.
- **Summarize** - *Summarize Selected* (one memory); *Summarize Related* (combines related
  notes - shared tags, category, keywords, title words); *Key Points* (important bullets
  from selected + related, a query, or recent notes).
- **Smart organization** - categories + tags + auto-keywords; suggested existing categories;
  `related()` discovery; keyword prefix suggestions; **AI: Extract Keywords** merges Gemini-
  (or locally-) extracted keywords into tags.
- **Persistence** - `memories.json`; loaded at startup; every change autosaved atomically;
  data survives restarts; missing / empty / invalid / corrupt JSON never crashes; corrupt
  files are backed up (`.bak`); invalid entries are skipped; defaults filled in.
- **Graceful degradation** - no `GEMINI_API_KEY`, no network, Gemini API error, empty
  response, no results, invalid input: clear messages; **all local features keep working
  without Gemini**; API key is scrubbed from error output and never stored in `memories.json`;
  never hardcoded.

## User experience

Clean ttk interface (light modern theme, violet/indigo accent, brand mark, status pills,
icons, refined typography, elevated cards, scrolling, padding, clear visual hierarchy):

1. **Header** - title + tagline, saved-memory count, Gemini status + model.
2. **Search bar** - query + *Search* + *Ask AI* + *Clear* (Enter supported).
3. **Saved Memories** - left dashboard list; *+ New*.
4. **Create / Edit Memory** - title, category, tags, content, created date;
   *Add Memory* / *Save Changes*, *Delete*, *AI: Extract Keywords*, *Clear*.
5. **Search Results** - matching memories + preview; count + query; result count;
   selecting loads a memory.
6. **AI Assistant** - scrollable *You* / *Assistant* / *Sources* transcript; question field
   (Enter supported); *Ask AI*; *Summarize Selected*; *Summarize Related*; *Key Points*.
7. **Status bar** - green success / red error / gray info messages.

AI requests run in background threads; the window stays responsive; duplicate AI calls are
blocked while Gemini is working.

### Example session

```
1. + New -> Title "Python Project", Category "Education", Tags "python, exam",
   Content "Building a memory assistant with a Trie and dictionary; submit Friday."
   -> Add Memory -> Memory "Python Project" saved.

2. Search box: Py            -> Python Project, Python Learning Notes   (prefix search)
3. Ask AI: What did I save about my Python project?
   -> answer using only your saved notes + Sources: Python Project, ...
4. Summarize Selected        -> concise summary of the selected note
5. Summarize Related         -> combined summary of related saved notes
6. Key Points                -> bullet list of important points
7. Edit title/tags/content   -> Save Changes
8. Delete                    -> confirm -> removed
9. Close, reopen             -> everything still there (memories.json)
10. Ask AI about something you never saved
    -> "No relevant saved memories" / "not in your saved memories" - no invention
```

## Technologies

- **Python 3.10+** (standard library; no framework bloat)
- **Tkinter + ttk** - lightweight GUI (`scrolledtext`, `messagebox`, tree views)
- **Google GenAI SDK** - `google-genai` package, `genai.Client`, `models.generate_content`
- **Google Gemini API** - default model `gemini-3.5-flash`; override `GEMINI_MODEL`
- **python-dotenv** - `.env` loading (simple built-in fallback)
- **JSON** - local persistent storage; **no SQL / database / Firebase / MongoDB / Neon**;
  no paid APIs; no authentication; no accounts

## Data Structures (genuinely used, not decorative)

### 1. Trie (prefix tree)
`memory_assistant/trie.py`. Nodes hold `children`, `memory_ids`, `is_word_end`. Every memory
inserts lowercase words from its **title**, **category**, **tags**, **keywords**. Memory ids
are recorded along each word's path, so `search_prefix(prefix)` returns matching ids in
**O(len(prefix))**. `find_words_with_prefix`, `contains_word`, `rebuild`, `clear`.
Powering `MemoryStore.search_title_prefix("Py")`. **Py** -> **Python Project** /
**Python Learning Notes**. Rebuilt after every add / edit / delete so it never goes stale.

### 2. Dictionary / Hash Table
`MemoryStore.memories: dict[memory_id -> Memory]`. Unique UUID4 ids; `get_memory(id)`
O(1) average; add / update / delete / list. Trie returns ids; dictionary resolves ids to
memory objects. `Memory.to_dict()` / `from_dict()` for JSON.

### 3. Lists
`list_memories() -> list`, `search(...) -> list`, `search_keyword`, `retrieve_for_ai`,
`related`, `related_memories`; scored `(score, memory)` lists sorted; returned result lists;
`tags`, `keywords`, `category` collections; AI context lists; related-note lists. Ranked
keyword search checks title / tag / category / keyword / content, exact phrase + per-token +
prefix hits, natural-language stopword filtering; `retrieve_for_ai` returns top-N relevant
memories with fallback; `related` scores shared metadata + relevance top-up; `merge_keywords`;
`normalize_tags`; local `local_keywords`.

## AI integration (Gemini)

- `AIAssistant(api_key=..., model=...)`; key from **`GEMINI_API_KEY`** in `.env`
  (`GEMINI_API_KEY=your_api_key_here`; see `.env.example`); **never hardcoded**;
  `load_dotenv()`; never printed. Optional `GEMINI_MODEL`; optional `MEMORY_DATA_FILE`.
- **Grounding**: strict prompt rules - answer/summarize ONLY from provided memories; no
  invented facts / names / dates / details; explicitly say when saved memories don't contain
  the answer; mark partial support; attribute titles; suggest which note would help; concise
  well-organized output; no claims outside provided memories.
- **What Gemini does**: natural-language query understanding; answering questions over
  retrieved memories; summarize one memory; summarize multiple related notes; extract
  important points; find relevant information; extract keywords/short keyphrases. Input per
  request = user query + retrieved `Memory` blocks (title, category, tags, created, content;
  per-memory truncation; N relevant memories, default 5; related summaries up to ~8).
- **APIs**: `answer`, `answer_query`, `natural_language_search`, `summarize_memory`,
  `summarize_many`, `key_points`, `find_relevant`, `extract_keywords`; modes `summary` /
  `key_points` / `find`. `EMPTY_RESULTS_MESSAGE`, `AIUnavailable`.
- **Fallbacks**: local retrieval + local frequency keyword extraction; keyword extraction
  falls back when Gemini unavailable / errors; local keyword `keywords` field always built;
  missing key / SDK / API error / empty response / invalid output handled; empty results
  short-circuit without an API call; `status_message`, `available`, `unavailable_reason`;
  `init_error`, `last_error`; key scrubbed from error messages.

## Local JSON storage

`memories.json` in project root (auto-created); `MEMORY_DATA_FILE` relocates.

```json
{
  "memories": [
    {
      "id": "unique-hex-id",
      "title": "Python Project",
      "content": "...",
      "category": "Education",
      "tags": ["python", "exam"],
      "created_at": "2024-01-02T10:00:00",
      "keywords": ["python", "project", "trie", "dictionary"]
    }
  ],
  "saved_at": "2024-01-02T10:05:00"
}
```

- Load at startup; autosave on create / edit / delete; atomic temp-file + `os.replace`;
  `indent=2`; UTF-8; parent dirs created. Bare top-level lists accepted. Missing / empty /
  invalid / unreadable / wrong-shape files start empty (+`.bak` backup attempt for corrupt
  content); invalid entries skipped; duplicates removed; fields defaulted; `warning` shown;
  `StorageError` shown on save failure; nothing else in app depends on the file. No API key
  in the JSON. **No SQL / PostgreSQL / MongoDB / Firebase / Neon / SQLite.**

## Run locally

```bash
git clone ...                 # or just open this folder
cd "DS-AI Personal Memory Assistant"

python -m venv .venv          # optional
.venv\Scripts\activate        # Windows  (source .venv/bin/activate on macOS/Linux)

pip install -r requirements.txt

# create .env in project root:
#   GEMINI_API_KEY=your_api_key_here
#   GEMINI_MODEL=gemini-3.5-flash      (optional)
cp .env.example .env          # then edit .env

python main.py
```

**Requirements**: Python 3.10+, tkinter (Windows/macOS normally included; Linux:
`sudo apt install python3-tk`), internet + Gemini API key *only for AI features*.
Get a key from Google AI Studio. Everything local works without it.

### Tests

```bash
python -m unittest discover -s tests -v
```

Covers Trie, dictionary CRUD, lists, ranking, natural-language retrieval, related notes,
categories/tags, keywords, JSON persistence + corrupt/missing/empty handling, autosave,
Gemini grounding prompts, summarization modes, keyword extraction + fallback, key scrubbing,
API error conversion, empty results, missing key, Tkinter GUI create/view/edit/delete /
search / AI / async / error flows (skipped if no display). Real Gemini calls verified when
a key + network are available.

## Project structure

```
main.py
memory_assistant/
    app.py            Tkinter GUI + .env + main()
    memory_store.py   MemoryStore (dictionary + Trie + lists + search + CRUD + persistence)
    trie.py           Trie / TrieNode
    models.py         Memory, ids, timestamps, tag normalization
    keywords.py       tokenize, stopwords, keyword extraction, merge
    storage.py        JsonStorage (atomic + safe JSON)
    ai_assistant.py   Gemini AIAssistant
tests/test_core.py
requirements.txt
.env.example
memories.json         created automatically
project.md            full project documentation
Readme.md             this file
agent.md              original instructions
```

## Limitations

- Keyword + Trie-prefix + scoring retrieval, **not vector embeddings / semantic search**;
  queries sharing no words with a memory may miss it; retrieval quality improves with clear
  titles, tags, keywords. Only top-N relevant memories are sent to Gemini; very long notes
  are truncated in AI context (local search scans full content); Gemini sees only retrieved
  memories - it cannot answer from unsaved information; output should be verified.
- AI needs valid `GEMINI_API_KEY`, network, and an available Gemini model; model choice,
  rate limits and quality depend on your API account; `GEMINI_MODEL` may need changing;
  no multi-turn AI memory inside Gemini; transcript not persisted.
- Simple single-user local JSON: no encryption, auth, backups schedule, cloud sync, or
  multi-process concurrent editing; atomic writes prevent partial files but not two writers.
- Creation date only (no last-edited); no reminders scheduling; no image/audio memories;
  no import/export beyond plain JSON; no undo; English-oriented stopwords; no
  spelling/synonym matching; fixed light theme; tag matching exact + prefix + keyword;
  local keyword extraction is frequency-based.
- Not for storing highly sensitive secrets: memories are plain JSON on disk.
