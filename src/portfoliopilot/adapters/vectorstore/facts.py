"""Tier-2 knowledge base repository — structured facts, keyed lookup.

CONCEPT: three-tier retrieval, Tier-2 (ADR-002). Facts extracted from filings (AGM dates,
dividends, company master) are stored relationally and looked up by (ticker, kind) — ms-fast
and with zero hallucination surface. This is the "right tool" for exact questions like
"When is Reliance's AGM?" — no RAG, no LLM at query time.
"""

from __future__ import annotations

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from portfoliopilot.domain.rag import Fact


class FactRepository:
    """Upsert + keyed lookup of Tier-2 facts."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def delete_by_source(self, source: str) -> None:
        """Remove every fact a document produced, before re-ingesting it.

        Upsert alone isn't enough: a fact the *new* run rejects (or no longer extracts)
        would otherwise survive from the old run. Replace-by-source makes re-ingestion a
        true replay of the document.
        """
        await self._session.execute(
            text("DELETE FROM facts WHERE source = :source"), {"source": source}
        )

    async def upsert(self, fact: Fact) -> None:
        """Insert or update a fact (idempotent on (ticker, kind, source)).

        WHY upsert on that key: re-ingesting the same document (replayable pipeline) must not
        create duplicate facts — the ingestion event is the single source of truth (ADR-002).
        """
        await self._session.execute(
            text(
                "INSERT INTO facts (ticker, kind, attributes, effective_date, source) "
                "VALUES (:ticker, :kind, :attributes, :effective_date, :source) "
                "ON CONFLICT (ticker, kind, source) DO UPDATE "
                "SET attributes = EXCLUDED.attributes, effective_date = EXCLUDED.effective_date"
            ),
            {
                "ticker": fact.ticker,
                "kind": fact.kind,
                # JSONB param: SQLAlchemy/asyncpg serialize a dict via json.dumps.
                "attributes": _to_json(fact.attributes),
                "effective_date": fact.effective_date,
                "source": fact.source,
            },
        )

    async def lookup(self, ticker: str, kind: str) -> list[Fact]:
        """Return all facts for (ticker, kind) — the microsecond Tier-2 path."""
        rows = (
            (
                await self._session.execute(
                    text(
                        "SELECT ticker, kind, attributes, effective_date, source "
                        "FROM facts WHERE ticker = :ticker AND kind = :kind "
                        "ORDER BY effective_date DESC NULLS LAST"
                    ),
                    {"ticker": ticker.upper(), "kind": kind},
                )
            )
            .mappings()
            .all()
        )
        return [
            Fact(
                ticker=r["ticker"],
                kind=r["kind"],
                attributes=_from_json(r["attributes"]),
                effective_date=r["effective_date"],
                source=r["source"],
            )
            for r in rows
        ]


def _to_json(attributes: dict[str, object]) -> str:
    import json

    return json.dumps(attributes)


def _from_json(value: object) -> dict[str, object]:
    """JSONB may come back as a str (raw asyncpg) or already-decoded dict — handle both."""
    import json

    if isinstance(value, str):
        parsed: dict[str, object] = json.loads(value)
        return parsed
    if isinstance(value, dict):
        return value
    return {}
