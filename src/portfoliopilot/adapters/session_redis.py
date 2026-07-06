"""Redis-backed chat session store.

CONCEPT: conversation memory (see docs/concepts/sse-chat-ui.md)

Implements `SessionStore` on Redis so chat history survives across processes/workers and
can expire automatically. Each session is a Redis list of JSON-serialized `Message`s under
`chat:session:{id}`, with a TTL so abandoned demo conversations clean themselves up.

The only Redis-aware code in the app — the port keeps the chat engine and endpoint unaware
of where history lives. In-memory (`InMemorySessionStore`) is the swap-in for tests/dev.
"""

from __future__ import annotations

from redis.asyncio import Redis

from portfoliopilot.domain.llm import Message

# Demo conversations expire after a day so the store doesn't grow unbounded.
_SESSION_TTL_SECONDS = 24 * 60 * 60


class RedisSessionStore:
    """Chat history on Redis. Implements `SessionStore`."""

    def __init__(self, redis: Redis, ttl_seconds: int = _SESSION_TTL_SECONDS) -> None:
        self._redis = redis
        self._ttl = ttl_seconds

    @staticmethod
    def _key(session_id: str) -> str:
        return f"chat:session:{session_id}"

    async def get_history(self, session_id: str) -> list[Message]:
        raw = await self._redis.lrange(self._key(session_id), 0, -1)
        return [Message.model_validate_json(item) for item in raw]

    async def append(self, session_id: str, message: Message) -> None:
        key = self._key(session_id)
        await self._redis.rpush(key, message.model_dump_json())
        # Refresh TTL on each write so active conversations don't expire mid-use.
        await self._redis.expire(key, self._ttl)

    async def clear(self, session_id: str) -> None:
        await self._redis.delete(self._key(session_id))
