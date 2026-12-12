# AI Personal Memory Assistant

## Project title and overview

**AI Personal Memory Assistant** is a complete local web application for saving personal
notes, reminders, ideas, tagged information, categorized memories, searching them, and using
Google Gemini for natural-language answers, summarization, related-note synthesis, key-point
extraction, and keyword extraction. The interface is a separate **React + TypeScript + Vite +
Tailwind CSS v4 + shadcn/ui** frontend in `GUI-frontend/`; Python supplies persistence,
retrieval, data structures, API routes, and Gemini integration. No database or cloud service is
used. Gemini is the only optional external API and requires `GEMINI_API_KEY`; local memories,
editing, and keyword search work without it. AI responses are strictly grounded in saved
memories and must not invent unsaved information.

The original Tkinter implementation remains in `memory_assistant/app.py`; `python main.py`
now starts the production web interface. The legacy desktop UI can be launched with
`python -m memory_assistant.app`.

## Final application functionality

### Memories
- **Create** a memory: title *(required)*, content *(required)*, category *(default General)*,
  comma-separated tags; auto-generated **unique UUID id**, **creation timestamp**, and locally
  extracted searchable keywords.
- **View** all saved memories, individual full memories, category, tags, keywords, created date;
  dashboard + search-results views; recent memories; category + tag statistics.
- **Edit** title, content, category, tags; `Save Changes`; selection syncs between lists/editor;
  reset with `Clear`; `New` creates a fresh memory.
- **Delete** selected memory with confirmation; removes dictionary entry + trie ids + JSON;
  `Dialog` + toast + status feedback.
- **Autosave** after add/edit/delete; restore on startup; data persists after closing.
- **Validation + feedback** for required fields, empty results, invalid JSON, storage errors,
  AI unavailable, API errors, successful actions, busy state.

### Search + organization
- Case-insensitive title + content + keyword search.
- **Trie prefix search**: `Py` finds `Python Project`, `Python Learning Notes`, etc.
- Categories + tags + automatically extracted keywords; suggested existing categories.
- Relevance scoring across title, full title phrase, content, tag, category, keyword,
  trie-prefix matches; exact + per-token matching.
- Natural-language stopword filtering; retrieval returns up to N best matching memories;
  per-token fallback; empty query returns memories; no-match returns an empty result.
- `search_keyword`, `search_title_prefix`, `retrieve_for_ai`, `find_relevant`, `related`,
  `related_memories`, `categories`, `all_tags`, `keyword_suggestions`.
- Related memories use shared tags, non-general category, shared keywords, shared title words,
  relevance-search top-up; results exclude the original and generic stopword collisions.
- Search results section with titles, categories, tags, count + query; click to view/edit;
  `Clear` restores memories.

### AI assistant
- Natural-language `Ask AI`, e.g. `What did I save about my Python project?`
- Local retrieval first; top relevant saved memories + user query in a strict Gemini prompt.
- Answer **only** from retrieved saved memories; no invented facts; explicitly say insufficient
  information; mark partial support; keep what is actually in notes; concise organized output;
  attribute memory titles; retrieved source titles displayed.
- If retrieval finds nothing, return `EMPTY_RESULTS_MESSAGE`; no Gemini call; friendly empty UI.
- `answer`, `answer_query`, `natural_language_search`.
- **Summarize Selected**: `summarize_memory(memory)`; concise, single-memory only.
- **Summarize Related**: find related notes or retrieve by query/selected memory;
  `summarize_many(memories, query, mode="summary")`; combine overlap; retain differences;
  list sources; selected + related memories; query fallback; recent memories.
- **Key Points**: `summarize_many(..., mode="key_points")`; important points as bullets;
  selected + related, query retrieval, or recent memories; only supported details.
- **Find relevant information**: ranked retrieval + answer + source list + `mode="find"`
  backend support + related/key-points UI.
- `key_points`, `find_relevant`.
- **AI Keywords**: `extract_keywords(text, max_keywords=8)`; concise words/short keyphrases;
  no invented topics; JSON-list request; tolerant parsing (code fences, JSON, lists,
  comma/newline output, duplicates, case); merge into tags; local frequency extraction fallback;
  `merge_keywords`. Local keywords are always built + indexed; Gemini extraction used when keyed.
