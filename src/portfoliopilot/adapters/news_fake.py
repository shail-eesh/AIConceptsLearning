"""Fake news provider for offline tests/demo. Implements `NewsProvider`."""

from __future__ import annotations

from collections.abc import Sequence

from portfoliopilot.domain.news import Headline


class FakeNewsProvider:
    """Returns canned headlines keyed by ticker (deterministic)."""

    def __init__(self, headlines: dict[str, list[Headline]] | None = None) -> None:
        self._headlines = headlines or {}

    async def latest_headlines(self, tickers: Sequence[str]) -> list[Headline]:
        out: list[Headline] = []
        for ticker in tickers:
            out.extend(self._headlines.get(ticker.upper(), []))
        return out
