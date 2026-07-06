"""Tests for the news-watcher workflow + materiality classifier (offline)."""

from __future__ import annotations

from decimal import Decimal

from portfoliopilot.adapters.eventbus import InMemoryEventBus
from portfoliopilot.adapters.llm.fake import FakeLLMProvider
from portfoliopilot.adapters.news_fake import FakeNewsProvider
from portfoliopilot.agents.runtime.budgets import Budgets
from portfoliopilot.agents.watchers.materiality import classify_materiality
from portfoliopilot.agents.watchers.news import NewsWatcher
from portfoliopilot.domain.llm import LLMResponse, Message, Role, Usage
from portfoliopilot.domain.news import Headline, MaterialityCategory


def _classify(json_obj: str) -> LLMResponse:
    return LLMResponse(
        message=Message(role=Role.ASSISTANT, content=json_obj), model="fake/model", usage=Usage()
    )


def _headline(hid: str, title: str) -> Headline:
    return Headline(id=hid, ticker="RELIANCE", title=title, url=f"http://x/{hid}")


class TestMateriality:
    async def test_valid_classification(self) -> None:
        llm = FakeLLMProvider([_classify('{"category":"earnings","is_material":true}')])
        m = await classify_materiality(llm, "m", _headline("1", "Q1 profit jumps"))
        assert m.category == MaterialityCategory.EARNINGS
        assert m.is_material is True

    async def test_bad_json_fails_safe_to_routine(self) -> None:
        llm = FakeLLMProvider([_classify("not json")])
        m = await classify_materiality(llm, "m", _headline("1", "x"))
        assert m.category == MaterialityCategory.ROUTINE
        assert m.is_material is False


class TestNewsWatcher:
    async def test_publishes_only_material_alerts(self) -> None:
        news = FakeNewsProvider(
            {
                "RELIANCE": [
                    _headline("1", "Reliance Q1 profit jumps 20%"),
                    _headline("2", "Reliance to acquire a startup"),
                    _headline("3", "Reliance CEO speaks at a conference"),
                ]
            }
        )
        llm = FakeLLMProvider(
            [
                _classify('{"category":"earnings","is_material":true}'),
                _classify('{"category":"m&a","is_material":true}'),
                _classify('{"category":"routine","is_material":false}'),
            ]
        )
        bus = InMemoryEventBus()
        watcher = NewsWatcher(news, llm, bus, model="m")

        result = await watcher.run("run-1", ["RELIANCE"])

        assert result.n_headlines == 3
        assert result.n_alerts == 2  # earnings + m&a; routine skipped
        assert len(bus.events("alerts")) == 2
        assert result.stopped_reason == "completed"
        assert result.cost_usd > Decimal("0")

    async def test_dedupes_identical_headline(self) -> None:
        dup = _headline("1", "Reliance Q1 profit jumps 20%")
        news = FakeNewsProvider({"RELIANCE": [dup, dup]})  # same id twice
        # Only ONE classify call happens (second is deduped before classification).
        llm = FakeLLMProvider([_classify('{"category":"earnings","is_material":true}')])
        bus = InMemoryEventBus()

        result = await NewsWatcher(news, llm, bus, model="m").run("run-1", ["RELIANCE"])

        assert result.n_alerts == 1
        assert len(bus.events("alerts")) == 1

    async def test_cost_budget_stops_the_run(self) -> None:
        news = FakeNewsProvider(
            {"RELIANCE": [_headline(str(i), f"headline {i}") for i in range(10)]}
        )
        # Every classify is material, but a tiny cost budget trips after a couple.
        llm = FakeLLMProvider([_classify('{"category":"earnings","is_material":true}')] * 10)
        bus = InMemoryEventBus()
        watcher = NewsWatcher(
            news,
            llm,
            bus,
            model="m",
            budgets=Budgets(max_iterations=100, max_cost_usd=Decimal("0.00025")),
        )

        result = await watcher.run("run-1", ["RELIANCE"])
        # Bounded: it stopped on the cost budget, not after all 10.
        assert result.stopped_reason == "max_cost"
        assert result.n_alerts < 10
