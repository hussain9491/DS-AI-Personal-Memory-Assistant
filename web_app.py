"""Local web server for the AI Personal Memory Assistant.

Serves the production shadcn/React frontend from ``GUI-frontend/dist`` and exposes
JSON APIs backed by the existing ``MemoryStore`` + Gemini ``AIAssistant``.
Only Python standard-library HTTP/networking is used; no Flask/DB is needed.

Run:
    python main.py
    python web_app.py --no-browser
Build frontend first:
    cd GUI-frontend && npm install && npm run build
"""

from __future__ import annotations

import argparse
import json
import mimetypes
import os
import threading
import webbrowser
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, unquote, urlsplit

from memory_assistant.ai_assistant import AIAssistant, AIUnavailable, EMPTY_RESULTS_MESSAGE

PROJECT_ROOT = Path(__file__).resolve().parent
WEB_DIST = PROJECT_ROOT / "GUI-frontend" / "dist"
MAX_BODY_BYTES = 2_000_000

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


from memory_assistant.memory_store import MemoryStore, default_storage_path  # noqa: E402
from memory_assistant.models import Memory  # noqa: E402
from memory_assistant.storage import StorageError  # noqa: E402


def _memory_public(memory: Memory) -> dict[str, Any]:
    return memory.to_dict()


def _tags(value: Any) -> list[str] | str | None:
    if value is None or isinstance(value, str):
        return value
    if isinstance(value, list):
        return [str(item) for item in value if item is not None]
    return str(value)


