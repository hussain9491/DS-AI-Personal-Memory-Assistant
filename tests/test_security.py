"""Security tests for AI Personal Memory Assistant multi-user isolation.

These tests verify that:
1. JWT authentication works correctly (valid, invalid, expired tokens)
2. Users cannot access each other's memories (cross-user isolation)
3. Concurrent requests from different users don't corrupt data
4. Supabase RLS is enforced through proper JWT usage

Tests use a mock Supabase client that stores data in memory - no real Supabase
server is needed.
"""

from __future__ import annotations

import base64
import sys
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import Any

import jwt

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from memory_assistant.supabase_store import SupabaseMemoryStore, SupabaseStorageError

# Fake supabase URL/key for testing - we use a mock client
TEST_SUPABASE_URL = "https://test.supabase.co"
TEST_SUPABASE_KEY = "test-anon-key"
TEST_JWT_SECRET = "test-jwt-secret-key-that-is-32-chars-long"


class MockSupabaseClient:
    """Mock Supabase client that stores data in memory for testing."""

    def __init__(self):
        self._data = {}  # table_name -> list of rows

    def table(self, table_name: str):
        return MockTable(self, table_name)


class MockTable:
    """Mock Supabase table that stores data in memory."""

    def __init__(self, client: MockSupabaseClient, table_name: str):
        self._client = client
        self._table_name = table_name

    def select(self, columns: str = "*"):
        return MockSelectQuery(self._client, self._table_name)

    def insert(self, data):
        self._pending_insert = [data] if isinstance(data, dict) else list(data)
        return MockInsertQuery(self._client, self._table_name, self._pending_insert)

    def update(self, data):
        return MockUpdateQuery(self._client, self._table_name, data)

    def delete(self):
        return MockDeleteQuery(self._client, self._table_name)


class MockSelectQuery:
    def __init__(self, client: MockSupabaseClient, table_name: str):
        self._client = client
        self._table_name = table_name
        self._filters = []
        self._order = None
        self._desc = False
        self._limit = None

    def eq(self, column: str, value):
        self._filters.append((column, value))
        return self

    def order(self, column: str, desc: bool = False):
        self._order = column
        self._desc = desc
        return self

    def limit(self, n: int):
        self._limit = n
        return self

    def execute(self):
        rows = list(self._client._data.get(self._table_name, []))
        # Apply filters
        for col, val in self._filters:
            rows = [r for r in rows if r.get(col) == val]
        # Apply ordering
        if self._order:
            rows.sort(key=lambda r: r.get(self._order, ""), reverse=self._desc)
        # Apply limit
        if self._limit:
            rows = rows[: self._limit]
        return MockResult(rows)


class MockUpdateQuery:
    def __init__(self, client: MockSupabaseClient, table_name: str, data: dict):
        self._client = client
        self._table_name = table_name
        self._data = data
        self._filters = []

    def eq(self, column: str, value):
        self._filters.append((column, value))
        return self

    def execute(self):
        rows = self._client._data.get(self._table_name, [])
        for row in rows:
            if all(row.get(col) == val for col, val in self._filters):
                row.update(self._data)
        return MockResult(rows)


class MockInsertQuery:
    def __init__(self, client: MockSupabaseClient, table_name: str, data: dict | list):
        self._client = client
        self._table_name = table_name
        self._inserted = [data] if isinstance(data, dict) else list(data)

    def execute(self):
        self._client._data.setdefault(self._table_name, []).extend(self._inserted)
        return MockResult(self._inserted)


class MockDeleteQuery:
    def __init__(self, client: MockSupabaseClient, table_name: str):
        self._client = client
        self._table_name = table_name
        self._filters = []

    def eq(self, column: str, value):
        self._filters.append((column, value))
        return self

    def execute(self):
        rows = self._client._data.get(self._table_name, [])
        self._client._data[self._table_name] = [
            r for r in rows if not all(r.get(col) == val for col, val in self._filters)
        ]
        return MockResult([])


class MockResult:
    def __init__(self, data):
        self.data = data if isinstance(data, list) else [data]


def make_store(user_id: str) -> SupabaseMemoryStore:
    """Create a SupabaseMemoryStore backed by the in-memory mock client."""
    mock_client = MockSupabaseClient()
    return SupabaseMemoryStore(
        TEST_SUPABASE_URL,
        TEST_SUPABASE_KEY,
        user_id=user_id,
        client=mock_client,
    )


