"""Read-only view of what has been ingested — for the demo's "your data" panel.

A learner can't ask good RAG questions without knowing which documents exist, so the UI
lists them (with chunk counts) and the Tier-2 facts, straight from the same tables the
pipeline searches.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from portfoliopilot.adapters.vectorstore.facts import _from_json


class CorpusCatalog:
    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._factory = session_factory

    async def documents(self) -> list[dict[str, Any]]:
        sql = text(
            "SELECT d.ticker, d.title, d.doc_type, d.source, COUNT(c.id) AS chunks, "
            "BOOL_OR(c.context IS NOT NULL AND c.context <> '') AS contextualized "
            "FROM documents d LEFT JOIN chunks c ON c.document_id = d.id "
            "GROUP BY d.id ORDER BY d.ticker"
        )
        async with self._factory() as session:
            rows = (await session.execute(sql)).mappings().all()
        return [
            {
                "ticker": r["ticker"],
                "title": r["title"],
                "doc_type": r["doc_type"],
                "source": r["source"],
                "chunks": int(r["chunks"]),
                "contextualized": bool(r["contextualized"]),
            }
            for r in rows
        ]

    async def facts(self) -> list[dict[str, Any]]:
        sql = text("SELECT ticker, kind, attributes, source FROM facts ORDER BY ticker, kind")
        async with self._factory() as session:
            rows = (await session.execute(sql)).mappings().all()
        return [
            {
                "ticker": r["ticker"],
                "kind": r["kind"],
                "attributes": _from_json(r["attributes"]),
                "source": r["source"],
            }
            for r in rows
        ]