class MemoryHTTPServer(ThreadingHTTPServer):
    """Threaded local server with shared MemoryStore + AIAssistant."""

    daemon_threads = True

    def __init__(self, address: tuple[str, int], store: MemoryStore, ai: AIAssistant) -> None:
        super().__init__(address, MemoryRequestHandler)
        self.store = store
        self.ai = ai
        self.store_lock = threading.RLock()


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
        except StorageError as exc:
            self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": self._safe(str(exc))})
        except json.JSONDecodeError as exc:
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": f"Invalid JSON: {exc}"})
        except Exception as exc:  # noqa: BLE001 - API should never leak a traceback
            self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": self._safe(str(exc)) or "Unexpected error."})

    def _route_api(
        self, method: str, path: str, query: dict[str, str], body: dict[str, Any]
    ) -> dict[str, Any]:
        store = self.server.store
        ai = self.server.ai
        lock = self.server.store_lock

        # ------------------------- status + memories -------------------------
        if method == "GET" and path == "/api/status":
            with lock:
                count = store.count()
            return {
                "memory_count": count,
                "ai_available": bool(ai.available),
                "ai_status": ai.status_message(),
                "empty_results_message": EMPTY_RESULTS_MESSAGE,
                "storage": "memories.json",
            }

        if method == "GET" and path == "/api/memories":
            with lock:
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
            with lock:
                memory = store.add_memory(title=title, content=content, category=category, tags=tags)
            return {"memory": _memory_public(memory), "message": "Memory saved."}

        if path.startswith("/api/memories/"):
            memory_id = path.removeprefix("/api/memories/").strip("/")
            if not memory_id or "/" in memory_id:
                raise KeyError("Memory not found.")

            if method == "GET":
                with lock:
                    memory = store.get_memory(memory_id)
                if memory is None:
                    raise KeyError("Memory not found.")
                return {"memory": _memory_public(memory)}

            if method in {"PUT", "PATCH"}:
                # Full PUTs from the UI provide all fields; PATCH only changes supplied fields.
                kwargs: dict[str, Any] = {}
                if method == "PUT" or "title" in body:
                    kwargs["title"] = str(body.get("title") or "").strip()
                if method == "PUT" or "content" in body:
                    kwargs["content"] = str(body.get("content") or "").strip()
                if method == "PUT" or "category" in body:
                    kwargs["category"] = str(body.get("category") or "General").strip() or "General"
                if method == "PUT" or "tags" in body:
                    kwargs["tags"] = _tags(body.get("tags")) or []
                with lock:
                    memory = store.update_memory(memory_id, **kwargs)
                return {"memory": _memory_public(memory), "message": "Memory updated."}

            if method == "DELETE":
                with lock:
                    removed = store.delete_memory(memory_id)
                if not removed:
                    raise KeyError("Memory not found.")
                return {"removed": True, "message": "Memory deleted."}

        # ------------------------------ search ------------------------------
        if method == "GET" and path == "/api/search":
            q = (query.get("q") or query.get("query") or "").strip()
            with lock:
                results = store.search_keyword(q) if q else store.list_memories()
            return {
                "query": q,
                "results": [_memory_public(memory) for memory in results],
                "count": len(results),
            }

        if method == "GET" and path == "/api/search-prefix":
            q = (query.get("q") or query.get("query") or "").strip()
            with lock:
                results = store.search_title_prefix(q) if q else []
            return {"query": q, "results": [_memory_public(memory) for memory in results], "count": len(results)}

        # ------------------------------- AI ---------------------------------
        if method == "POST" and path == "/api/ai/ask":
            query_text = str(body.get("query") or body.get("question") or "").strip()
            if not query_text:
                raise ValueError("Please enter a question.")
            with lock:
                retrieved = store.retrieve_for_ai(query_text, limit=int(body.get("limit") or 5))
            source_memories = retrieved[:5]
            if not source_memories:
                return {"answer": EMPTY_RESULTS_MESSAGE, "sources": [], "retrieved": [], "query": query_text}
            answer = ai.answer(query_text, source_memories)
            sources = [
                {"id": memory.id, "title": memory.title, "category": memory.category} for memory in source_memories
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
            with lock:
                memory = store.get_memory(memory_id)
            if memory is None:
                raise KeyError("Memory not found.")
            answer = ai.summarize_memory(memory, mode=mode)
            return {"answer": answer, "sources": [{"id": memory.id, "title": memory.title}], "query": memory.title}

        if method == "POST" and path in {"/api/ai/summarize-related", "/api/ai/related"}:
            memory_id = str(body.get("memory_id") or body.get("id") or "").strip()
            query_text = str(body.get("query") or body.get("topic") or "").strip()
            if memory_id:
                with lock:
                    memory = store.get_memory(memory_id)
                    if memory is None:
                        raise KeyError("Memory not found.")
                    related = store.related(memory.id, limit=5)
                memories = [memory, *related]
                topic = memory.title
            elif query_text:
                with lock:
                    memories = store.retrieve_for_ai(query_text, limit=6)
                topic = query_text
            else:
                with lock:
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
                with lock:
                    memory = store.get_memory(memory_id)
                    if memory is None:
                        raise KeyError("Memory not found.")
                    related = store.related(memory.id, limit=4)
                memories = [memory, *related]
                topic = memory.title
            elif query_text:
                with lock:
                    memories = store.retrieve_for_ai(query_text, limit=6)
                topic = query_text
            else:
                with lock:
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
        secret = getattr(self.server.ai, "api_key", "") or ""
        if secret:
            message = message.replace(secret, "***")
        return message[:800]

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
        # Allow local development origins and the production Vercel frontend domain.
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
            self.send_header("Access-Control-Allow-Headers", "Content-Type")

    def _serve_frontend(self, request_path: str) -> None:
        dist = WEB_DIST.resolve()
        index = dist / "index.html"
        if not index.exists():
            message = (
                "<!doctype html><html><body style='font-family:sans-serif;background:#050805;color:#f4f4f0;"
                "padding:48px'><h1>AI Personal Memory Assistant</h1>"
                "<p>The web frontend has not been built yet.</p>"
                "<pre>cd web-ui\nnpm install\nnpm run build</pre>"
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
            # SPA routes fall back to index.html; missing asset names get index
            # only when they don't look like files.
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
        # Keep console output concise; never log request bodies.
        print("web:", format % args)


def create_server(host: str = "127.0.0.1", port: int = 8765, storage_path: str | None = None) -> MemoryHTTPServer:
    """Construct (but don't start) a server; handy for tests."""
    store = MemoryStore(storage_path or default_storage_path())
    ai = AIAssistant()
    return MemoryHTTPServer((host, port), store, ai)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="AI Personal Memory Assistant web UI")
    parser.add_argument("--host", default=os.getenv("HOST", "0.0.0.0"))
    parser.add_argument("--port", type=int, default=int(os.getenv("PORT", "8765")))
    parser.add_argument("--no-browser", action="store_true", help="Do not open a browser automatically.")
    args = parser.parse_args(argv)

    load_env()
    store = MemoryStore(default_storage_path())
    ai = AIAssistant()
    server = MemoryHTTPServer((args.host, args.port), store, ai)
    actual_host, actual_port = server.server_address[:2]
    url = f"http://{actual_host}:{actual_port}"

    print("AI Personal Memory Assistant - web API")
    print(f"Listening on: {url}")
    print(f"Local JSON storage: {store.storage.path}")
    print(ai.status_message())
    if store.load_warning:
        print("Storage warning:", store.load_warning)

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
