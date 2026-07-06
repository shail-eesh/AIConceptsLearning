"""Embedding adapters (implementations of the `Embedder` port).

`gemini.py` — real embeddings via LiteLLM (Google's free-tier embedding model).
`fake.py`   — deterministic hash-based vectors for offline, no-key tests.
"""
