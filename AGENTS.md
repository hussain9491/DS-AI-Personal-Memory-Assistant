# AGENTS.md

## Project layout

```
web_app.py          # Python stdlib HTTP server + API routes (/api/...)
main.py             # Entry point: python main.py
memory_assistant/   # Backend package (Trie, MemoryStore, models, storage, AI)
GUI-frontend/       # React 19 + Vite + Tailwind v4 + shadcn/ui SPA
tests/              # Python unittest suite (28 tests)
memories.json       # Local JSON storage (gitignored, created at runtime)
.env                # Secrets (gitignored; copy from .env.example)
```

## Entry points

- **Backend API + static server:** `python main.py` (binds `0.0.0.0:$PORT`, default 8765)
- **Legacy Tkinter GUI:** `python -m memory_assistant.app`
- **Frontend dev server:** `cd GUI-frontend && npm run dev` (proxy: `/api` -> `localhost:8765`)

## Required setup

1. Copy `.env.example` to `.env` and set `GEMINI_API_KEY`. AI features fail gracefully without it, but local memory CRUD/search work.
2. Frontend: `cd GUI-frontend && npm install` (node_modules gitignored).
3. Build frontend before running backend in production: `cd GUI-frontend && npm run build` (output -> `GUI-frontend/dist`, served by `web_app.py`).

## Commands

| Task | Command | Directory |
|------|---------|-----------|
| Run backend | `python main.py` | repo root |
| Run backend no browser | `python web_app.py --no-browser` | repo root |
| Run all Python tests | `python -m unittest discover -s tests -v` | repo root |
| Lint frontend | `npm run lint` | `GUI-frontend/` |
| Typecheck frontend | `npm run typecheck` | `GUI-frontend/` |
| Build frontend | `npm run build` | `GUI-frontend/` |
| Frontend dev server | `npm run dev` | `GUI-frontend/` |

Test/typecheck/lint order: `lint -> typecheck -> test` for Python; `lint -> typecheck -> build` for frontend.

## Environment variables

| Var | Where | Default | Notes |
|-----|-------|---------|-------|
| `GEMINI_API_KEY` | `.env` | (required for AI) | Never hardcode; never print |
| `GEMINI_MODEL` | `.env` | `gemini-3.5-flash` | |
| `MEMORY_DATA_FILE` | `.env` | `./memories.json` | JSON storage path |
| `HOST` | `.env` | `0.0.0.0` | |
| `PORT` | `.env` | `8765` | EthioDeploy/Render inject this |
| `VITE_API_URL` | Vercel env | (build-time) | Frontend reads at build time; required in prod |
| `CORS_ORIGINS` | backend env | (none) | Comma-separated; add Vercel domain |

## Architecture

- **No database, no Flask/FastAPI.** Backend is Python stdlib `http.server` + `ThreadingHTTPServer`.
- **Data structures:** `Trie` (prefix search), `dict` (id -> Memory), `list` (results). Rebuilt after mutations.
- **Persistence:** `memories.json` via atomic temp-file + `os.replace`. Missing/corrupt JSON starts empty with a `.bak` backup.
- **Frontend-backend:** React calls `apiUrl(path)` from `GUI-frontend/src/lib/apiConfig.ts`, which reads `VITE_API_URL` at **build time**. In prod, missing `VITE_API_URL` throws at build. Dev falls back to `http://localhost:8765`.
- **Vite dev proxy:** `/api` -> `http://localhost:8765` (dev only).
- TypeScript: strict, `noUnusedLocals`, `noUnusedParameters`, `verbatimModuleSyntax`, `@` alias -> `./src/*`.

## Gotchas

- `memories.json`, `.env`, `node_modules/`, `dist/`, `__pycache__/` are all gitignored — do not commit them.
- `VITE_API_URL` is substituted at Vite **build** time, not runtime. Changing it requires a frontend rebuild/redeploy.
- Python tests import from repo root; run from repo root, not from `tests/`.
- GUI-frontend is a separate npm project; do not run npm commands from repo root.
- Do not add database integrations or paid services per project constraints (see `agent.md`).
