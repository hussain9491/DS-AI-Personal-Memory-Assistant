# AI Personal Memory Assistant
[Live link](#https://aipersonalmemoryassistant.vercel.app/)
> **AI-powered personal memory vault** — Save notes, reminders, ideas, and tagged information; search them instantly; and ask Google Gemini natural-language questions grounded only in your saved memories. Features multi-user isolation via Supabase Row Level Security, JWT authentication, Trie-based keyword search, and AI-driven summarization and keyword extraction.

---

## Table of Contents

- [Project Overview](#project-overview)
- [Tech Stack](#tech-stack)
- [System Architecture Diagram](#system-architecture-diagram)
- [Application Workflow Diagram](#application-workflow-diagram)
- [Authentication & Multi-user Architecture](#authentication--multi-user-architecture)
- [Memory Management](#memory-management)
- [AI Integration](#ai-integration)
- [Project Folder Structure](#project-folder-structure)
- [Local Installation & Setup](#local-installation--setup)
- [Database Setup](#database-setup)
- [Deployment Architecture](#deployment-architecture)
- [Security Considerations](#security-considerations)
- [Future Improvements](#future-improvements)
- [API Reference](#api-reference)
- [Testing](#testing)

---

## Project Overview

The **AI Personal Memory Assistant** is a full-stack web application that helps users capture, organize, search, and query their personal memories using AI. Users can save notes with titles, content, categories, and tags; retrieve them through keyword, prefix, or natural-language search; and ask Gemini to answer questions, summarize notes, extract key points, and generate keywords — all grounded strictly in saved memories.

### Key Features

| Feature | Description |
|---------|-------------|
| **Memory CRUD** | Create, read, update, delete memories with title, content, category, and tags |
| **Keyword Search** | Trie-based prefix search (`Py` finds `Python Project`) + ranked keyword search across title, content, category, tags |
| **Natural-language Search** | Ask questions like "What did I save about my Python project?" — Gemini answers using only retrieved memories |
| **AI Summarization** | Summarize a single memory, related memories, or extract key points |
| **Keyword Extraction** | AI-powered keyword extraction with local fallback |
| **Multi-user Isolation** | Row Level Security ensures users only access their own memories |
| **JWT Authentication** | ES256-signed JWT verification via Supabase JWKS with legacy HS256 fallback |
| **React Frontend** | Modern shadcn/ui interface with Tailwind CSS v4, loading states, and error recovery |
| **Lazy Loading** | Memories loaded on-demand per authenticated user |

---

## Tech Stack

| Layer | Technology | Purpose |
|-------|-----------|---------|
| **Frontend** | React 19 + TypeScript + Vite | UI framework, type safety, fast builds |
| **Frontend Styling** | Tailwind CSS v4 + shadcn/ui | Component library, responsive dark theme |
| **Frontend Icons** | Lucide React | Iconography |
| **Frontend Notifications** | Sonner | Toast notifications |
| **Backend** | Python 3.10+ + `http.server` (stdlib) | Lightweight threaded web server, no Flask/FastAPI dependency |
| **Database** | Supabase PostgreSQL | Multi-user storage with Row Level Security |
| **Auth** | Supabase Auth + JWT (ES256 via JWKS) | User authentication and token verification |
| **AI** | Google Gemini API (`google-genai` SDK) | Natural-language Q&A, summarization, keyword extraction |
| **Data Structures** | Trie, Dictionary/Hash Table, Lists | Prefix search, O(1) lookups, ranked retrieval |
| **Deployment** | Google App Engine Flexible / Vercel | Cloud hosting for backend and frontend |
| **Configuration** | `python-dotenv` + `.env` | Environment variable management |

---

## System Architecture Diagram

```mermaid
flowchart TD
    User((User)) -->|HTTPS/JSON| Frontend[React Frontend<br/>GUI-frontend/]
    Frontend -->|JWT Bearer Token| Backend[Python Backend<br/>web_app.py]
    Backend -->|Verify JWT via JWKS| SupabaseAuth[Supabase Auth]
    Backend -->|RLS-scoped queries| SupabaseDB[(Supabase PostgreSQL<br/>memories table)]
    Backend -->|Retrieved memories| Gemini[Google Gemini API]
    Gemini -->|AI answer| Backend
    Backend -->|JSON response| Frontend
    
    style User fill:#f9f,stroke:#333
    style Frontend fill:#bbf,stroke:#333
    style Backend fill:#bfb,stroke:#333
    style SupabaseDB fill:#fbb,stroke:#333
    style Gemini fill:#ff9,stroke:#333
```

### Data Flow

1. **Authentication**: User signs in via Supabase Auth → receives JWT access token
2. **Request**: Frontend sends API request with `Authorization: Bearer <token>`
3. **Validation**: Backend verifies JWT signature/expiry/issuer/audience via Supabase JWKS
4. **Authorization**: Supabase RLS enforces `auth.uid() = user_id` on all table operations
5. **Processing**: Backend performs CRUD/search/AI operations scoped to the authenticated user
6. **Response**: JSON response returned to frontend

---

## Application Workflow Diagram

```mermaid
flowchart TD
    Start([User lands on app]) --> AuthNeeded{Authenticated?}
    AuthNeeded -->|No| Login[Login/Signup via Supabase]
    AuthNeeded -->|Yes| Dashboard[Dashboard loads memories]
    
    Login -->|Success| Dashboard
    Login -->|Failure| Login
    
    Dashboard -->|Create memory| Create[Create Memory<br/>title + content + category + tags]
    Dashboard -->|Search| Search[Search Memories]
    Dashboard -->|Ask AI| AskAI[Ask AI Question]
    
    Create -->|Validate| SaveToDB[(Save to Supabase<br/>RLS: auth.uid() = user_id)]
    SaveToDB -->|Reload| Dashboard
    
    Search -->|Trie prefix + keyword search| SearchResults[Search Results]
    SearchResults -->|View memory| ViewMemory[View Memory Details]
    
    AskAI -->|Retrieve memories| Retrieve[Retrieve user's memories<br/>RLS-scoped]
    Retrieve -->|Send to Gemini| Gemini[Google Gemini API<br/>Grounded in memories only]
    Gemini -->|AI Answer| AIResponse[Display Answer + Sources]
    
    ViewMemory -->|Summarize| Summarize[Summarize Memory / Key Points]
    Summarize -->|Gemini| AIResponse
    
    style Start fill:#f9f,stroke:#333
    style Dashboard fill:#bbf,stroke:#333
    style SaveToDB fill:#fbb,stroke:#333
    style Gemini fill:#ff9,stroke:#333
```

### Complete User Journey

```
1. Signup/Login
   └─ User registers via Supabase Auth (email + password)
   └─ Supabase issues JWT access token (ES256-signed)
   └─ Frontend stores token in memory state

2. Authentication
   └─ Every API request includes `Authorization: Bearer <access_token>`
   └─ Backend verifies JWT via Supabase JWKS (ES256 public key)
   └─ Backend extracts `user_id` from JWT `sub` claim

3. Create Memory
   └─ User fills title, content, category, tags in editor
   └─ Frontend POSTs to `/api/memories` with JWT
   └─ Backend creates SupabaseMemoryStore bound to user_id
   └─ Supabase RLS enforces `auth.uid() = user_id` on INSERT
   └─ Memory saved with unique UUID, timestamps, extracted keywords

4. Retrieve Memories
   └─ User loads dashboard or searches
   └─ Frontend GETs `/api/memories` or `/api/search?q=...`
   └─ Backend queries Supabase with `WHERE user_id = auth.uid()`
   └─ Only the current user's memories are returned

5. AI Processing
   └─ User asks natural-language question
   └─ Backend retrieves user's memories (RLS-scoped)
   └─ Retrieved memories + query sent to Gemini
   └─ Gemini answers strictly from provided memories (grounding rules)
   └─ Answer + source memory titles returned to frontend

6. Logout / Account Switch
   └─ Frontend clears auth state, memories, editor
   └─ New user logs in → fresh memory load scoped to new user_id
```

---

## Authentication & Multi-user Architecture

### Authentication Flow

```
User → Supabase Auth (signup/login) → JWT Access Token
                                     ↓
                              Frontend stores token
                                     ↓
                              Every API call: Authorization: Bearer <token>
                                     ↓
                              Backend verifies JWT via Supabase JWKS
                                     ↓
                              Extracts user_id from JWT sub claim
                                     ↓
                              Backend creates per-request SupabaseMemoryStore
                                     ↓
                              Supabase RLS enforces auth.uid() = user_id
```

### JWT Verification

The backend verifies JWTs using two methods:

| Algorithm | Method | When Used |
|-----------|--------|-----------|
| **ES256** | Supabase JWKS public key (kid-based lookup) | Current Supabase signing key (ECC/P-256) |
| **HS256** | Shared secret (`SUPABASE_JWT_SECRET`) | Legacy tokens only, if a genuine secret is configured |

**Claims verified:**
- ✅ Signature (via JWKS public key or shared secret)
- ✅ Expiration (`exp`)
- ✅ Issuer (`iss` = `https://<project>.supabase.co/auth/v1`)
- ✅ Audience (`aud` = `authenticated`)
- ✅ Role (`role` = `authenticated`)
- ✅ Subject (`sub` = user_id, required and non-empty)

**Key rotation:** JWKS cache is invalidated and refreshed when a `kid` is not found, supporting automatic key rotation.

### Multi-user Isolation (Three-Layer Defense)

| Layer | Mechanism | Enforcement Point |
|-------|-----------|-------------------|
| **1. Application** | `user_id` extracted from JWT, bound to per-request store | `web_app.py` route handler |
| **2. Query Filter** | Every Supabase query includes `.eq("user_id", self._user_id)` | `supabase_store.py` CRUD methods |
| **3. Database RLS** | `auth.uid() = user_id` on SELECT, INSERT, UPDATE, DELETE | PostgreSQL Row Level Security |

**Result:** User A can never read, update, or delete User B's memories — even if they guess the memory ID. RLS policies return empty result sets or affect zero rows for cross-user operations.

---

## Memory Management

### Data Model

| Field | Type | Description |
|-------|------|-------------|
| `id` | UUID (hex) | Unique identifier, auto-generated |
| `user_id` | UUID | Foreign key to `auth.users`, ownership |
| `title` | TEXT | Memory title (required) |
| `content` | TEXT | Memory body text (required) |
| `category` | TEXT | Category label, defaults to "General" |
| `tags` | JSONB | Array of free-form tags |
| `keywords` | JSONB | Auto-extracted searchable keywords |
| `created_at` | TIMESTAMPTZ | Creation timestamp |
| `updated_at` | TIMESTAMPTZ | Last modification timestamp |

### CRUD Operations

| Operation | Endpoint | RLS Policy |
|-----------|----------|------------|
| Create | `POST /api/memories` | `WITH CHECK (auth.uid() = user_id)` |
| Read (list) | `GET /api/memories` | `USING (auth.uid() = user_id)` |
| Read (single) | `GET /api/memories/:id` | `USING (auth.uid() = user_id)` |
| Update | `PUT/PATCH /api/memories/:id` | `USING` + `WITH CHECK (auth.uid() = user_id)` |
| Delete | `DELETE /api/memories/:id` | `USING (auth.uid() = user_id)` |

### Search Mechanisms

| Search Type | Method | Use Case |
|-------------|--------|----------|
| **Trie Prefix** | `search_title_prefix("Py")` | Fast O(len(prefix)) prefix matching on titles/categories/tags/keywords |
| **Keyword** | `search_keyword("python")` | Ranked scoring across title, content, category, tags, keywords |
| **Natural Language** | `retrieve_for_ai("What did I save about...?")` | Returns all memories for Gemini semantic matching |
| **Related** | `related(memory_id)` | Finds memories sharing tags, category, keywords, title words |

### Trie Data Structure

The Trie indexes every word from memory titles, categories, tags, and keywords:
- Each node stores memory IDs whose words pass through it
- Prefix search is O(len(prefix)) — a single tree walk
- Rebuilt from scratch after every mutation (add/edit/delete)
- Scoped to the current user only

---

## AI Integration

### Gemini Capabilities

| Feature | Endpoint | Description |
|---------|----------|-------------|
| Natural-language Q&A | `POST /api/ai/ask` | Answer questions using only retrieved memories |
| Summarize | `POST /api/ai/summarize` | Summarize a single memory |
| Summarize Related | `POST /api/ai/summarize-related` | Summarize a memory + related notes |
| Key Points | `POST /api/ai/key-points` | Extract key points as bullets |
| Extract Keywords | `POST /api/ai/extract-keywords` | Extract searchable keywords from text |

### AI Workflow

```
User Question
    │
    ▼
Backend retrieves user's memories (RLS-scoped, limit=50)
    │
    ▼
Memories formatted as context block (title, category, tags, created, content)
    │
    ▼
Grounding rules + query + context sent to Gemini
    │
    ▼
Gemini generates answer strictly from provided memories
    │
    ▼
Answer + source memory titles returned to frontend
```

### Grounding Rules (Strict)

Gemini is instructed to:
1. Answer **ONLY** from saved memories — never invent facts, names, dates, or details
2. Say clearly if memories don't contain enough information
3. Reorganize/condense existing content only — no new information
4. Mark partial answers when only some information is available
5. Keep answers concise and well-organized with source attribution

### Graceful Degradation

| Scenario | Behavior |
|----------|----------|
| No `GEMINI_API_KEY` | AI features unavailable; local CRUD/search still work |
| Missing `google-genai` SDK | AI features unavailable; clear error message |
| API error / network failure | `AIUnavailable` raised; user sees friendly error |
| Empty Gemini response | Retried or error message shown |
| No relevant memories | `EMPTY_RESULTS_MESSAGE` — no API call made |
| Invalid keyword output | Falls back to local keyword extraction |

---

## Project Folder Structure

```
DS-AI Personal Memory Assistant/
├── README.md                      # This documentation
├── Readme.md                      # Original documentation (preserved)
├── main.py                        # Application entry point
├── web_app.py                     # Python backend: HTTP server, API routes, JWT verification
├── migrate_to_supabase.py         # Migration script: JSON → Supabase
├── Procfile                       # Process declaration for deployment platforms
├── vercel.json                    # Vercel frontend deployment config
├── requirements.txt               # Python dependencies
├── .env.example                   # Environment variable template (no secrets)
├── .gitignore                     # Git ignore rules
├── .python-version                # Python version pin
├── agent.md                       # Agent instructions
├── project.md                     # Project status documentation
├── run_security_tests.py          # Security test runner
│
├── memory_assistant/              # Python backend package
│   ├── __init__.py                # Package exports
│   ├── ai_assistant.py            # Gemini AI integration (Q&A, summarize, keywords)
│   ├── app.py                     # Legacy Tkinter GUI
│   ├── keywords.py                # Tokenization, stopwords, keyword extraction
│   ├── memory_store.py            # CRUD operations (MemoryStore)
│   ├── models.py                  # Memory dataclass + field definitions
│   ├── storage.py                 # SQLite database layer (JsonStorage)
│   ├── supabase_store.py          # Supabase-backed storage with RLS
│   ├── trie.py                    # Trie prefix tree data structure
│   └── __pycache__/               # (ignored)
│
├── GUI-frontend/                  # React frontend
│   ├── src/
│   │   ├── App.tsx                # Main application component
│   │   ├── main.tsx               # Entry point
│   │   ├── index.css              # Global styles
│   │   ├── lib/
│   │   │   ├── supabase.ts        # Supabase client configuration
│   │   │   ├── apiConfig.ts       # API base URL + auth headers
│   │   │   └── utils.ts           # Utility functions
│   │   ├── components/ui/         # shadcn/ui components
│   │   ├── components/theme-provider.tsx
│   │   └── assets/
│   ├── dist/                      # Production build (ignored)
│   ├── node_modules/              # (ignored)
│   ├── package.json               # Frontend dependencies
│   ├── vite.config.ts             # Vite configuration
│   └── components.json            # shadcn/ui configuration
│
├── supabase/
│   └── migrations/
│       └── 001_create_memories.sql  # Database schema + RLS policies
│
├── tests/
│   ├── test_core.py               # Core unit tests (28 tests)
│   ├── test_security.py           # Security/multi-user isolation tests
│   └── test_jwt_verify.py         # JWT verification tests (15 tests)
│
├── .env                           # Local secrets (never committed)
├── .env.example                   # Environment variable template
├── memories.json                  # Local storage (created at runtime)
├── memories.json.bak              # Backup (ignored)
└── .github/                       # CI/CD configuration
```

---

## Local Installation & Setup

### Prerequisites

- **Python 3.10+**
- **Node.js 18+** (for frontend)
- **Supabase account** (free tier works)
- **Gemini API key** (optional — local features work without it)

### 1. Clone & Install Backend

```bash
cd "DS-AI Personal Memory Assistant"
pip install -r requirements.txt
```

### 2. Install Frontend

```bash
cd GUI-frontend
npm install
cd ..
```

### 3. Configure Environment

Create a `.env` file in the project root (copy from `.env.example`):

```env
# Required for AI features
GEMINI_API_KEY=your_gemini_api_key_here

# Optional: Gemini model (defaults to gemini-3.5-flash)
# GEMINI_MODEL=gemini-3.5-flash

# Required for multi-user Supabase storage
SUPABASE_URL=https://your-project.supabase.co
SUPABASE_ANON_KEY=your_supabase_anon_key
SUPABASE_JWT_SECRET=your_supabase_jwt_secret

# Optional: CORS origins for production
# CORS_ORIGINS=https://your-app.vercel.app

# Optional: Host/Port
# HOST=0.0.0.0
# PORT=8765
```

> **Never commit `.env`**. It contains secrets. Only `.env.example` is tracked in Git.

### 4. Start the Backend

```bash
python main.py
```

The backend starts on `http://localhost:8765` and serves the built React frontend.

Options:
```bash
python main.py --no-browser          # Don't auto-open browser
python main.py --port 9000           # Custom port
python main.py --host 127.0.0.1      # Custom host
```

### 5. Start Frontend (Development)

```bash
cd GUI-frontend
npm run dev                          # Vite dev server at http://localhost:5173
```

Build for production:
```bash
cd GUI-frontend
npm run build                        # Builds to dist/
cd ..
python main.py                       # Serves built frontend from backend
```

---

## Database Setup

### Supabase Configuration

1. Create a Supabase project at [supabase.com](https://supabase.com)
2. Go to **Settings → API** to get:
   - Project URL → `SUPABASE_URL`
   - Anon public key → `SUPABASE_ANON_KEY`
3. Go to **Settings → JWT Keys** to get:
   - JWT Secret → `SUPABASE_JWT_SECRET`

### Run Migration

Apply the database migration in the Supabase SQL Editor:

```sql
-- File: supabase/migrations/001_create_memories.sql
```

The migration creates:
- `public.profiles` table (id, email, timestamps)
- `public.memories` table (id, user_id, title, content, category, tags, keywords, timestamps)
- Row Level Security enabled on both tables
- 8 RLS policies (4 per table: SELECT, INSERT, UPDATE, DELETE)
- All policies enforce `auth.uid() = user_id` (profiles) or `auth.uid() = user_id` (memories)
- Grants for `authenticated` role
- Indexes on `user_id` and `(user_id, created_at DESC)`

### Migration Script (Optional)

To migrate existing `memories.json` data:

```bash
python migrate_to_supabase.py
```

Requires `MIGRATE_USER_ID` environment variable or interactive input.

---

## Deployment Architecture

### Backend (Google App Engine Flexible or similar)

```yaml
# app.yaml equivalent configuration
runtime: python
env: flex
entrypoint: python web_app.py --no-browser
env_vars:
  GEMINI_API_KEY: <from Secret Manager>
  SUPABASE_URL: <from Secret Manager>
  SUPABASE_ANON_KEY: <from Secret Manager>
  SUPABASE_JWT_SECRET: <from Secret Manager>
  CORS_ORIGINS: https://your-frontend.vercel.app
```

**Procfile** (for platforms like Render):
```
web: python web_app.py --no-browser
```

### Frontend (Vercel)

Configured via `vercel.json`:
- Build command: `npm run build`
- Output directory: `GUI-frontend/dist`
- All routes serve `index.html` (SPA fallback)

Set `VITE_API_URL` in Vercel project settings to your backend URL.

### Production Environment Variables

| Variable | Required | Description |
|----------|----------|-------------|
| `GEMINI_API_KEY` | No* | Gemini API key for AI features |
| `GEMINI_MODEL` | No | Gemini model name |
| `SUPABASE_URL` | Yes | Supabase project URL |
| `SUPABASE_ANON_KEY` | Yes | Supabase anon public key |
| `SUPABASE_JWT_SECRET` | No | JWT secret (legacy HS256 fallback only) |
| `CORS_ORIGINS` | No | Comma-separated allowed frontend origins |
| `VITE_API_URL` | Yes (frontend) | Backend API URL for frontend |
| `VITE_SUPABASE_URL` | Yes (frontend) | Supabase project URL |
| `VITE_SUPABASE_ANON_KEY` | Yes (frontend) | Supabase anon public key |

*\*AI features unavailable without it; local CRUD/search still work.*

### Security Notes for Production

- Never commit `.env` — use platform secret management
- Set `CORS_ORIGINS` to your production frontend domain
- Ensure RLS policies are enabled in Supabase
- Use HTTPS in production

---

## Security Considerations

| Layer | Protection | Implementation |
|-------|-----------|----------------|
| **API Keys** | Environment variables only | Read via `os.getenv()`, never hardcoded, scrubbed from errors |
| **JWT** | ES256 via JWKS + HS256 fallback | Signature, expiry, issuer, audience, role, sub all verified |
| **UUID as Secret** | Rejected | UUID key IDs are never used as signing secrets |
| **RLS** | `auth.uid() = user_id` | Enforced on all SELECT, INSERT, UPDATE, DELETE |
| **CORS** | Origin allowlist | Configurable via `CORS_ORIGINS` env var |
| **Error Handling** | Secret scrubbing | API keys replaced with `***` in error messages |
| **Frontend** | No service-role key | Only anon key + user JWTs used in browser |
| **Per-Request State** | No shared mutable state | Each request creates its own `SupabaseMemoryStore` |

### What Is NOT Stored

- ❌ API keys in `memories.json`
- ❌ API keys in frontend code
- ❌ Service-role keys anywhere in the project
- ❌ User passwords (handled by Supabase Auth)
- ❌ JWT tokens in localStorage (handled by Supabase client)

---

## Future Improvements

| Area | Suggestion |
|------|------------|
| **Search** | Add vector embeddings / semantic search for synonym support |
| **AI** | Multi-turn conversation context, persisted chat transcripts |
| **Organization** | Nested categories, folders, bulk operations, undo |
| **Media** | Image/audio attachments, OCR for images |
| **Collaboration** | Shared memories, team workspaces, granular permissions |
| **Mobile** | Native mobile app, offline-first with sync |
| **Import/Export** | Markdown, JSON, Notion, Evernote import |
| **Reminders** | Due dates, notifications, calendar integration |
| **Analytics** | Memory usage statistics, tag frequency, activity over time |
| **Testing** | Playwright E2E tests, backend integration tests |

---

## API Reference

### Authentication

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/api/auth/signup` | POST | Create account (email + password) |
| `/api/auth/login` | POST | Authenticate, returns `access_token` |
| `/api/auth/logout` | POST | Sign out |
| `/api/auth/me` | GET | Get current user profile (requires auth) |

### Memories

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/api/memories` | GET | List all memories for current user |
| `/api/memories` | POST | Create a new memory |
| `/api/memories/:id` | GET | Get a single memory |
| `/api/memories/:id` | PUT/PATCH | Update a memory |
| `/api/memories/:id` | DELETE | Delete a memory |

### Search

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/api/search?q=...` | GET | Keyword search across all fields |
| `/api/search-prefix?q=...` | GET | Trie prefix search |

### AI

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/api/ai/ask` | POST | Natural-language Q&A over memories |
| `/api/ai/summarize` | POST | Summarize a single memory |
| `/api/ai/summarize-related` | POST | Summarize memory + related notes |
| `/api/ai/key-points` | POST | Extract key points as bullets |
| `/api/ai/extract-keywords` | POST | Extract keywords from text |

---

## Testing

### Backend Tests

```bash
# All tests
python -m unittest discover -s tests -v

# Specific test files
python -m unittest tests.test_core tests.test_security tests.test_jwt_verify

# Security test runner
python run_security_tests.py
```

Current test count: **56 tests** (28 core + 13 security + 15 JWT verification)

### Frontend Tests

```bash
cd GUI-frontend
npm run build          # TypeScript + production Vite build
npm run lint           # Frontend linting
```

---
