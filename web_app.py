"""AI Personal Memory Assistant - Web Server.

Serves the React frontend and exposes JSON APIs backed by Supabase PostgreSQL
with per-user isolation via Row Level Security.

Run:
    python main.py
    python web_app.py --no-browser

Environment variables:
    GEMINI_API_KEY      - Required for AI features
    SUPABASE_URL        - Required for Supabase connectivity
    SUPABASE_ANON_KEY   - Required for Supabase client
    SUPABASE_JWT_SECRET - Required for JWT verification
    GEMINI_MODEL        - Optional model name (default: gemini-3.5-flash)
    CORS_ORIGINS        - Comma-separated allowed CORS origins
    HOST                - Host to bind to (default: 0.0.0.0)
    PORT                - Port to bind to (default: 8765)
"""

from __future__ import annotations

import argparse
import base64
import json
import mimetypes
import os
import threading
import time
import urllib.request
import webbrowser
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, unquote, urlsplit

import jwt

from memory_assistant.ai_assistant import AIAssistant, AIUnavailable, EMPTY_RESULTS_MESSAGE
from memory_assistant.supabase_store import SupabaseMemoryStore, SupabaseStorageError

PROJECT_ROOT = Path(__file__).resolve().parent
WEB_DIST = PROJECT_ROOT / "GUI-frontend" / "dist"
MAX_BODY_BYTES = 2_000_000

SUPABASE_URL = os.getenv("SUPABASE_URL", "")
SUPABASE_ANON_KEY = os.getenv("SUPABASE_ANON_KEY", "")
SUPABASE_JWT_SECRET = os.getenv("SUPABASE_JWT_SECRET", "")

# Supabase JWKS configuration for this project
_JWKS_URL = "https://rehrgkrzxdlvtwjovshx.supabase.co/auth/v1/.well-known/jwks.json"
_JWT_ISSUER = "https://rehrgkrzxdlvtwjovshx.supabase.co/auth/v1"
_JWT_AUDIENCE = "authenticated"

# Thread-safe JWKS cache with TTL for key rotation support
_JWKS_CACHE: dict[str, tuple[dict[str, Any], float]] = {}
_JWKS_CACHE_LOCK = threading.Lock()
_JWKS_CACHE_TTL = 3600  # 1 hour


def _simple_dotenv(env_file: Path) -> None:
    """Minimal KEY=VALUE .env reader fallback; existing environment wins."""
    if not env_file.exists():
        return
    try:
        lines = env_file.read_text(encoding="utf-8").splitlines()
    except OSError:
        return
    for raw_line in lines:
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        name, _, value = line.partition("=")
        name = name.strip()
        value = value.strip().strip('"').strip("'")
        if name and name not in os.environ:
            os.environ[name] = value


def load_env() -> None:
    """Load project-root .env, without requiring Tkinter or extra packages."""
    env_file = PROJECT_ROOT / ".env"
    try:
        from dotenv import load_dotenv
    except ImportError:
        _simple_dotenv(env_file)
    else:
        load_dotenv(env_file)


def _memory_public(memory: Any) -> dict[str, Any]:
    return memory.to_dict()


def _tags(value: Any) -> list[str] | str | None:
    if value is None or isinstance(value, str):
        return value
    if isinstance(value, list):
        return [str(item) for item in value if item is not None]
    return str(value)


def _fetch_jwks() -> dict[str, Any]:
    """Fetch JWKS from Supabase with thread-safe caching and TTL.

    The cache is refreshed when the TTL expires or when a requested ``kid`` is
    not found (supports key rotation). On network failure, an expired cache
    entry is returned as a fallback.
    """
    now = time.time()
    with _JWKS_CACHE_LOCK:
        if _JWKS_URL in _JWKS_CACHE:
            data, expiry = _JWKS_CACHE[_JWKS_URL]
            if now < expiry:
                return data

    try:
        req = urllib.request.Request(_JWKS_URL, headers={"Accept": "application/json"})
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except Exception:
        with _JWKS_CACHE_LOCK:
            if _JWKS_URL in _JWKS_CACHE:
                return _JWKS_CACHE[_JWKS_URL][0]
        raise

    with _JWKS_CACHE_LOCK:
        _JWKS_CACHE[_JWKS_URL] = (data, now + _JWKS_CACHE_TTL)
    return data


