"""pgvector-backed store for the RAG corpus (Tier-3) and the facts KB (Tier-2).

`chunks.py` — write chunks+embeddings; hybrid search (parallel BM25 + vector + RRF).
`facts.py`  — upsert/lookup structured Tier-2 facts (keyed, exact).
"""
