"""Tests for AI Personal Memory Assistant."""

from __future__ import annotations

import json
import sys
import tempfile
import time
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from memory_assistant.ai_assistant import (  # noqa: E402
    AIAssistant,
    AIUnavailable,
    EMPTY_RESULTS_MESSAGE,
    GROUNDING_RULES,
    _parse_keyword_list,
)
from memory_assistant.keywords import local_keywords, merge_keywords, tokenize  # noqa: E402
from memory_assistant.memory_store import MemoryStore  # noqa: E402
from memory_assistant.models import Memory, normalize_tags  # noqa: E402
from memory_assistant.storage import JsonStorage  # noqa: E402
from memory_assistant.trie import Trie  # noqa: E402


class TestTrie(unittest.TestCase):
    def test_prefix_search_and_case(self) -> None:
        trie = Trie()
        trie.insert("Python", "1")
        trie.insert("Project", "1")
        trie.insert("Python", "2")
        trie.insert("Learning", "2")
        trie.insert("Notes", "2")
        trie.insert("Cooking", "3")
        self.assertEqual(trie.search_prefix("Py"), ["1", "2"])
        self.assertEqual(trie.search_prefix("py"), ["1", "2"])
        self.assertEqual(trie.search_prefix("Pro"), ["1"])
        self.assertEqual(trie.search_prefix("C"), ["3"])
        self.assertEqual(trie.search_prefix("z"), [])
        self.assertIn("1", trie.search_prefix("Python"))

    def test_spec_example(self) -> None:
        trie = Trie()
        for title, mid in [("Python Project", "a"), ("Python Learning Notes", "b"), ("Cooking", "c")]:
            for word in title.lower().split():
                trie.insert(word, mid)
        self.assertEqual(trie.search_prefix("Py"), ["a", "b"])

    def test_word_suggestions_and_rebuild(self) -> None:
        trie = Trie()
        trie.insert("python", "1")
        trie.insert("pythonic", "2")
        trie.insert("pytorch", "3")
        self.assertTrue(trie.contains_word("PYTHON"))
        self.assertEqual(trie.find_words_with_prefix("py"), ["python", "pythonic", "pytorch"])
        trie.rebuild([("new", "4")])
        self.assertEqual(trie.search_prefix("py"), [])
        self.assertEqual(trie.search_prefix("ne"), ["4"])


class TestKeywords(unittest.TestCase):
    def test_tokenize(self) -> None:
        self.assertEqual(tokenize("Hello, World! Python3"), ["hello", "world", "python3"])

    def test_local_keywords(self) -> None:
        kws = local_keywords("Python python python project project learning the and of python")
        self.assertEqual(kws[0], "python")
        self.assertIn("project", kws)
        self.assertNotIn("the", kws)

    def test_tags_and_merge(self) -> None:
        self.assertEqual(normalize_tags("python, python, Exam ,, idea"), ["python", "Exam", "idea"])
        self.assertEqual(normalize_tags(["a", "A", "b", None]), ["a", "b"])
        self.assertEqual(merge_keywords(["Python"], ["python", "exam"]), ["Python", "exam"])