def _invalidate_jwks_cache() -> None:
    """Remove the cached JWKS so the next fetch retrieves a fresh copy."""
    with _JWKS_CACHE_LOCK:
        _JWKS_CACHE.pop(_JWKS_URL, None)


def _b64url_decode(s: str) -> bytes:
    """Decode a base64url-encoded string without requiring padding."""
    padding = "=" * (-len(s) % 4)
    return base64.urlsafe_b64decode(s + padding)


def _get_es256_public_key_pem(kid: str) -> str | None:
    """Extract an ES256 public key PEM from JWKS by ``kid``.

    If the ``kid`` is not in the cache (key rotation), the cache is invalidated
    and JWKS is fetched once more before giving up.
    """
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import ec

    def _build_pem(x_b64: str, y_b64: str) -> str | None:
        if not x_b64 or not y_b64:
            return None
        try:
            x = int.from_bytes(_b64url_decode(x_b64), "big")
            y = int.from_bytes(_b64url_decode(y_b64), "big")
            public_numbers = ec.EllipticCurvePublicNumbers(x, y, ec.SECP256R1())
            public_key = public_numbers.public_key()
            pem = public_key.public_bytes(
                encoding=serialization.Encoding.PEM,
                format=serialization.PublicFormat.SubjectPublicKeyInfo,
            )
            return pem.decode("utf-8")
        except Exception:
            return None

    # First attempt with current cache
    jwks = _fetch_jwks()
    for key in jwks.get("keys", []):
        if (
            key.get("kid") == kid
            and key.get("kty") == "EC"
            and key.get("alg") == "ES256"
        ):
            pem = _build_pem(key.get("x", ""), key.get("y", ""))
            if pem:
                return pem

    # Kid not found — possible key rotation. Invalidate and retry once.
    _invalidate_jwks_cache()
    try:
        jwks = _fetch_jwks()
    except Exception:
        return None

    for key in jwks.get("keys", []):
        if (
            key.get("kid") == kid
            and key.get("kty") == "EC"
            and key.get("alg") == "ES256"
        ):
            pem = _build_pem(key.get("x", ""), key.get("y", ""))
            if pem:
                return pem

    return None


def _is_genuine_shared_secret(value: str) -> bool:
    """Return True if *value* looks like a real shared secret, not a UUID/key ID.

    A UUID (8-4-4-4-12 hex with dashes) is rejected as it is a key identifier,
    not signing key material.
    """
    if not value:
        return False
    import re

    if re.fullmatch(
        r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}",
        value,
        re.IGNORECASE,
    ):
        return False
    return len(value) >= 16


def _verify_jwt(token: str) -> str | None:
    """Verify a Supabase JWT and return the user_id, or None if invalid.

    Supports ES256 (via Supabase JWKS public keys) and, optionally, HS256
    (only when a genuine shared secret is configured). All other algorithms
    are rejected.

    Validates: signature, expiration, issuer, audience, role, and sub claim.
    """
    try:
        unverified_header = jwt.get_unverified_header(token)
    except Exception:
        return None

    alg = unverified_header.get("alg")
    kid = unverified_header.get("kid")

    if alg == "ES256":
        # Current Supabase signing key: ECC/P-256 (ES256) via JWKS
        if not kid:
            return None
        try:
            public_key_pem = _get_es256_public_key_pem(kid)
        except Exception:
            public_key_pem = None
        if not public_key_pem:
            return None
        try:
            payload = jwt.decode(
                token,
                public_key_pem,
                algorithms=["ES256"],
                audience=_JWT_AUDIENCE,
                issuer=_JWT_ISSUER,
                options={
                    "verify_signature": True,
                    "verify_exp": True,
                    "verify_iss": True,
                    "verify_aud": True,
                },
            )
        except Exception:
            return None

    elif alg == "HS256":
        # Legacy HS256 support only when a genuine shared secret is configured.
        # A UUID/key ID is never used as a secret.
        secret = SUPABASE_JWT_SECRET
        if not _is_genuine_shared_secret(secret):
            return None
        try:
            payload = jwt.decode(
                token,
                secret,
                algorithms=["HS256"],
                audience=_JWT_AUDIENCE,
                issuer=_JWT_ISSUER,
                options={
                    "verify_signature": True,
                    "verify_exp": True,
                    "verify_iss": True,
                    "verify_aud": True,
                },
            )
        except Exception:
            return None

    else:
        return None

    # Explicitly validate role claim
    if payload.get("role") != "authenticated":
        return None

    # Require a valid sub claim (user_id)
    sub = payload.get("sub")
    if not sub:
        return None

    return str(sub)


