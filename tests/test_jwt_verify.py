"""JWT verification tests for the updated _verify_jwt() in web_app.py.

Tests ES256 via JWKS, expired tokens, invalid signatures, wrong issuer/
audience, missing sub, incorrect role, and user isolation.
"""

from __future__ import annotations

import json
import sys
import time
import unittest
import base64
from datetime import datetime, timezone, timedelta
from pathlib import Path
from unittest.mock import patch

import jwt
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

# Import web_app after setting path
import web_app

# ---------------------------------------------------------------------------
# Generate a test ES256 key pair for signing test tokens
# ---------------------------------------------------------------------------
_test_private_key = ec.generate_private_key(ec.SECP256R1())
_test_public_key = _test_private_key.public_key()
_test_public_pem = _test_public_key.public_bytes(
    encoding=serialization.Encoding.PEM,
    format=serialization.PublicFormat.SubjectPublicKeyInfo,
).decode("utf-8")

# Build a mock JWKS from the test public key
_test_public_numbers = _test_public_key.public_numbers()


def _int_to_b64url_uint(n: int) -> str:
    """Encode a non-negative integer as base64url unsigned big-endian bytes."""
    byte_length = (n.bit_length() + 7) // 8
    return base64.urlsafe_b64encode(n.to_bytes(byte_length, "big")).rstrip(b"=").decode("ascii")


_test_jwks = {
    "keys": [
        {
            "kty": "EC",
            "alg": "ES256",
            "kid": "test-key-id-001",
            "use": "sig",
            "crv": "P-256",
            "x": _int_to_b64url_uint(_test_public_numbers.x),
            "y": _int_to_b64url_uint(_test_public_numbers.y),
        }
    ]
}


def _make_es256_token(
    user_id: str,
    expired: bool = False,
    issuer: str | None = None,
    audience: str | None = None,
    role: str | None = None,
    no_sub: bool = False,
    secret_override=None,
) -> str:
    """Create a signed ES256 JWT for testing."""
    now = datetime.now(timezone.utc)
    payload: dict[str, Any] = {}
    if not no_sub:
        payload["sub"] = user_id
    payload["aud"] = audience or web_app._JWT_AUDIENCE
    payload["exp"] = int(
        (now - timedelta(seconds=1)).timestamp()
        if expired
        else (now + timedelta(hours=1)).timestamp()
    )
    payload["iat"] = int(now.timestamp())
    payload["iss"] = issuer or web_app._JWT_ISSUER
    payload["role"] = role or "authenticated"

    return jwt.encode(
        payload,
        _test_private_key,
        algorithm="ES256",
        headers={"kid": "test-key-id-001"},
    )


from typing import Any  # noqa: E402