class TestStorage(unittest.TestCase):
    def test_memory_roundtrip_and_defaults(self) -> None:
        mem = Memory(title="T", content="C", category="Ideas", tags=["a"], keywords=["k"])
        clone = Memory.from_dict(json.loads(json.dumps(mem.to_dict())))
        self.assertEqual(mem, clone)
        sparse = Memory.from_dict({"title": "x"})
        self.assertTrue(sparse.id)
        self.assertEqual(sparse.category, "General")

    def test_missing_empty_invalid_and_partial_json(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "memories.json"
            self.assertEqual(JsonStorage(path).load(), [])
            path.write_text("   ", encoding="utf-8")
            self.assertEqual(JsonStorage(path).load(), [])
            path.write_text("NOT JSON", encoding="utf-8")
            storage = JsonStorage(path)
            self.assertEqual(storage.load(), [])
            self.assertTrue(storage.warning)
            self.assertTrue(path.with_name(path.name + ".bak").exists())
            path.write_text(json.dumps({"memories": [{"title": "ok"}, 5, "junk"]}), encoding="utf-8")
            loaded = JsonStorage(path).load()
            self.assertEqual(len(loaded), 1)

    def test_atomic_save_and_reload(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "sub" / "memories.json"
            storage = JsonStorage(path)
            storage.save([Memory(title="Hello", content="World", tags=["x"])])
            raw = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(raw["memories"][0]["title"], "Hello")
            self.assertEqual(JsonStorage(path).load()[0].title, "Hello")


class TestMemoryStore(unittest.TestCase):
    def make_store(self, tmp: str) -> MemoryStore:
        return MemoryStore(Path(tmp) / "memories.json")

    def test_crud_dictionary_and_lists(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store = self.make_store(tmp)
            m1 = store.add_memory("Python Project", "Building a data structures app", "Education", ["python", "uni"])
            store.add_memory("Shopping List", "Milk, eggs, bread", "Personal", "shopping, home")
            self.assertTrue(m1.id and m1.created_at and m1.keywords)
            self.assertEqual(store.get_memory(m1.id).title, "Python Project")
            self.assertIsNone(store.get_memory("missing"))
            self.assertEqual(len(store.list_memories()), 2)
            updated = store.update_memory(m1.id, title="Python Project v2", tags=["python", "project"])
            self.assertEqual(updated.title, "Python Project v2")
            self.assertTrue(store.delete_memory(m1.id))
            self.assertFalse(store.delete_memory(m1.id))
            self.assertIsNone(store.get_memory(m1.id))

    def test_validation(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store = self.make_store(tmp)
            with self.assertRaises(ValueError):
                store.add_memory("", "content")
            with self.assertRaises(ValueError):
                store.add_memory("title", "   ")
            mem = store.add_memory("ok", "ok")
            with self.assertRaises(ValueError):
                store.update_memory(mem.id, title="")
            with self.assertRaises(KeyError):
                store.update_memory("missing", title="x")

    def test_prefix_keyword_and_natural_language_search(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store = self.make_store(tmp)
            p1 = store.add_memory("Python Project", "Building a Python app", "Education", ["python", "final"])
            p2 = store.add_memory("Python Learning Notes", "Notes about learning python", "Education", ["python"])
            store.add_memory("Cooking", "Pasta with tomatoes", "Personal", ["food"])
            prefix_ids = {m.id for m in store.search_title_prefix("Py")}
            self.assertEqual(prefix_ids, {p1.id, p2.id})
            self.assertEqual(store.search_keyword("python")[0].id, p1.id)
            self.assertEqual(store.search_keyword("final")[0].id, p1.id)
            self.assertEqual(store.search_keyword("education")[0].id, p1.id)
            self.assertEqual(store.search_keyword("Pasta")[0].title, "Cooking")
            self.assertEqual(store.search_keyword("nothing-matches"), [])
            self.assertEqual(len(store.search_keyword("")), 3)
            retrieved = store.retrieve_for_ai("What did I save about my Python project?", limit=5)
            self.assertTrue(retrieved)
            self.assertEqual(retrieved[0].id, p1.id)

    def test_trie_rebuild_after_edit_delete(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store = self.make_store(tmp)
            mem = store.add_memory("Python Project", "code")
            self.assertTrue(store.search_title_prefix("Py"))
            store.update_memory(mem.id, title="Cooking Notes")
            self.assertEqual(store.search_title_prefix("Py"), [])
            self.assertTrue(store.search_title_prefix("Coo"))
            store.delete_memory(mem.id)
            self.assertEqual(store.search_title_prefix("Coo"), [])

    def test_related_categories_tags(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store = self.make_store(tmp)
            a = store.add_memory("Python Project Plan", "data structures project plan in python", "Education", ["python", "ds"])
            b = store.add_memory("Python Exam Notes", "exam notes for python data structures", "Education", ["python", "exam"])
            store.add_memory("Cooking", "pasta", "Personal", ["food"])
            related_ids = [m.id for m in store.related(a.id, limit=5)]
            self.assertIn(b.id, related_ids)
            self.assertNotIn(a.id, related_ids)
            self.assertIn("Education", store.categories())
            self.assertIn("python", {t.lower() for t in store.all_tags()})

    def test_json_persistence(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "memories.json"
            store = MemoryStore(path)
            mem = store.add_memory("Persistent", "still here", "General", ["x"])
            reloaded = MemoryStore(path)
            self.assertEqual(reloaded.get_memory(mem.id).content, "still here")
            reloaded.update_memory(mem.id, content="changed")
            self.assertEqual(MemoryStore(path).get_memory(mem.id).content, "changed")
            MemoryStore(path).delete_memory(mem.id)
            self.assertNotIn(mem.id, MemoryStore(path).memories)

    def test_invalid_json_recovers_and_autosaves(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "memories.json"
            path.write_text("NOT JSON", encoding="utf-8")
            store = MemoryStore(path)
            self.assertEqual(store.count(), 0)
            self.assertTrue(store.load_warning)
            store.add_memory("Fresh", "clean")
            self.assertEqual(MemoryStore(path).count(), 1)

    def test_trie_dictionary_consistency(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store = self.make_store(tmp)
            mem = store.add_memory("Searchable Title", "database keyword content", tags=["storage"])
            ids: set[str] = set()

            def collect(node):
                ids.update(node.memory_ids)
                for child in node.children.values():
                    collect(child)

            collect(store.trie.root)
            self.assertIn(mem.id, ids)
            self.assertTrue(all(mid in store.memories for mid in ids))


class FakeResponse:
    def __init__(self, text: str) -> None:
        self.text = text


class FakeModels:
    def __init__(self, output: str = "FAKE ANSWER", exc: Exception | None = None) -> None:
        self.output = output
        self.exc = exc
        self.prompts: list[str] = []
        self.models_used: list[str] = []

    def generate_content(self, model: str, contents: str) -> FakeResponse:
        self.models_used.append(model)
        self.prompts.append(contents)
        if self.exc is not None:
            raise self.exc
        return FakeResponse(self.output)


class FakeClient:
    def __init__(self, output: str = "FAKE ANSWER", exc: Exception | None = None) -> None:
        self.models = FakeModels(output, exc)


def make_ai(output: str = "FAKE ANSWER", exc: Exception | None = None) -> AIAssistant:
    ai = AIAssistant(api_key="")
    ai.client = FakeClient(output, exc)
    return ai


def sample_memory() -> Memory:
    return Memory(
        title="Python Project",
        content="My semester project uses a Trie and dictionary. I must submit it Friday.",
        category="Education",
        tags=["python", "project"],
        created_at="2024-01-02T10:00:00",
    )


class TestAIAssistant(unittest.TestCase):
    def test_missing_key_and_empty_results_graceful(self) -> None:
        ai = AIAssistant(api_key="")
        self.assertFalse(ai.available)
        self.assertIn("GEMINI_API_KEY", ai.unavailable_reason)
        with self.assertRaises(AIUnavailable):
            ai.answer("What did I save about Python?", [sample_memory()])
        with self.assertRaises(AIUnavailable):
            ai.summarize_memory(sample_memory())
        self.assertTrue(ai.extract_keywords("Python python project project data"))
        self.assertEqual(ai.answer("hello", []), EMPTY_RESULTS_MESSAGE)
        self.assertEqual(ai.summarize_many([]), EMPTY_RESULTS_MESSAGE)

    def test_answer_grounding_context_and_sources(self) -> None:
        ai = make_ai("You saved a Python project.")
        query = "What did I save about my Python project?"
        memories = [sample_memory()]
        self.assertEqual(ai.answer(query, memories), "You saved a Python project.")
        prompt = ai.client.models.prompts[-1]
        for expected in [
            query, "Python Project", "My semester project uses a Trie", "Education", "python", "2024-01-02", "ONLY"
        ]:
            self.assertIn(expected, prompt)
        self.assertIn("Never invent", GROUNDING_RULES)
        self.assertIn("Never invent", prompt)
        self.assertIn("do not contain enough information", GROUNDING_RULES.lower())

    def test_no_api_call_for_empty_results(self) -> None:
        ai = make_ai()
        self.assertEqual(ai.answer("q", []), EMPTY_RESULTS_MESSAGE)
        self.assertEqual(ai.client.models.prompts, [])
        with self.assertRaises(ValueError):
            ai.answer(" ", [sample_memory()])

    def test_summarize_modes(self) -> None:
        ai = make_ai("Summary")
        mem = sample_memory()
        self.assertEqual(ai.summarize_memory(mem), "Summary")
        single_prompt = ai.client.models.prompts[-1]
        self.assertIn(mem.content, single_prompt)
        self.assertIn("do not add outside information", single_prompt.lower())

        memories = [mem, Memory(title="Python Notes", content="More python details", category="Education", tags=["python"])]
        ai.summarize_many(memories, query="python", mode="summary")
        combined = ai.client.models.prompts[-1]
        self.assertIn("Python Notes", combined)
        self.assertIn("Python Project", combined)
        ai.summarize_many(memories, query="python", mode="key_points")
        key_points = ai.client.models.prompts[-1]
        self.assertIn("important points", key_points.lower())
        self.assertIn("Do not invent", key_points)
        ai.summarize_many(memories, query="python data", mode="find")
        self.assertIn("python data", ai.client.models.prompts[-1])

    def test_api_errors_scrub_key_and_empty_response(self) -> None:
        secret = "SUPER_SECRET_KEY_123"
        ai = AIAssistant(api_key="")
        ai.api_key = secret
        ai.client = FakeClient(exc=Exception(f"401 invalid key {secret} supplied"))
        with self.assertRaises(AIUnavailable) as ctx:
            ai.answer("question", [sample_memory()])
        message = str(ctx.exception)
        self.assertIn("Gemini API error", message)
        self.assertNotIn(secret, message)
        self.assertIn("***", message)

        empty = make_ai(output="   ")
        with self.assertRaises(AIUnavailable):
            empty.answer("q", [sample_memory()])

    def test_keyword_extraction(self) -> None:
        ai = make_ai(output='```json\n["python", "data structures", "project plan", "python"]\n```')
        self.assertEqual(ai.extract_keywords("Python data structures project plan python"), ["python", "data structures", "project plan"])
        self.assertEqual(ai.extract_keywords(""), [])

        broken = make_ai(exc=Exception("boom"))
        keywords = broken.extract_keywords("Python python python project project apple")
        self.assertIn("python", keywords)
        self.assertIn("project", keywords)

    def test_parse_keyword_list_variants(self) -> None:
        self.assertEqual(_parse_keyword_list('["a", "b"]', 8), ["a", "b"])
        self.assertEqual(_parse_keyword_list("1. apple\n2. banana", 8), ["apple", "banana"])
        self.assertEqual(_parse_keyword_list("apple, banana, apple", 8), ["apple", "banana"])
        self.assertEqual(_parse_keyword_list("", 8), [])


def tk_available() -> bool:
    try:
        import tkinter as tk

        root = tk.Tk()
        root.withdraw()
        root.destroy()
        return True
    except Exception:  # noqa: BLE001
        return False


@unittest.skipUnless(tk_available(), "tkinter display not available")
class TestGUI(unittest.TestCase):
    def make_app(self, tmp: str, ai: object | None = None):
        import tkinter as tk

        from memory_assistant.app import MemoryAssistantApp

        root = tk.Tk()
        root.withdraw()
        store = MemoryStore(Path(tmp) / "memories.json")
        app = MemoryAssistantApp(root, store, ai or AIAssistant(api_key=""))
        return root, app, store

    def pump(self, root, seconds: float = 3.0) -> None:
        end = time.time() + seconds
        while time.time() < end:
            root.update()
            time.sleep(0.02)

    def test_required_modern_widgets_exist(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root, app, _ = self.make_app(tmp)
            for attr in [
                "memory_tree", "title_entry", "content_text", "category_combo", "tags_entry", "search_entry",
                "results_tree", "result_preview", "ai_transcript", "ai_input", "save_button", "delete_button",
                "summarize_button", "related_button", "keypoints_button", "keywords_button", "count_var",
                "ai_status_var", "status_var", "ask_button", "ai_send_button",
            ]:
                self.assertTrue(hasattr(app, attr), attr)
            root.destroy()

    def test_create_view_edit_delete_and_search_flow(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root, app, store = self.make_app(tmp)
            app.title_var.set("GUI Test")
            app.category_var.set("Testing")
            app.tags_var.set("one, two")
            app._set_content("Hello from the GUI test.")
            app.on_save_memory()
            self.assertEqual(store.count(), 1)
            mem = store.list_memories()[0]
            root.update()
            self.assertTrue(app.memory_tree.exists(mem.id))
            self.assertIn("GUI Test", str(app.memory_tree.item(mem.id, "values")))

            app.on_new_memory()
            app.title_var.set("")
            app._set_content("x")
            app.on_save_memory()
            self.assertIn("Error", app.status_var.get())

            app.search_var.set("GUI")
            app.on_search()
            found = app.results_tree.get_children()
            self.assertTrue(any(app.results_tree.item(i, "values")[0] == "GUI Test" for i in found))

            app.load_memory_into_editor(mem)
            app.title_var.set("GUI Test Edited")
            app.tags_var.set("one, two, three")
            app.on_save_memory()
            self.assertEqual(store.get_memory(mem.id).title, "GUI Test Edited")
            self.assertEqual(app.save_button.cget("text"), "Save Changes")

            import memory_assistant.app as app_module

            original = app_module.messagebox.askyesno
            app_module.messagebox.askyesno = lambda *a, **k: True
            try:
                app.load_memory_into_editor(store.get_memory(mem.id))
                app.on_delete_memory()
            finally:
                app_module.messagebox.askyesno = original
            self.assertEqual(store.count(), 0)
            root.destroy()

    def test_ai_flow_and_graceful_missing_key(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:

            class FakeAI:
                available = True
                model = "fake"

                def __init__(self) -> None:
                    self.received: list[tuple[str, list[Memory]]] = []

                def status_message(self) -> str:
                    return "fake ready"

                def answer(self, query: str, memories: list[Memory]) -> str:
                    self.received.append((query, memories))
                    return f"Answer about {memories[0].title}"

                def summarize_memory(self, memory: Memory, mode: str = "summary") -> str:
                    return "summary"

                def summarize_many(self, memories, query="", mode="summary", max_memories=10) -> str:
                    return "many"

                def extract_keywords(self, text: str, max_keywords: int = 8, fallback: bool = True) -> list[str]:
                    return ["kw"]

            fake = FakeAI()
            root, app, store = self.make_app(tmp, ai=fake)
            store.add_memory("Python Project", "Building python app", "Education", ["python"])
            app.refresh_dashboard()
            app.ai_input.insert(0, "What did I save about my Python project?")
            app.on_ask_ai()
            self.pump(root)
            transcript = app.ai_transcript.get("1.0", "end")
            self.assertIn("Answer about Python Project", transcript)
            self.assertIn("Sources", transcript)
            root.destroy()

    def test_ai_no_results_and_missing_key_not_crash(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root, app, store = self.make_app(tmp, ai=AIAssistant(api_key=""))
            app.ai_input.insert(0, "quantum chromodynamics sandwiches")
            app.on_ask_ai()
            self.pump(root, 1.0)
            self.assertIn("couldn't find", app.ai_transcript.get("1.0", "end").lower())
            root.destroy()

        with tempfile.TemporaryDirectory() as tmp:
            root, app, store = self.make_app(tmp, ai=AIAssistant(api_key=""))
            store.add_memory("Python Project", "python app", "General", ["python"])
            app.refresh_dashboard()
            app.ai_input.insert(0, "python")
            app.on_ask_ai()
            self.pump(root)
            self.assertIn("GEMINI_API_KEY", app.ai_transcript.get("1.0", "end"))
            root.destroy()


if __name__ == "__main__":
    unittest.main()