class MemoryHTTPServer(ThreadingHTTPServer):
    """Threaded local server with Supabase-backed store + AI assistant.

    Each request creates its own SupabaseMemoryStore instance with the
    authenticated user's JWT, ensuring complete isolation between concurrent
    requests. No shared mutable user state exists.
    """

    daemon_threads = True

    def __init__(
        self,
        address: tuple[str, int],
        supabase_url: str,
        supabase_key: str,
        ai: AIAssistant,
    ) -> None:
        super().__init__(address, MemoryRequestHandler)
        self.supabase_url = supabase_url
        self.supabase_key = supabase_key
        self.ai = ai


class MemoryRequestHandler(BaseHTTPRequestHandler):
    """HTTP + API handler; request bodies are never logged."""

    server: MemoryHTTPServer
    server_version = "AIMemoryAssistant/1.0"

    # ------------------------------------------------------------------
    # HTTP verbs
    # ------------------------------------------------------------------
    def do_OPTIONS(self) -> None:  # noqa: N802
        self.send_response(HTTPStatus.NO_CONTENT)
        self._cors_headers()
        self.end_headers()

    def do_GET(self) -> None:  # noqa: N802
        self._handle("GET")

    def do_POST(self) -> None:  # noqa: N802
        self._handle("POST")

    def do_PUT(self) -> None:  # noqa: N802
        self._handle("PUT")

    def do_PATCH(self) -> None:  # noqa: N802
        self._handle("PATCH")

    def do_DELETE(self) -> None:  # noqa: N802
        self._handle("DELETE")

    def _handle(self, method: str) -> None:
        parsed = urlsplit(self.path)
        path = unquote(parsed.path)
        query = {key: values[-1] for key, values in parse_qs(parsed.query).items()}

        if path.startswith("/api/"):
            self._handle_api(method, path, query)
            return
        if method != "GET":
            self._send_json(HTTPStatus.METHOD_NOT_ALLOWED, {"error": "Method not allowed."})
            return
        self._serve_frontend(path)

    # ------------------------------------------------------------------
    # Auth helpers
    # ------------------------------------------------------------------
    def _get_user_id(self) -> str | None:
        """Extract and verify the Bearer token from Authorization header.

        Returns the user_id (sub claim) if the JWT is valid, None otherwise.
        """
        auth_header = self.headers.get("Authorization", "")
        if not auth_header.startswith("Bearer "):
            return None
        token = auth_header[7:]  # Strip "Bearer "
        return _verify_jwt(token)

    def _require_auth(self) -> str | None:
        """Return user_id if authenticated, else send 401 and return None."""
        user_id = self._get_user_id()
        if not user_id:
            self.send_response(HTTPStatus.UNAUTHORIZED)
            self.send_header("Content-Type", "application/json")
            self._cors_headers()
            self.end_headers()
            self.wfile.write(json.dumps({"error": "Authentication required"}).encode("utf-8"))
        return user_id

    # ------------------------------------------------------------------
    # API
    # ------------------------------------------------------------------
    def _handle_api(self, method: str, path: str, query: dict[str, str]) -> None:
        try:
            body: dict[str, Any] = {}
            if method in {"POST", "PUT", "PATCH"}:
                body = self._read_json_body()
            result = self._route_api(method, path, query, body)
            self._send_json(HTTPStatus.OK, result)
        except ValueError as exc:
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": self._safe(str(exc))})
        except KeyError as exc:
            message = str(exc.args[0]) if exc.args else "Not found."
            self._send_json(HTTPStatus.NOT_FOUND, {"error": self._safe(message)})
        except AIUnavailable as exc:
            self._send_json(HTTPStatus.SERVICE_UNAVAILABLE, {"error": self._safe(str(exc))})
        except SupabaseStorageError as exc:
            self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": self._safe(str(exc))})
        except json.JSONDecodeError as exc:
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": f"Invalid JSON: {exc}"})
        except Exception as exc:  # noqa: BLE001 - API should never leak a traceback
            self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": self._safe(str(exc)) or "Unexpected error."})

    def _route_api(
        self, method: str, path: str, query: dict[str, str], body: dict[str, Any]
    ) -> dict[str, Any]:
        ai = self.server.ai
        supabase_url = self.server.supabase_url
        supabase_key = self.server.supabase_key

        # ------------------------- Auth endpoints -------------------------
        if method == "POST" and path == "/api/auth/signup":
            email = str(body.get("email") or "").strip()
            password = str(body.get("password") or "")
            if not email or not password:
                raise ValueError("Email and password are required.")
            try:
                result = supabase_create_client(supabase_url, supabase_key).auth.sign_up(
                    {"email": email, "password": password}
                )
                user = result.user
                if not user:
                    raise SupabaseStorageError("Signup failed.")
                return {
                    "user": {"id": user.id, "email": user.email},
                    "message": "Account created. Please check your email to confirm.",
                }
            except Exception as exc:  # noqa: BLE001
                raise SupabaseStorageError(f"Signup failed: {exc}") from exc

        if method == "POST" and path == "/api/auth/login":
            email = str(body.get("email") or "").strip()
            password = str(body.get("password") or "")
            if not email or not password:
                raise ValueError("Email and password are required.")
            try:
                result = supabase_create_client(supabase_url, supabase_key).auth.sign_in_with_password(
                    {"email": email, "password": password}
                )
                user = result.user
                session = result.session
                if not user or not session:
                    raise SupabaseStorageError("Invalid email or password.")
                return {
                    "user": {"id": user.id, "email": user.email},
                    "access_token": session.access_token,
                    "message": "Login successful.",
                }
            except Exception as exc:  # noqa: BLE001
                raise SupabaseStorageError(f"Login failed: {exc}") from exc

        if method == "POST" and path == "/api/auth/logout":
            try:
                supabase_create_client(supabase_url, supabase_key).auth.sign_out()
            except Exception:
                pass
            return {"message": "Logged out."}

        if method == "GET" and path == "/api/auth/me":
            user_id = self._require_auth()
            if user_id is None:
                return {"error": "Not authenticated"}  # type: ignore[return-value]
            try:
                client = supabase_create_client(supabase_url, supabase_key)
                result = (
                    client.table("profiles")
                    .select("*")
                    .eq("id", user_id)
                    .single()
                    .execute()
                )
                profile = result.data
                return {
                    "user": {
                        "id": user_id,
                        "email": profile.get("email") if profile else None,
                    }
                }
            except Exception:
                return {"user": {"id": user_id, "email": None}}

        # ------------------------- Protected: requires auth -------------------------
        user_id = self._require_auth()
        if user_id is None:
            return {"error": "Not authenticated"}  # type: ignore[return-value]

        # Get the bearer token for Supabase RLS enforcement
        auth_header = self.headers.get("Authorization", "")
        access_token = auth_header[7:] if auth_header.startswith("Bearer ") else ""

        # Create a per-request store with the user's JWT for RLS enforcement.
        # Each request gets its own store instance - no shared mutable state.
        store = SupabaseMemoryStore(
            supabase_url=supabase_url,
            supabase_key=supabase_key,
            user_id=user_id,
            access_token=access_token,
        )

        # ------------------------- Memories CRUD -------------------------
        if method == "GET" and path == "/api/memories":
            memories = store.list_memories()
            categories = store.categories()
            tags = store.all_tags()
            return {
                "memories": [_memory_public(memory) for memory in memories],
                "categories": categories,
                "tags": tags,
                "count": len(memories),
            }

        if method == "POST" and path == "/api/memories":
            title = str(body.get("title") or "").strip()
            content = str(body.get("content") or "").strip()
            category = str(body.get("category") or "General").strip() or "General"
            tags = _tags(body.get("tags")) or []
            memory = store.add_memory(title=title, content=content, category=category, tags=tags)
            return {"memory": _memory_public(memory), "message": "Memory saved."}

        if path.startswith("/api/memories/"):
            memory_id = path.removeprefix("/api/memories/").strip("/")
            if not memory_id or "/" in memory_id:
                raise KeyError("Memory not found.")

            if method == "GET":
                memory = store.get_memory(memory_id)
                if memory is None:
                    raise KeyError("Memory not found.")
                return {"memory": _memory_public(memory)}

            if method in {"PUT", "PATCH"}:
                kwargs: dict[str, Any] = {}
                if method == "PUT" or "title" in body:
                    kwargs["title"] = str(body.get("title") or "").strip()
                if method == "PUT" or "content" in body:
                    kwargs["content"] = str(body.get("content") or "").strip()
                if method == "PUT" or "category" in body:
                    kwargs["category"] = str(body.get("category") or "General").strip() or "General"
                if method == "PUT" or "tags" in body:
                    kwargs["tags"] = _tags(body.get("tags")) or []
                memory = store.update_memory(memory_id, **kwargs)
                return {"memory": _memory_public(memory), "message": "Memory updated."}

            if method == "DELETE":
                removed = store.delete_memory(memory_id)
                if not removed:
                    raise KeyError("Memory not found.")
                return {"removed": True, "message": "Memory deleted."}

        # ------------------------------ search ------------------------------
        if method == "GET" and path == "/api/search":
            q = (query.get("q") or query.get("query") or "").strip()
            results = store.search_keyword(q) if q else store.list_memories()
            return {
                "query": q,
                "results": [_memory_public(memory) for memory in results],
                "count": len(results),
            }

        if method == "GET" and path == "/api/search-prefix":
            q = (query.get("q") or query.get("query") or "").strip()
            results = store.search_title_prefix(q) if q else []
            return {"query": q, "results": [_memory_public(memory) for memory in results], "count": len(results)}

        # ------------------------------- AI ---------------------------------
        if method == "POST" and path == "/api/ai/ask":
            query_text = str(body.get("query") or body.get("question") or "").strip()
            if not query_text:
                raise ValueError("Please enter a question.")
            retrieved = store.retrieve_for_ai(query_text, limit=int(body.get("limit") or 50))
            source_memories = retrieved
            if not source_memories:
                return {"answer": EMPTY_RESULTS_MESSAGE, "sources": [], "retrieved": [], "query": query_text}
            answer = ai.answer(query_text, source_memories)
            sources = [
                {"id": memory.id, "title": memory.title, "category": memory.category}
                for memory in source_memories
            ]
            return {
                "answer": answer,
                "sources": sources,
                "retrieved": [_memory_public(memory) for memory in source_memories],
                "query": query_text,
            }

        if method == "POST" and path == "/api/ai/summarize":
            memory_id = str(body.get("memory_id") or body.get("id") or "").strip()
            if not memory_id:
                raise ValueError("Select a memory first.")
            mode = str(body.get("mode") or "summary")
            if mode not in {"summary", "key_points"}:
                mode = "summary"
            memory = store.get_memory(memory_id)
            if memory is None:
                raise KeyError("Memory not found.")
            answer = ai.summarize_memory(memory, mode=mode)
            return {"answer": answer, "sources": [{"id": memory.id, "title": memory.title}], "query": memory.title}

        if method == "POST" and path in {"/api/ai/summarize-related", "/api/ai/related"}:
            memory_id = str(body.get("memory_id") or body.get("id") or "").strip()
            query_text = str(body.get("query") or body.get("topic") or "").strip()
            if memory_id:
                memory = store.get_memory(memory_id)
                if memory is None:
                    raise KeyError("Memory not found.")
                related = store.related(memory.id, limit=5)
                memories = [memory, *related]
                topic = memory.title
            elif query_text:
                memories = store.retrieve_for_ai(query_text, limit=6)
                topic = query_text
            else:
                memories = store.list_memories()[:8]
                topic = ""
            if not memories:
                return {"answer": EMPTY_RESULTS_MESSAGE, "sources": [], "query": topic}
            answer = ai.summarize_many(memories, query=topic, mode="summary", max_memories=8)
            return {
                "answer": answer,
                "sources": [{"id": m.id, "title": m.title} for m in memories],
                "query": topic,
            }

        if method == "POST" and path == "/api/ai/key-points":
            memory_id = str(body.get("memory_id") or body.get("id") or "").strip()
            query_text = str(body.get("query") or body.get("topic") or "").strip()
            if memory_id:
                memory = store.get_memory(memory_id)
                if memory is None:
                    raise KeyError("Memory not found.")
                related = store.related(memory.id, limit=4)
                memories = [memory, *related]
                topic = memory.title
            elif query_text:
                memories = store.retrieve_for_ai(query_text, limit=6)
                topic = query_text
            else:
                memories = store.list_memories()[:8]
                topic = ""
            if not memories:
                return {"answer": EMPTY_RESULTS_MESSAGE, "sources": [], "query": topic}
            answer = ai.summarize_many(memories, query=topic, mode="key_points", max_memories=8)
            return {
                "answer": answer,
                "sources": [{"id": m.id, "title": m.title} for m in memories],
                "query": topic,
            }

        if method == "POST" and path == "/api/ai/extract-keywords":
            text = str(body.get("text") or body.get("content") or "").strip()
            if not text:
                raise ValueError("Add a title or content first.")
            keywords = ai.extract_keywords(text, max_keywords=int(body.get("max_keywords") or 8))
            return {"keywords": keywords}

        raise KeyError("API endpoint not found.")

    def _read_json_body(self) -> dict[str, Any]:
        raw_length = self.headers.get("Content-Length", "0")
        try:
            length = int(raw_length or 0)
        except ValueError as exc:
            raise ValueError("Invalid Content-Length.") from exc
        if length < 0 or length > MAX_BODY_BYTES:
            raise ValueError("Request body is too large.")
        if length == 0:
            return {}
        raw = self.rfile.read(length)
        try:
            data = json.loads(raw.decode("utf-8"))
        except UnicodeDecodeError as exc:
            raise ValueError("Request body must be UTF-8.") from exc
        except json.JSONDecodeError as exc:
            raise ValueError(f"Invalid JSON: {exc}") from exc
        if not isinstance(data, dict):
            raise ValueError("JSON body must be an object.")
        return data

    def _safe(self, message: str) -> str:
        """Scrub secrets from error messages."""
        message = str(message)
        for secret in (SUPABASE_JWT_SECRET,):
            if secret:
                message = message.replace(secret, "***")
        return message.strip()[:800]

    # ------------------------------------------------------------------
    # JSON + static files
    # ------------------------------------------------------------------
    def _send_json(self, status: int, payload: dict[str, Any]) -> None:
        body = json.dumps(payload, ensure_ascii=False, default=str).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self._cors_headers()
        self.end_headers()
        self.wfile.write(body)

    def _cors_headers(self) -> None:
        origin = self.headers.get("Origin", "")
        allowed_origins = {"http://127.0.0.1:5173", "http://localhost:5173"}
        cors_env = os.getenv("CORS_ORIGINS", "").strip()
        if cors_env:
            for item in cors_env.split(","):
                item = item.strip()
                if item:
                    allowed_origins.add(item)
        if origin in allowed_origins:
            self.send_header("Access-Control-Allow-Origin", origin)
            self.send_header("Access-Control-Allow-Methods", "GET,POST,PUT,PATCH,DELETE,OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization")

    def _serve_frontend(self, request_path: str) -> None:
        dist = WEB_DIST.resolve()
        index = dist / "index.html"
        if not index.exists():
            message = (
                "<!doctype html><html><body style='font-family:sans-serif;background:#050805;color:#f4f4f0;"
                "padding:48px'><h1>AI Personal Memory Assistant</h1>"
                "<p>The web frontend has not been built yet.</p>"
                "<pre>cd GUI-frontend && npm install && npm run build</pre>"
                "<p>Then restart <code>python main.py</code>.</p></body></html>"
            ).encode("utf-8")
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(message)))
            self.end_headers()
            self.wfile.write(message)
            return

        relative = request_path.lstrip("/") or "index.html"
        candidate = (dist / relative).resolve()
        try:
            inside_dist = candidate.is_relative_to(dist)
        except AttributeError:  # pragma: no cover - Python 3.10+
            inside_dist = str(candidate).startswith(str(dist))

        if not inside_dist or not candidate.is_file():
            if "." in Path(relative).name:
                self.send_response(HTTPStatus.NOT_FOUND)
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            candidate = index

        content = candidate.read_bytes()
        content_type = mimetypes.guess_type(candidate.name)[0] or "application/octet-stream"
        if candidate.suffix.lower() == ".js":
            content_type = "text/javascript"
        elif candidate.suffix.lower() == ".css":
            content_type = "text/css"
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(content)))
        if candidate.name == "index.html":
            self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(content)

    def log_message(self, format: str, *args: object) -> None:
        print("web:", format % args)


