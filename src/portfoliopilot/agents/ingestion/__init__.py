"""Ingestion pipeline: parse → fact-extract (Tier-2) + contextual-chunk → embed (Tier-3).

Two outputs per document (ADR-002): validated structured facts for the knowledge base, and
contextualized chunks (ADR-007) for the vector store. Deterministic where possible (chunking,
validation); the LLM is used only for judgment (situating context, fact extraction).
"""