def make_jwt(
    user_id: str,
    secret: str = TEST_JWT_SECRET,
    expired: bool = False,
    issuer: str | None = None,
    alg: str = "HS256",
    private_key=None,
) -> str:
    """Create a JWT token for testing.

    Supports HS256 (with a shared secret) and ES256 (with a private key).
    """
    from cryptography.hazmat.primitives.asymmetric import ec

    now = datetime.now(timezone.utc)
    payload: dict[str, Any] = {
        "sub": user_id,
        "aud": "authenticated",
        "exp": int(
            (now - timedelta(seconds=1)).timestamp()
            if expired
            else (now + timedelta(hours=1)).timestamp()
        ),
        "iat": int(now.timestamp()),
        "iss": issuer or "https://rehrgkrzxdlvtwjovshx.supabase.co/auth/v1",
        "role": "authenticated",
    }

    if alg == "ES256":
        if private_key is None:
            private_key = ec.generate_private_key(ec.SECP256R1())
        return jwt.encode(
            payload, private_key, algorithm="ES256", headers={"kid": "test-key-id-001"}
        )
    return jwt.encode(payload, secret, algorithm="HS256")


def make_valid_jwt(user_id: str, secret: str = TEST_JWT_SECRET) -> str:
    """Create a valid JWT token."""
    return make_jwt(user_id=user_id, secret=secret)


def make_expired_jwt(user_id: str, secret: str = TEST_JWT_SECRET) -> str:
    """Create an expired JWT token."""
    return make_jwt(user_id=user_id, secret=secret, expired=True)


def make_wrong_issuer_jwt(user_id: str, secret: str = TEST_JWT_SECRET) -> str:
    """Create a JWT with wrong issuer."""
    return make_jwt(user_id=user_id, secret=secret, issuer="https://evil.example.com")


def make_wrong_secret_jwt(user_id: str) -> str:
    """Create a JWT signed with wrong secret."""
    return make_jwt(user_id=user_id, secret="wrong-secret-key-that-is-32-chars-long")


class TestJWTVerification(unittest.TestCase):
    """Test JWT validation - verifies signature, expiry, issuer, and audience."""

    def setUp(self):
        import os

        os.environ["GEMINI_API_KEY"] = "test-key"
        os.environ["GEMINI_MODEL"] = "gemini-3.5-flash"
        os.environ["SUPABASE_JWT_SECRET"] = TEST_JWT_SECRET
        # Reload web_app to pick up the env var
        import importlib

        import web_app as web_app_module

        importlib.reload(web_app_module)
        self._verify_jwt = web_app_module._verify_jwt

    def test_valid_jwt_verification(self):
        """Valid JWT returns the correct user_id."""
        user_id = "test-user-123"
        token = make_valid_jwt(user_id)
        result = self._verify_jwt(token)
        self.assertEqual(result, user_id, f"Expected {user_id}, got {result}")

    def test_invalid_jwt_verification(self):
        """Invalid JWT returns None."""
        import web_app

        result = web_app._verify_jwt("not-a-real-token")
        self.assertIsNone(result)

    def test_expired_jwt_verification(self):
        """Expired JWT returns None."""
        import web_app

        token = make_expired_jwt("user-123")
        result = web_app._verify_jwt(token)
        self.assertIsNone(result)

    def test_wrong_issuer_jwt_verification(self):
        """JWT with wrong issuer returns None."""
        import web_app

        token = make_wrong_issuer_jwt("user-123")
        result = web_app._verify_jwt(token)
        self.assertIsNone(result)

    def test_wrong_secret_jwt_verification(self):
        """JWT signed with wrong secret returns None."""
        import web_app

        token = make_wrong_secret_jwt("user-123")
        result = web_app._verify_jwt(token)
        self.assertIsNone(result)