def supabase_create_client(url: str, key: str) -> Any:
    """Create a Supabase client instance."""
    from supabase import create_client

    return create_client(url, key)


def create_server(
    host: str = "127.0.0.1",
    port: int = 8765,
    supabase_url: str | None = None,
    supabase_key: str | None = None,
) -> MemoryHTTPServer:
    """Construct (but don't start) a server; handy for tests."""
    supabase_url = supabase_url or SUPABASE_URL
    supabase_key = supabase_key or SUPABASE_ANON_KEY
    ai = AIAssistant()
    return MemoryHTTPServer((host, port), supabase_url, supabase_key, ai)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="AI Personal Memory Assistant web UI")
    parser.add_argument("--host", default=os.getenv("HOST", "0.0.0.0"))
    parser.add_argument("--port", type=int, default=int(os.getenv("PORT", "8765")))
    parser.add_argument("--no-browser", action="store_true", help="Do not open a browser automatically.")
    args = parser.parse_args(argv)

    load_env()

    supabase_url = os.getenv("SUPABASE_URL", "")
    supabase_key = os.getenv("SUPABASE_ANON_KEY", "")
    ai = AIAssistant()
    server = MemoryHTTPServer((args.host, args.port), supabase_url, supabase_key, ai)
    actual_host, actual_port = server.server_address[:2]
    url = f"http://{actual_host}:{actual_port}"

    print("AI Personal Memory Assistant - web API")
    print(f"Listening on: {url}")
    print(f"Supabase storage: {supabase_url or 'not configured'}")
    print(ai.status_message())
    if not supabase_url:
        print("WARNING: SUPABASE_URL not set. Data will not persist.")

    # Never auto-open a browser in production (platform sets RENDER or ETHIODEPLOY env var).
    # Only open a browser when explicitly requested and not on a hosted platform.
    is_platform = bool(os.getenv("RENDER") or os.getenv("ETHIODEPLOY"))
    if not args.no_browser and not is_platform:
        threading.Timer(0.7, webbrowser.open, args=(url,)).start()

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down.")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
