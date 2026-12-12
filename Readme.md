# AI Personal Memory Assistant

A private, local **AI-powered personal memory vault**. Save notes, reminders, ideas, tagged
information, and important memories; search them instantly; and ask Gemini natural-language
questions, summaries, related-note syntheses, key points, and keyword extraction. Answers are
**grounded only in your saved memories—nothing is invented**.

The modern production web GUI lives in **`GUI-frontend/`**. The original Tkinter GUI remains
available as an optional legacy interface.

---

## Final outcome

### Memory management
- Create memories with **title**, **content**, **category**, and comma-separated **tags**.
- Automatic **unique ID**, **creation date**, and searchable keyword extraction.
- View all memories, read individual memories, inspect tags/category/source information.
- Edit title, content, category, and tags.
- Delete with confirmation.
- Create new / clear editor.
- Search by title, content, keyword, tag, category, prefix, or natural language.
- Separate **All** and **Search Results** views.
- Category suggestions, tag collections, related-note discovery.
- Clear success, error, empty-state, loading, and AI-busy feedback.
- Existing memories are preserved.

### Intelligent AI
- **Ask AI** in the top bar or AI panel.
- Natural-language queries such as `What did I save about my Python project?`
- Retrieval first finds relevant memories; only retrieved memories are sent to Gemini.
- Answer generation with **Sources** showing which memories were used.
- **Summarize Selected** memory.
- **Summarize Related** notes sharing tags, category, keywords, titles, or relevance.
- **Key Points** extraction.
- **AI Keywords** extraction merged into tags.
- Strict instruction to answer only from saved content; say when information is missing;
  not invent facts, names, dates, or details.
- No API call when no relevant memory is retrieved.
- Graceful handling of missing `GEMINI_API_KEY`, SDK/network/API errors, empty Gemini
  responses, invalid output, empty results, and invalid requests.
- API keys are read from environment/`.env`, never hardcoded, printed, or saved in `memories.json`;
  errors scrub secrets.

### Search data structures
- **Trie** prefix tree over title, category, tag, and keyword words.
- `Py` finds `Python Project`, `Python Learning Notes`, and similar titles.
- **Dictionary** `memory_id -> Memory`.
- **Lists** for memories, results, sources, related notes, tags, keywords, categories.
- Ranked keyword + prefix + content matching; stopword-aware natural-language retrieval.
- Search index updates after create, edit, delete; rebuilt safely from saved data.

---

## Modern web interface

Built with **React 19 + TypeScript + Vite + Tailwind CSS v4 + shadcn/ui** (Radix primitives,
Lucide icons, Sonner toasts). The `GUI-frontend` folder is separate from the Python backend.

### Black + dark-green professional design
- Black/near-black backgrounds and dark elevated cards.
- Dark emerald/green accents, glowing status details, dark-green tinted borders.
- Calm muted-green secondary text; red error states; green success states.
- **Space Grotesk** headings + **Geist** body; responsive type scale.
- Fixed navigation sidebar on desktop; responsive mobile layout.
- Three-column workspace: memories/results | create/edit | AI assistant.
- Animated dashboard **memory orb**, orbiting rings, scan, particles, pulse.
- Animated page entrances, stat cards, memory hover, chat entrance, typing indicator,
  shimmer, button transitions, gentle lift, live status.
- shadcn **Card**, **Button**, **Input**, **Textarea**, **Badge**, **Tabs**, **ScrollArea**,
  **Separator**, **Dialog** confirmation, **Sonner** notifications.
- Sticky translucent header, hero, quick prompts, recent memories, stats.
- Light/dark theme provider; dark + black + green is default. Press `d` outside an input to
  toggle theme.
- Visible keyboard focus, accessible labels, skip link, reduced-motion support.
- Simple, responsive, professional—not just a basic CRUD form.

### Feedback + interaction
- Enter submits search/forms/chat.
- Add / Save Changes, Clear, Delete, Search, Ask AI, AI Keywords.
- Summarize Selected / Summarize Related / Key Points.
- Validation messages; success + error toasts and status bar; disabled busy states.
- Scrollable lists/chat; source badges; creation date; category + tag display.
- Empty states invite first action; empty search suggests alternate keywords.
- Safe delete confirmation; editor selection syncs with memories/results.
- Save restores accurate `Memory saved` / `Memory updated` status.

---

## Technologies