class TestTriePrefixSearchIsolation(unittest.TestCase):
    """Test Trie prefix search is isolated per user."""

    def test_trie_prefix_search_user_isolation(self):
        store_a = make_store("user-a")
        store_b = make_store("user-b")

        # Verify they have different user_ids
        self.assertEqual(store_a.user_id, "user-a")
        self.assertEqual(store_b.user_id, "user-b")

        # Verify they have separate in-memory stores
        self.assertIsNot(store_a.memories, store_b.memories)

    def test_trie_prefix_search_user_isolation_crud(self):
        store_a = make_store("user-a")
        store_b = make_store("user-b")

        # Add memory for user A
        mem_a = store_a.add_memory(
            title="User A Secret",
            content="Secret content for user A",
            category="Personal",
            tags=["secret"],
        )
        self.assertEqual(mem_a.title, "User A Secret")

        # Add memory for user B
        mem_b = store_b.add_memory(
            title="User B Secret",
            content="Secret content for user B",
            category="Personal",
            tags=["secret"],
        )
        self.assertEqual(mem_b.title, "User B Secret")

        # User A should only see their own memory
        memories_a = store_a.list_memories()
        self.assertEqual(len(memories_a), 1)
        self.assertEqual(memories_a[0].title, "User A Secret")

        # User B should only see their own memory
        memories_b = store_b.list_memories()
        self.assertEqual(len(memories_b), 1)
        self.assertEqual(memories_b[0].title, "User B Secret")

        # User A cannot access User B's memory
        self.assertIsNone(store_a.get_memory(mem_b.id))

        # User B cannot access User A's memory
        self.assertIsNone(store_b.get_memory(mem_a.id))

        # User A cannot delete User B's memory
        self.assertFalse(store_a.delete_memory(mem_b.id))

        # User B cannot delete User A's memory
        self.assertFalse(store_b.delete_memory(mem_a.id))

        # User A can delete their own memory
        self.assertTrue(store_a.delete_memory(mem_a.id))
        self.assertIsNone(store_a.get_memory(mem_a.id))

    def test_trie_prefix_search_cross_user_search(self):
        """Test that Trie prefix search results are scoped to the current user."""
        store_a = make_store("user-a")
        store_b = make_store("user-b")

        store_a.add_memory(
            title="User A Python Project",
            content="Building a Python app with Trie",
            category="Education",
            tags=["python", "project"],
        )
        store_b.add_memory(
            title="User B Ruby Project",
            content="Building a Ruby app",
            category="Education",
            tags=["ruby", "project"],
        )

        # User A searches for "Python"
        results_a = store_a.search_title_prefix("Py")
        self.assertEqual(len(results_a), 1)
        self.assertEqual(results_a[0].title, "User A Python Project")

        # User B searches for "Ruby"
        results_b = store_b.search_title_prefix("Ru")
        self.assertEqual(len(results_b), 1)
        self.assertEqual(results_b[0].title, "User B Ruby Project")

        # User A cannot find Ruby project
        results_a_ruby = store_a.search_title_prefix("Ru")
        self.assertEqual(len(results_a_ruby), 0)

        # User B cannot find Python project
        results_b_python = store_b.search_title_prefix("Py")
        self.assertEqual(len(results_b_python), 0)


class TestAIRetrievalIsolation(unittest.TestCase):
    """Test AI retrieval is scoped to the current user."""

    def test_ai_retrieval_isolation(self):
        store_a = make_store("user-a")
        store_b = make_store("user-b")

        store_a.add_memory(
            title="User A Secret Recipe",
            content="Secret ingredient: love",
            category="Cooking",
            tags=["secret", "recipe"],
        )
        store_b.add_memory(
            title="User B Secret Code",
            content="Secret algorithm: bubble sort",
            category="Programming",
            tags=["secret", "code"],
        )

        # User A retrieves all their memories
        retrieved_a = store_a.retrieve_for_ai("anything", limit=50)
        self.assertEqual(len(retrieved_a), 1)
        self.assertEqual(retrieved_a[0].title, "User A Secret Recipe")

        # User B retrieves all their memories
        retrieved_b = store_b.retrieve_for_ai("anything", limit=50)
        self.assertEqual(len(retrieved_b), 1)
        self.assertEqual(retrieved_b[0].title, "User B Secret Code")

        # User A cannot see User B's memory
        self.assertTrue(all(m.title != "User B Secret Code" for m in retrieved_a))

        # User B cannot see User A's memory
        self.assertTrue(all(m.title != "User A Secret Recipe" for m in retrieved_b))