- Gemini calls run asynchronously in browser; server uses background-safe per-request work;
  busy blocks duplicate AI requests; local CRUD remains available if AI fails.
- **Missing key**, missing `google-genai`, construction error, network error, invalid key,
  rate/API error, empty response, invalid keyword output, empty memories, invalid query:
  friendly `AIUnavailable` / HTTP error / UI message; no secret in output; no crash.
- `_safe_error` scrubs API key; `last_error`, `init_error`, `available`, `unavailable_reason`,
  `status_message`. `GEMINI_MODEL` overrides model; default `gemini-3.5-flash`.

## Technologies and libraries used

### Backend
- **Python 3.10+**
- **Google GenAI SDK** `google-genai`, `genai.Client`,
  `client.models.generate_content(model=..., contents=...)`, `response.text`
- **Google Gemini API**
- `Memory` dataclass
- `MemoryStore`, `Trie`, `JsonStorage`
- `json`, `uuid`, `re`, `threading`, `http.server`, `pathlib`, `mimetypes`, `urllib`,
  `queue`, `os`, `webbrowser`, `argparse`, `datetime`
- `Counter`, `set`, lists, dictionary
- `python-dotenv` + `_simple_dotenv` fallback
- `.env`: `GEMINI_API_KEY`, `GEMINI_MODEL`, `MEMORY_DATA_FILE`
- Standard `unittest`

### Frontend
- **React 19**
- **TypeScript**
- **Vite**
- **Tailwind CSS v4**
- **shadcn/ui** components: `Button`, `Card`, `CardHeader`, `CardTitle`, `CardDescription`,
  `CardContent`, `Input`, `Textarea`, `Badge`, `Tabs`, `TabsList`, `TabsTrigger`,
  `TabsContent`, `ScrollArea`, `Separator`, `Dialog`, `DialogContent`, `DialogHeader`,
  `DialogTitle`, `DialogDescription`, `DialogFooter`, `Toaster`
- shadcn **Radix UI** primitives; shadcn preset `radix-nova`; `components.json`
- **Lucide React** icons
- **Sonner** notifications
- **ThemeProvider** light/dark; dark black + dark-green default; `d` shortcut
- **Space Grotesk** + **Geist Variable** fonts
- `@/*` source alias
- `fetch`, `FormData` not required; JSON requests
- `crypto.randomUUID`, `localStorage` theme only (memories remain server-side JSON)

### Legacy UI
- Tkinter + ttk + `scrolledtext` + `messagebox`
- Existing tests + GUI features retained

## Data Structures implemented and actual roles

### Trie — `memory_assistant/trie.py`
```text
TrieNode.children: dict[char -> TrieNode]
TrieNode.memory_ids: set[memory_id]
TrieNode.is_word_end: bool
```
- `insert(word, memory_id)` lowercases words; ids are stored at each prefix node.
- `search_prefix(prefix) -> list[memory_id]`; **O(len(prefix))**; `[]` for no match;
  `find_words_with_prefix`, `contains_word`, `clear`, `rebuild`, `len`.
- `MemoryStore._rebuild_index` inserts **title words + category + tag + keyword words**.
- `MemoryStore.search_title_prefix` resolves returned ids through dictionary; scoring search
  unions trie candidates with content scans; `Py` finds `Python Project` because its `Python`
  word begins with `Py`.
- Rebuild after every mutation keeps trie + dictionary + JSON consistent; no stale ids.

### Dictionary / Hash Table — `MemoryStore.memories`
```python
memories: dict[memory_id -> Memory]
```
- Unique id key; `get_memory`, `add_memory`, `update_memory`, `delete_memory`, `list_memories`;
  O(1) average lookup; id generated with `uuid.uuid4().hex`.
- Values serialize with `Memory.to_dict`; invalid saved ids receive safe defaults on loading;
  duplicate ids de-duplicated.
- **Memory fields**: `id`, `title`, `content`, `category`, `tags`, `created_at`, `keywords`.
- `normalize_tags`, `merge_keywords`, `local_keywords`; tags are trimmed, empties removed,
  case-insensitive duplicates removed; `created_at` ISO local timestamp seconds.