### Python backend
- **Python 3.10+**
- Python standard library `http.server`, `threading`, `json`, `uuid`, `re`, `dataclasses`
- **Trie**, dictionary, lists, sets, `Counter`
- **Google GenAI SDK** (`google-genai`) for **Google Gemini API**
- Gemini model configured with `GEMINI_MODEL`; Gemini access with `GEMINI_API_KEY`
- `.env` loading via `python-dotenv`, with minimal standard-library fallback
- Local atomic JSON persistence; no Flask, FastAPI, SQL, PostgreSQL, MongoDB, Firebase,
  Neon, SQLite, Supabase, vector database, cloud storage, or paid API requirement

### Frontend
- **React 19**
- **TypeScript**
- **Vite**
- **Tailwind CSS v4**
- **shadcn/ui**
- **Radix UI** primitives
- **Lucide React** icons
- **Sonner** toast notifications
- `@fontsource-variable/geist`, `@fontsource-variable/space-grotesk`
- `fetch` JSON API
- shadcn `d` dark-mode shortcut
- Strict TypeScript checking + production Vite build

---

## How requests work

```text
Browser (React + shadcn + Tailwind)
        │  JSON /api/... requests
        ▼
Python ThreadingHTTPServer (web_app.py)
        │
        ├── MemoryStore
        │     ├── dict[memory_id -> Memory]
        │     ├── Trie prefix index
        │     ├── lists + relevance scoring + related-note discovery
        │     └── JsonStorage (atomic memories.json)
        │
        └── AIAssistant (memory_assistant/ai_assistant.py)
              ├── retrieved-memory prompts
              ├── strict no-invention grounding
              ├── Gemini answer / summary / key-points / keyword calls
              └── graceful error + secret scrubbing
```

### API endpoints
```text
GET    /api/status
GET    /api/memories
POST   /api/memories
GET    /api/memories/<id>
PUT    /api/memories/<id>
PATCH  /api/memories/<id>
DELETE /api/memories/<id>
GET    /api/search?q=...
GET    /api/search-prefix?q=...
POST   /api/ai/ask
POST   /api/ai/summarize
POST   /api/ai/summarize-related
POST   /api/ai/related
POST   /api/ai/key-points
POST   /api/ai/extract-keywords
```

---

## Local JSON persistence

File: **`memories.json`** in project root; no database. Optional `MEMORY_DATA_FILE` relocates it.

```json
{
  "memories": [
    {
      "id": "unique-hex-id",
      "title": "Python Project",
      "content": "Building a Trie + dictionary memory assistant",
      "category": "Education",
      "tags": ["python", "project"],
      "created_at": "2024-01-02T10:00:00",
      "keywords": ["python", "trie", "dictionary", "memory"]
    }
  ],
  "saved_at": "2024-01-02T10:05:00"
}
```

- Loaded on startup; **autosaved** after create / edit / delete; preserved across restarts.
- UTF-8 JSON, `indent=2`; temporary file + atomic `os.replace`.
- Missing, empty, corrupt, invalid, wrong-shape, or partially invalid files are handled safely;
  valid memories are recovered; invalid entries skipped; fields defaulted; duplicate IDs removed;
  possible `.bak` backup for corrupt files; load warnings shown.
- Save failures return a clear error; no secrets are written.
- Bare top-level lists are accepted on load.
- No API key in `memories.json`; key belongs in `.env` / environment.

---

## Run locally

### 1. Requirements
- Python **3.10+**
- **Node.js + npm**
- Git not required
- Gemini API key only for AI features; all local features work without it

### 2. Install
```bash
pip install -r requirements.txt

cd GUI-frontend
npm install
npm run build
cd ..
```

Windows PowerShell:
```powershell
pip install -r requirements.txt
Set-Location GUI-frontend
npm install
npm run build
Set-Location ..
```

### 3. Configure `.env`
Create `.env` in project root or copy `.env.example`:

```env
GEMINI_API_KEY=your_api_key_here
# GEMINI_MODEL=gemini-3.5-flash
# MEMORY_DATA_FILE=memories.json
```

If `.env` already exists, add `GEMINI_API_KEY`; don’t overwrite unrelated settings.

### 4. Start
```bash
python main.py
```

Open **http://127.0.0.1:8765** if it doesn’t open automatically.

Options:
```bash
python main.py --no-browser
python main.py --port 9000
python main.py --host 127.0.0.1
```

Frontend development (separate terminal):
```bash
python main.py --no-browser       # API + built frontend, or keep backend running
cd GUI-frontend
npm run dev                       # Vite at http://localhost:5173
```
Build frontend after changes with `npm run build`; then serve it from `python main.py`.

### Optional legacy Tkinter
```bash
python -m memory_assistant.app
```
Requires tkinter. On Linux install `python3-tk`. The web app is the recommended interface.

---