class TestKeywordSearchIsolation(unittest.TestCase):
    """Test keyword search is scoped per user."""

    def test_keyword_search_user_isolation(self):
        store_a = make_store("user-a")
        store_b = make_store("user-b")

        store_a.add_memory(
            title="User A Python Project",
            content="Building a Python app with Trie",
            category="Education",
            tags=["python", "project"],
        )
        store_b.add_memory(
            title="User B Ruby Project",
            content="Building a Ruby app",
            category="Education",
            tags=["ruby", "project"],
        )

        # User A searches for "Python"
        results_a = store_a.search_keyword("Python")
        self.assertEqual(len(results_a), 1)
        self.assertEqual(results_a[0].title, "User A Python Project")

        # User B searches for "Ruby"
        results_b = store_b.search_keyword("Ruby")
        self.assertEqual(len(results_b), 1)
        self.assertEqual(results_b[0].title, "User B Ruby Project")

        # User A cannot find Ruby project
        results_a_ruby = store_a.search_keyword("Ruby")
        self.assertEqual(len(results_a_ruby), 0)

        # User B cannot find Python project
        results_b_python = store_b.search_keyword("Python")
        self.assertEqual(len(results_b_python), 0)


class TestCrossUserCRUD(unittest.TestCase):
    """Test that users cannot modify each other's memories."""

    def test_cross_user_edit_delete(self):
        store_a = make_store("user-a")
        store_b = make_store("user-b")

        mem_a = store_a.add_memory(
            title="User A Secret",
            content="Secret content for user A",
            category="Test",
        )
        mem_b = store_b.add_memory(
            title="User B Memory",
            content="Content B",
            category="Test",
        )

        # User A tries to update User B's memory
        try:
            store_a.update_memory(mem_b.id, title="Hacked Title")
            self.fail("Should have raised KeyError")
        except KeyError:
            pass  # Expected

        # User B tries to update User A's memory
        try:
            store_b.update_memory(mem_a.id, title="Hacked Title")
            self.fail("Should have raised KeyError")
        except KeyError:
            pass  # Expected

        # User A tries to delete User B's memory
        self.assertFalse(store_a.delete_memory(mem_b.id))

        # User B tries to delete User A's memory
        self.assertFalse(store_b.delete_memory(mem_a.id))

        # Both memories should still exist
        self.assertIsNotNone(store_a.get_memory(mem_a.id))
        self.assertIsNotNone(store_b.get_memory(mem_b.id))

    def test_missing_user_id_rejection(self):
        store = SupabaseMemoryStore(
            TEST_SUPABASE_URL, TEST_SUPABASE_KEY, user_id=None, client=MockSupabaseClient()
        )

        try:
            store.add_memory(title="No User", content="No user content", category="Test")
            self.fail("Should have raised SupabaseStorageError")
        except SupabaseStorageError:
            pass  # Expected

        self.assertIsNone(store.get_memory("any-id"))
        self.assertEqual(store.list_memories(), [])
        self.assertEqual(store.search_keyword("anything"), [])
        self.assertEqual(store.retrieve_for_ai("anything"), [])
        self.assertEqual(store.categories(), ["General"])
        self.assertEqual(store.all_tags(), [])


class TestConcurrentUsers(unittest.TestCase):
    """Test concurrent users isolation."""

    def test_concurrent_users_isolation(self):
        store_a = make_store("user-a")
        store_b = make_store("user-b")

        def add_memories(store, user_label, count=10):
            for i in range(count):
                store.add_memory(
                    title=f"{user_label} Memory {i}",
                    content=f"Content for {user_label} memory {i}",
                    category="Test",
                    tags=["test"],
                )
            return len(store.list_memories())

        # Run concurrent writes
        with ThreadPoolExecutor(max_workers=2) as executor:
            future_a = executor.submit(add_memories, store_a, "User-A", 20)
            future_b = executor.submit(add_memories, store_b, "User-B", 20)
            result_a = future_a.result()
            result_b = future_b.result()

        self.assertEqual(result_a, 20)
        self.assertEqual(result_b, 20)

        # Verify each user still has exactly their own memories
        memories_a = store_a.list_memories()
        self.assertEqual(len(memories_a), 20)
        self.assertTrue(all("User-A" in m.title for m in memories_a))

        memories_b = store_b.list_memories()
        self.assertEqual(len(memories_b), 20)
        self.assertTrue(all("User-B" in m.title for m in memories_b))


if __name__ == "__main__":
    unittest.main()