### Lists
- `list_memories() -> list[Memory]`, `list_all`, `search`, `search_keyword`, `search_title_prefix`,
  `retrieve_for_ai`, `find_relevant`, `related`, `related_memories`.
- Search results list; `(score, memory)` ranking; sorted output; top-N `limit`;
  related-note list; retrieved-memory list; source list; query-token list; result lists in web UI.
- `tags: list[str]`, `keywords: list[str]`, `categories`, `all_tags`, keyword output lists.
- No replacement with database queries; dictionary + trie + lists are used in actual logic.

### JSON storage
Auxiliary persistence, not a replacement for required in-memory structures.

## AI integration and Gemini API functionality

### Configuration
```env
GEMINI_API_KEY=your_api_key_here
GEMINI_MODEL=gemini-3.5-flash   # optional
```
- `load_env()` in `web_app.py`; `load_environment()` in legacy app; `.env` at project root;
  no overwriting existing environment values; `.env.example`; no hardcoded key; `.gitignore`.
- Key only sent to Gemini client; not sent in memories; not logged; `***` scrubbing.

### Grounding prompts
`GROUNDING_RULES` requires Gemini to:
1. answer only from provided saved memories;
2. never invent/guess facts, names, dates, events, details;
3. say if memories don’t contain enough information;
4. suggest what kind of note would help when appropriate;
5. mark partial answers;
6. reorganize/condense/short-quote only actual content;
7. not claim outside knowledge;
8. concise, organized, beginner-friendly output;
9. attribute memory titles.

`format_memory_context(memories)` formats title/category/tags/created/content; per-memory
truncation; no hidden external context. User query and retrieved memories are separated in
prompt. Empty results short-circuit. Gemini receives no unsaved memories. Summarization prompts
separately require summary vs key-points vs find tasks and forbid outside additions.

### Gemini API calls
`_generate(prompt)` calls `client.models.generate_content`, returns non-empty `.text`, converts
SDK exceptions to `AIUnavailable`, scrubs key, shortens diagnostic output. No paid API;
Gemini access depends on user's available API key + model + quota + network. Retrieval is local
and Gemini doesn’t replace Trie/dictionary; Gemini receives already retrieved information.

## Local JSON storage

**`memories.json`**, UTF-8, human-readable, no SQL. `MEMORY_DATA_FILE` optional.
```json
{
  "memories": [
    {
      "id": "unique-hex-id",
      "title": "...",
      "content": "...",
      "category": "General",
      "tags": ["tag"],
      "created_at": "2024-01-02T10:00:00",
      "keywords": ["keyword"]
    }
  ],
  "saved_at": "..."
}
```
- `JsonStorage.load`: missing/empty files -> `[]`; invalid JSON -> `[]`; wrong shape -> `[]`;
  read/unicode errors -> `[]`; invalid entries skipped; fields defaulted; valid entries loaded;
  `warning`; optional `.bak`; invalid `memories` type handled; top-level list accepted.
- `JsonStorage.save`: JSON `indent=2`, `ensure_ascii=False`, temp `.tmp`, `os.replace`;
  parent directories; `StorageError`; called automatically by `_persist`.
- `saved_at`; `created_at`; no external DB; no API key in JSON.
- Web handlers lock shared store mutations/retrieval; atomic writes prevent partial JSON but not
  concurrent independent processes; local single-user scope.
- `memories.json.bak`, `memories.json.tmp`, `.env`, `__pycache__`, generated `dist`, node caches
  are ignored appropriately; user data isn’t intentionally overwritten.

## Final user experience + interface description

### Modern web GUI
```text
Fixed desktop sidebar | Sticky search header | Hero + workspace + status
Sidebar: Memory Vault, Dashboard, Memories, New Memory, AI Assistant, Categories & Tags,
         local JSON notice, dark workspace note
Header: natural-language search, Search, Ask AI, memory count, New, mobile brand
Hero: PRIVATE SECOND BRAIN, Remember everything. Ask anything., explanation,
      quick prompts, animated MemoryPulse
Stats: Saved memories, Categories, Tags, Searchable keywords
Workspace:
  Saved Memories / Results tabs + scrolling + empty states + recent
  Create / Edit + title/category/tags/content + created + validation +
      Add Memory / Save Changes / AI Keywords / Clear / Delete
  AI Assistant + Gemini status + scrolling transcript + sources +
      Summarize / Related / Key Points + question + Send
Footer + floating status + confirmation dialog + toasts
```
- **Black + dark-green** palette `#030504`, `#080d0a`, `#122118`, `#10b981`, `#34d399`,
  muted emerald-green, dark green borders/glow, red errors, green success; no random accent.
