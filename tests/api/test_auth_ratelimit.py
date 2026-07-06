"""Tests for JWT demo auth + rate limiting."""

from __future__ import annotations

import pytest

from portfoliopilot.adapters.auth import create_access_token, decode_access_token
from portfoliopilot.adapters.ratelimit import InMemoryRateLimiter
from portfoliopilot.api.security import SCOPE_VIEWER, Principal


class TestJWT:
    def test_round_trip(self) -> None:
        token = create_access_token(
            "alice",
            [SCOPE_VIEWER],
            secret="test-secret-at-least-32-bytes-long!!",
            expires_minutes=60,
        )
        claims = decode_access_token(token, secret="test-secret-at-least-32-bytes-long!!")
        assert claims["sub"] == "alice"
        assert claims["scopes"] == [SCOPE_VIEWER]

    def test_wrong_secret_rejected(self) -> None:
        import jwt

        token = create_access_token(
            "alice", [], secret="right-secret-at-least-32-bytes-long!", expires_minutes=60
        )
        with pytest.raises(jwt.PyJWTError):
            decode_access_token(token, secret="wrong-secret-at-least-32-bytes-long!")

    def test_expired_token_rejected(self) -> None:
        import jwt

        secret = "test-secret-at-least-32-bytes-long!!"
        token = create_access_token("alice", [], secret=secret, expires_minutes=-1)
        with pytest.raises(jwt.ExpiredSignatureError):
            decode_access_token(token, secret=secret)


class TestPrincipal:
    def test_has_scope(self) -> None:
        p = Principal(subject="alice", scopes=["viewer"])
        assert p.has_scope("viewer")
        assert not p.has_scope("admin")


class TestRateLimiter:
    async def test_allows_up_to_limit_then_blocks(self) -> None:
        limiter = InMemoryRateLimiter()
        results = [await limiter.allow("user:alice", limit=3, window_seconds=60) for _ in range(5)]
        # First 3 allowed, remainder blocked within the same window.
        assert results == [True, True, True, False, False]

    async def test_keys_are_independent(self) -> None:
        limiter = InMemoryRateLimiter()
        assert await limiter.allow("user:a", limit=1, window_seconds=60) is True
        assert await limiter.allow("user:b", limit=1, window_seconds=60) is True
        assert await limiter.allow("user:a", limit=1, window_seconds=60) is False