## Example user interactions

### Create
```text
Title: Python Project
Category: Education
Tags: python, project, data-structures
Content: Building an AI memory assistant using a Trie, dictionary, lists, JSON, and Gemini.
→ Add Memory → Memory “Python Project” saved.
```

### Search
```text
Py                                      → Trie prefix match
python project                          → ranked title/content/tag match
What did I save about my Python project? → natural-language retrieval
```
Click **Search**, or click **Ask AI**.

### Ask AI
```text
You: What did I save about my Python project?
AI: Based on your saved memory ... [only details actually in your notes]
Sources: Python Project, Python Learning Notes
```

Unanswerable question:
```text
What did I save about my submarine holiday in Antarctica?
→ No relevant saved memories / not in your saved memories; nothing invented.
```

### Summarize + organize
```text
Select memory → Summarize Selected
Select memory → Summarize Related
Type topic    → Key Points / Summarize Related
Editor        → AI Keywords → merged tags
```
### Edit / delete
```text
Select memory → change title/content/category/tags → Save Changes
Select memory → Delete → confirm
```

### Without Gemini key
Local create/view/edit/delete/search/JSON still work. AI requests show a clear instruction to
add `GEMINI_API_KEY`; local **AI Keywords** can fall back to simple keyword extraction.

---

## Tests
```bash
python -m unittest discover -s tests -v
```
Current Python suite: **28 tests** covering trie, dictionary, lists, CRUD, validation, ranked
prefix + keyword + natural-language search, related notes, categories/tags, keywords, persistence,
missing/corrupt/empty JSON recovery, autosave, strict Gemini grounding, retrieval context,
summarization modes, keyword parsing + fallback, API errors, key scrubbing, missing key, empty
results, Tkinter regression tests where a display is available.

```bash
cd GUI-frontend
npm run build      # TypeScript + production Vite build
npm run lint       # frontend lint
```
Separate web API checks verify memories CRUD, `Py` prefix search, search retrieval, status,
empty-results AI, update/delete, and corrupt/missing local storage through `MemoryStore`.
Browser rendering, animation presence, responsive layout, and UI interactions are verified when
Playwright + browser binaries are available. Real Gemini requests are verified when
`GEMINI_API_KEY`, network, and an available Gemini model are configured.

---

## Project structure

```text
main.py                         starts modern web app
web_app.py                      stdlib JSON API + production static server + web entry point

GUI-frontend/                   separate modern React + shadcn + Tailwind frontend
    src/App.tsx                 dashboard, editor, search, AI, dialogs, motion
    src/index.css               black/dark-green design system + animations
    src/components/ui/          shadcn/ui components
    src/components/theme-provider.tsx
    package.json
    vite.config.ts
    components.json             shadcn configuration

memory_assistant/
    app.py                      optional legacy Tkinter GUI + .env loading
    memory_store.py             MemoryStore: Trie + dictionary + lists + retrieval + CRUD
    trie.py                     Trie / TrieNode
    models.py                   Memory + IDs + timestamps + tags
    keywords.py                 tokenization + stopwords + keyword extraction + merge
    storage.py                  atomic + safe JSON
    ai_assistant.py             Gemini AIAssistant + prompts + output parsing

tests/                          Python unit + GUI regression tests
memories.json                   local saved memories (created when needed)
.env.example                    `GEMINI_API_KEY` + optional settings
requirements.txt                Python packages
project.md                      complete project documentation
Readme.md                       this guide
agent.md                        original instructions
```

---

## Limitations

- Retrieval uses **Trie + keyword + prefix + scoring**, not vector embeddings / semantic search;
  wording sharing no words with a saved note may miss it. Clear titles/tags/keywords help.
- Only **top-N relevant memories** are sent to Gemini (normally 5; related summaries up to 8);
  long memories are truncated in AI context but local search scans full saved content;
  no multi-turn Gemini memory; retrieved context is refreshed per query.
- Gemini output depends on retrieval + API availability + model + network + key + account limits;
  cannot answer from unsaved information; not guaranteed correct—verify important details.
  `GEMINI_MODEL` may need adjusting for models available to your account.
- Local JSON is **single-user, unencrypted, non-concurrent**; no authentication, encryption,
  cloud sync, backups schedule, or multi-process protection; atomic writes prevent partial files.
- Creation date only; no last-edited timestamp; no reminders scheduling; no image/audio memories;
  no calendar integration; no vector DB; no undo; no arbitrary sharing.
- Not for highly sensitive secrets in plaintext memories. Simple local personal notes.
- Light mode can be toggled, but black + dark-green is the intended default.