- Typography Space Grotesk + Geist; type scale; clean whitespace; radius; shadows; glass;
  padded professional cards; responsive grids; mobile scrolling; min/max readability.
- **Animations**: orbiting rings, pulsing core, scan, particles, breathing glow, shimmer,
  entrances, hover lift, border/glow changes, animated chat, typing, pulse, toast;
  `prefers-reduced-motion` disables motion; CSS-driven, not distracting.
- **Interactions**: forms + Enter submission where supported, keyboard focus, labels, safe delete,
  disabled busy, clear validation, auto source display, smooth scrolling, responsive actions,
  `d` theme shortcut, clear/reset, tag + category editing, readable dates.
- Offline local features; AI only needs key; no separate database setup.

### Example user interactions
```text
Create:
  + New → title "Python Project", category "Education", tags "python, project",
  content "Trie + dictionary + lists + JSON + Gemini; submit Friday" → Add Memory

Search:
  Py → Python Project / Python Learning Notes
  python project → ranked matches
  What did I save about my Python project? → retrieval + Ask AI

AI:
  Ask AI "What did I save about my Python project?" → answer + Sources
  Summarize Selected → concise selected-note summary
  Summarize Related → combined related-note summary + sources
  Key Points → bullets only from saved content
  AI Keywords → extracted tags merged into current note

Edit / delete:
  Select memory → modify → Save Changes
  Select memory → Delete → confirm

No match:
  submarine holiday in Antarctica → no saved memories; no invented answer

No Gemini key:
  local save/edit/delete/search work; AI shows add GEMINI_API_KEY;
  AI keyword extraction can use local fallback
```

## Project highlights

- Real required **Trie + dictionary + list** implementation; efficient prefix + ranked retrieval.
- Grounded Gemini; source attribution; summarization + keyword extraction; no unsupported claims.
- Safe atomic local persistence; invalid-data recovery; automatic keyword + trie rebuilding.
- Complete CRUD + search + organization + natural-language AI.
- Modern separate production frontend; accessible responsive polished animated dark-green design.
- Existing memories preserved; tested Python backend + shadcn/React production build; legacy UI.
- Beginner-readable structure; no unnecessary database/auth/cloud architecture.

## Limitations

- Trie/keyword + scoring retrieval, **not embeddings/vector search**; synonyms/spelling variants
  may miss; natural-language query needs at least meaningful shared terms; retrieval quality
  depends on clear notes; Gemini can't know unretrieved or unsaved content.
- Gemini output can be imperfect; verify critical information; no hallucination instruction
  doesn’t guarantee model perfection; no multi-turn Gemini context; no persisted AI transcript.
- Top-N retrieval; truncation; summarization context cap; no full-database prompting.
- Gemini key/network/model/quota dependent; `GEMINI_MODEL` may need changing.
- Local JSON plaintext; no encryption/auth/multi-user/cloud sync; no concurrent-process locking;
  no backups schedule; no arbitrary attachments; no reminders scheduling; no last-edited field.
- Single-memory categories + simple comma-separated tags; no advanced filters; no bulk operations;
  no undo; no dark screenshot export; light mode available but dark-green intended.
- Web UI requires Node to build production assets; runtime server itself is standard-library
  Python. Tkinter legacy requires OS Tk support.

## Run locally
```bash
pip install -r requirements.txt
cd GUI-frontend
npm install
npm run build
cd ..
# .env in project root: GEMINI_API_KEY=your_api_key_here
python main.py
```
Open `http://127.0.0.1:8765`. `python main.py --no-browser --port 9000`.
Legacy `python -m memory_assistant.app`.

### Verification
```bash
python -m unittest discover -s tests -v
cd GUI-frontend
npm run build
npm run lint
```
Core test count: **28**. Web API checks + real Gemini checks + Playwright rendering checks are
run when environment + browser + API access permit. Documentation describes only implemented,
verified features; live Gemini verification requires a valid key/network/model.