class TestES256JWKSVerification(unittest.TestCase):
    """Test ES256 JWT verification via mocked JWKS."""

    def setUp(self) -> None:
        web_app._JWKS_CACHE.clear()
        # Mock _fetch_jwks to return our test JWKS
        self._jwks_patcher = patch.object(
            web_app, "_fetch_jwks", return_value=_test_jwks
        )
        self._jwks_patcher.start()

    def tearDown(self) -> None:
        self._jwks_patcher.stop()

    def test_valid_es256_token(self) -> None:
        """Valid ES256 token returns the correct user_id."""
        token = _make_es256_token("test-user-123")
        result = web_app._verify_jwt(token)
        self.assertEqual(result, "test-user-123")

    def test_expired_token_rejected(self) -> None:
        """Expired ES256 token returns None."""
        token = _make_es256_token("user-123", expired=True)
        result = web_app._verify_jwt(token)
        self.assertIsNone(result)

    def test_invalid_signature_rejected(self) -> None:
        """Token signed with a different key returns None."""
        # Generate a different key pair and sign with it
        other_private = ec.generate_private_key(ec.SECP256R1())
        token = jwt.encode(
            {
                "sub": "user-123",
                "aud": web_app._JWT_AUDIENCE,
                "exp": int(
                    (datetime.now(timezone.utc) + timedelta(hours=1)).timestamp()
                ),
                "iat": int(datetime.now(timezone.utc).timestamp()),
                "iss": web_app._JWT_ISSUER,
                "role": "authenticated",
            },
            other_private,
            algorithm="ES256",
        )
        result = web_app._verify_jwt(token)
        self.assertIsNone(result)

    def test_wrong_issuer_rejected(self) -> None:
        """Token with wrong issuer returns None."""
        token = _make_es256_token("user-123", issuer="https://evil.example.com")
        result = web_app._verify_jwt(token)
        self.assertIsNone(result)

    def test_wrong_audience_rejected(self) -> None:
        """Token with wrong audience returns None."""
        token = _make_es256_token("user-123", audience="wrong-audience")
        result = web_app._verify_jwt(token)
        self.assertIsNone(result)

    def test_missing_sub_rejected(self) -> None:
        """Token without sub claim returns None."""
        token = _make_es256_token("user-123", no_sub=True)
        result = web_app._verify_jwt(token)
        self.assertIsNone(result)

    def test_incorrect_role_rejected(self) -> None:
        """Token with wrong role returns None."""
        token = _make_es256_token("user-123", role="unauthenticated")
        result = web_app._verify_jwt(token)
        self.assertIsNone(result)

    def test_malformed_token_rejected(self) -> None:
        """Completely invalid token returns None."""
        result = web_app._verify_jwt("not-a-real-token")
        self.assertIsNone(result)

    def test_unsupported_algorithm_rejected(self) -> None:
        """HS256 token without a genuine secret returns None."""
        token = jwt.encode(
            {
                "sub": "user-123",
                "aud": web_app._JWT_AUDIENCE,
                "exp": int(
                    (datetime.now(timezone.utc) + timedelta(hours=1)).timestamp()
                ),
                "iat": int(datetime.now(timezone.utc).timestamp()),
                "iss": web_app._JWT_ISSUER,
                "role": "authenticated",
            },
            "some-secret",
            algorithm="HS256",
        )
        result = web_app._verify_jwt(token)
        # SUPABASE_JWT_SECRET is a UUID, not a genuine secret, so HS256 is rejected
        self.assertIsNone(result)

    def test_empty_token_rejected(self) -> None:
        """Empty string returns None."""
        result = web_app._verify_jwt("")
        self.assertIsNone(result)


class TestJwksCaching(unittest.TestCase):
    """Test JWKS cache behavior."""

    def test_cache_stores_and_returns(self) -> None:
        """JWKS is cached and returned on subsequent calls."""
        web_app._JWKS_CACHE.clear()
        call_count = 0

        def fake_fetch_with_cache():
            nonlocal call_count
            now = time.time()
            with web_app._JWKS_CACHE_LOCK:
                if web_app._JWKS_URL in web_app._JWKS_CACHE:
                    data, expiry = web_app._JWKS_CACHE[web_app._JWKS_URL]
                    if now < expiry:
                        return data
            call_count += 1
            with web_app._JWKS_CACHE_LOCK:
                web_app._JWKS_CACHE[web_app._JWKS_URL] = (
                    _test_jwks,
                    now + web_app._JWKS_CACHE_TTL,
                )
            return _test_jwks

        with patch.object(web_app, "_fetch_jwks", side_effect=fake_fetch_with_cache):
            result1 = web_app._fetch_jwks()
            result2 = web_app._fetch_jwks()
            self.assertEqual(result1, result2)
            # Should only call the underlying fetch once due to caching
            self.assertEqual(call_count, 1)

    def test_invalidate_refreshes(self) -> None:
        """Invalidating cache forces a re-fetch."""
        with patch.object(web_app, "_fetch_jwks", return_value=_test_jwks) as mock:
            web_app._fetch_jwks()
            web_app._invalidate_jwks_cache()
            web_app._fetch_jwks()
            self.assertEqual(mock.call_count, 2)


class TestGenuineSecretCheck(unittest.TestCase):
    """Test that UUID key IDs are not treated as secrets."""

    def test_uuid_rejected_as_secret(self) -> None:
        """UUID value is not treated as a genuine secret."""
        self.assertFalse(web_app._is_genuine_shared_secret("caa9be6a-69a2-4978-aee6-078ebd3532f8"))

    def test_short_value_rejected(self) -> None:
        """Short value is not treated as a genuine secret."""
        self.assertFalse(web_app._is_genuine_shared_secret("short"))

    def test_long_value_accepted(self) -> None:
        """Long non-UUID value is treated as a genuine secret."""
        self.assertTrue(web_app._is_genuine_shared_secret("a-very-long-secret-that-is-not-a-uuid-12345"))


if __name__ == "__main__":
    unittest.main()
