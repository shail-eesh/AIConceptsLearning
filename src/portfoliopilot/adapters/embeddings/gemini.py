"""Gemini embeddings via LiteLLM (free tier).

CONCEPT: embeddings (see docs/concepts/embeddings-vectorstore.md). Same vendor-abstraction
story as the chat LLM: we go through LiteLLM so the embedding provider is a config string.
Gemini's embedding model is free-tier and first-party (Anthropic has no embeddings API —
a reason Gemini is a good default here).

`gemini-embedding-001` natively returns 3072-dim vectors but is trained so a *prefix* of the
vector still works (Matryoshka representation learning). We ask for 768 so the vectors fit
the existing pgvector(768) column — smaller index, faster search, a little less precision.
(`text-embedding-004`, the original 768-dim model, has been retired by Google.)
"""

from __future__ import annotations

from collections.abc import Sequence

import litellm

from portfoliopilot.config import get_settings

_DIM = 768


class GeminiEmbedder:
    """Real embeddings. Implements `Embedder`."""

    def __init__(
        self, model: str = "gemini/gemini-embedding-001", api_key: str | None = None
    ) -> None:
        self._model = model
        self._api_key = api_key if api_key is not None else get_settings().google_api_key

    @property
    def dimension(self) -> int:
        return _DIM

    async def embed(self, texts: Sequence[str]) -> list[list[float]]:
        response = await litellm.aembedding(
            model=self._model, input=list(texts), api_key=self._api_key, dimensions=_DIM
        )
        # LiteLLM normalizes to OpenAI's response shape: data[i].embedding.
        return [item["embedding"] for item in response.data]
