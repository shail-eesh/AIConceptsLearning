"""Benchmark: classic tool calling vs Code Mode (ADR-009). Runs fully offline.

    uv run python -m evals.codemode_benchmark            # table + JSON results
    uv run python -m evals.codemode_benchmark --json     # JSON only

CONCEPT: code-mode-mcp, measuring instead of asserting.

What is REAL here:
  * both engines (`ChatEngine`, `CodeModeEngine`) and their loops, unchanged;
  * the tool registry, scopes and handlers, plus a real MCP server (`marketdata_mcp`)
    bridged in;
  * the sandbox, actually interpreting each program;
  * the deterministic P&L domain, over the synthetic seed portfolio + fake quotes.

What is SCRIPTED (stated so nobody over-reads the numbers):
  * the model's decisions. A `MeteredScriptedLLM` replays what a competent model would emit
    in each mode. For classic mode we give it the *best case*: every independent call is
    batched into one parallel round. So Code Mode wins only where dependent steps or bulky
    intermediate data exist, not by handicapping the baseline;
  * token counts. Each call is metered by serializing exactly what would go over the wire
    (messages + tool specs, OpenAI-format JSON) and estimating tokens as ceil(chars / 4),
    the usual rule of thumb. Relative comparisons are sound; absolute numbers vary by
    tokenizer;
  * latency. A declared model: per LLM call = 400 ms overhead/TTFT + prefill at
    5,000 tok/s + decode at 80 tok/s. Tool time is real and measured (in-memory fakes, so
    tiny). The point is the *shape*: latency scales with round trips and context size.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import math
import time
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from decimal import Decimal
from pathlib import Path
from typing import Any

from mcp_servers.marketdata_mcp.server import mcp as marketdata_mcp

from portfoliopilot.adapters.db.seed import _DEMO_HOLDINGS, _DEMO_WATCHLIST
from portfoliopilot.adapters.inmemory import (
    InMemoryPortfolioRepository,
    InMemoryWatchlistRepository,
)
from portfoliopilot.adapters.quotes.fake import FakeQuoteProvider
from portfoliopilot.agents.chat.engine import ChatEngine, ChatResult
from portfoliopilot.agents.codemode.engine import EXECUTE_CODE, CodeModeEngine
from portfoliopilot.agents.codemode.mcp_bridge import register_mcp_server
from portfoliopilot.agents.prompts import PromptLibrary
from portfoliopilot.agents.tools.portfolio_tools import (
    CHAT_ALLOWED_SCOPES,
    build_default_registry,
)
from portfoliopilot.agents.tools.registry import ToolContext, ToolRegistry, ToolScope
from portfoliopilot.domain.llm import LLMResponse, Message, Role, ToolCall, ToolSpec, Usage
from portfoliopilot.domain.models import Holding

OWNER = "bench-user"
RESULTS_PATH = Path(__file__).with_name("codemode_benchmark_results.json")

# Declared latency model (see module docstring).
LATENCY_OVERHEAD_S = 0.400
PREFILL_TOK_PER_S = 5_000
DECODE_TOK_PER_S = 80

HOLDING_TICKERS = [t for (t, _q, _p, _d) in _DEMO_HOLDINGS]
WATCHLIST_TICKERS = list(_DEMO_WATCHLIST.tickers)


def estimate_tokens(text: str) -> int:
    return math.ceil(len(text) / 4)


def _wire(messages: Sequence[Message], tools: Sequence[ToolSpec] | None) -> str:
    """Serialize a request roughly as it goes over the wire (OpenAI chat format)."""
    payload = {
        "messages": [m.model_dump(mode="json", exclude_none=True) for m in messages],
        "tools": [{"type": "function", "function": t.model_dump(mode="json")} for t in tools or []],
    }
    return json.dumps(payload, ensure_ascii=False)


class MeteredScriptedLLM:
    """Replays scripted assistant messages; meters tokens from the *actual* request.

    Implements `LLMProvider`. Unlike `FakeLLMProvider` (fixed usage), input tokens here grow
    with the real transcript. That growth is exactly the cost classic tool calling pays.
    """

    def __init__(self, script: Sequence[Message]) -> None:
        self._script = list(script)
        self.calls = 0

    async def complete(
        self,
        messages: Sequence[Message],
        *,
        model: str,
        tools: Sequence[ToolSpec] | None = None,
        temperature: float = 0.0,
        max_tokens: int = 1024,
    ) -> LLMResponse:
        if self.calls >= len(self._script):
            raise AssertionError("script exhausted: the engine made an unexpected LLM call")
        message = self._script[self.calls]
        self.calls += 1
        out_text = (message.content or "") + "".join(
            json.dumps(c.arguments) + c.name for c in message.tool_calls
        )
        usage = Usage(
            input_tokens=estimate_tokens(_wire(messages, tools)),
            output_tokens=estimate_tokens(out_text),
            cost_usd=Decimal("0"),
        )
        return LLMResponse(message=message, model=model, usage=usage, finish_reason="stop")


def _calls(*calls: tuple[str, dict[str, Any]]) -> Message:
    return Message(
        role=Role.ASSISTANT,
        tool_calls=tuple(
            ToolCall(id=f"call_{i}_{name}", name=name, arguments=args)
            for i, (name, args) in enumerate(calls)
        ),
    )


def _text(text: str) -> Message:
    return Message(role=Role.ASSISTANT, content=text)


def _program(code: str) -> Message:
    return _calls((EXECUTE_CODE, {"code": code}))


@dataclass(frozen=True)
class Scenario:
    name: str
    question: str
    classic: list[Message]  # tool-call rounds then the final answer
    code: str  # the program a model would write
    answer: str  # identical final text in both modes


_ACTIONS = [("corporate_actions", {"ticker": t}) for t in HOLDING_TICKERS]

SCENARIOS: list[Scenario] = [
    Scenario(
        name="pnl_summary",
        question="How is my portfolio doing, and what's my worst performer?",
        classic=[_calls(("compute_pnl", {"worst_first": True}))],
        code=(
            "pnl = tools.compute_pnl(worst_first=True)\n"
            "worst = pnl['positions'][0]\n"
            "print('total_pnl', pnl['total_unrealized_pnl'], pnl['total_unrealized_pnl_pct'])\n"
            "print('worst', worst['ticker'], worst['unrealized_pnl'], "
            "worst['unrealized_pnl_pct'])\n"
        ),
        answer="Your portfolio is up overall; HINDUNILVR is the worst performer.",
    ),
    Scenario(
        name="watchlist_quotes",
        question="What are the latest prices for everything on my watchlist?",
        classic=[
            _calls(("get_watchlist", {})),
            _calls(("get_quotes", {"tickers": WATCHLIST_TICKERS})),
        ],
        code=(
            "wl = tools.get_watchlist()\n"
            "quotes = tools.get_quotes(tickers=wl['tickers'])\n"
            "for t in wl['tickers']:\n"
            "    print(t, quotes[t]['price'])\n"
        ),
        answer="Here are the delayed prices for your 5 watchlist stocks.",
    ),
    Scenario(
        name="corporate_actions_fanout",
        question="Do any of my holdings have upcoming corporate actions?",
        classic=[_calls(("get_holdings", {})), _calls(*_ACTIONS)],
        code=(
            "for h in tools.get_holdings():\n"
            "    for a in tools.corporate_actions(ticker=h['ticker']):\n"
            "        print(h['ticker'], a['type'], a['date'])\n"
        ),
        answer="RELIANCE has an AGM and a dividend coming up; TCS has an ex-date.",
    ),
    Scenario(
        name="daily_briefing",
        question=(
            "Morning briefing: my P&L and worst performer, my watchlist prices, and any "
            "corporate actions on what I hold."
        ),
        classic=[
            _calls(("compute_pnl", {"worst_first": True}), ("get_watchlist", {})),
            _calls(("get_quotes", {"tickers": WATCHLIST_TICKERS}), *_ACTIONS),
        ],
        code=(
            "pnl = tools.compute_pnl(worst_first=True)\n"
            "worst = pnl['positions'][0]\n"
            "print('total_pnl', pnl['total_unrealized_pnl'], pnl['total_unrealized_pnl_pct'])\n"
            "print('worst', worst['ticker'], worst['unrealized_pnl_pct'])\n"
            "wl = tools.get_watchlist()\n"
            "quotes = tools.get_quotes(tickers=wl['tickers'])\n"
            "print('watchlist', {t: quotes[t]['price'] for t in wl['tickers']})\n"
            "for p in pnl['positions']:\n"
            "    for a in tools.corporate_actions(ticker=p['ticker']):\n"
            "        print('action', p['ticker'], a['type'], a['date'])\n"
        ),
        answer="Briefing: P&L up overall, HINDUNILVR weakest; RELIANCE and TCS have actions.",
    ),
]


async def build_registry() -> ToolRegistry:
    """Native tools + the market-data MCP server's `corporate_actions` (read scope)."""
    registry = build_default_registry()
    await register_mcp_server(
        registry, marketdata_mcp, scope=ToolScope.MARKET_READ, only={"corporate_actions"}
    )
    return registry


async def build_context() -> ToolContext:
    """Synthetic seed portfolio + watchlist (hard rule 10) over in-memory fakes."""
    portfolio = InMemoryPortfolioRepository()
    for ticker, qty, price, bought in _DEMO_HOLDINGS:
        await portfolio.add_holding(
            Holding(
                ticker=ticker,
                quantity=Decimal(qty),
                buy_price=Decimal(price),
                buy_date=bought,
            ),
            owner=OWNER,
        )
    watchlists = InMemoryWatchlistRepository()
    await watchlists.save_watchlist(_DEMO_WATCHLIST, owner=OWNER)
    return ToolContext(
        portfolio_repo=portfolio,
        watchlist_repo=watchlists,
        quote_provider=FakeQuoteProvider(),
        owner=OWNER,
    )


def conversation(question: str) -> list[Message]:
    system = PromptLibrary().load("chat_system").text
    return [Message.system(system), Message.user(question)]


async def run_mode(scenario: Scenario, mode: str) -> tuple[ChatResult, float]:
    """Run one scenario in one mode. Returns (result, measured wall seconds)."""
    registry = await build_registry()
    ctx = await build_context()
    if mode == "classic":
        llm = MeteredScriptedLLM([*scenario.classic, _text(scenario.answer)])
        engine: ChatEngine | CodeModeEngine = ChatEngine(
            llm, registry, model="scripted", allowed_scopes=CHAT_ALLOWED_SCOPES
        )
    else:
        llm = MeteredScriptedLLM([_program(scenario.code), _text(scenario.answer)])
        engine = CodeModeEngine(llm, registry, model="scripted", allowed_scopes=CHAT_ALLOWED_SCOPES)
    start = time.perf_counter()
    result = await engine.run(conversation(scenario.question), ctx)
    return result, time.perf_counter() - start


def tool_trace(result: ChatResult) -> list[tuple[str, str, str]]:
    """Order-insensitive (name, args, result) multiset, for the equivalence check."""
    return sorted(
        (i.name, json.dumps(i.arguments, sort_keys=True), i.result) for i in result.invocations
    )


@dataclass(frozen=True)
class ModeStats:
    llm_round_trips: int
    tool_calls: int
    input_tokens: int
    output_tokens: int
    total_tokens: int
    modelled_latency_s: float
    measured_local_s: float
    stopped_reason: str


def _stats(result: ChatResult, measured: float) -> ModeStats:
    latency = (
        result.llm_calls * LATENCY_OVERHEAD_S
        + result.input_tokens / PREFILL_TOK_PER_S
        + result.output_tokens / DECODE_TOK_PER_S
        + measured
    )
    return ModeStats(
        llm_round_trips=result.llm_calls,
        tool_calls=len(result.invocations),
        input_tokens=result.input_tokens,
        output_tokens=result.output_tokens,
        total_tokens=result.input_tokens + result.output_tokens,
        modelled_latency_s=round(latency, 2),
        measured_local_s=round(measured, 4),
        stopped_reason=result.stopped_reason,
    )


async def benchmark() -> dict[str, Any]:
    rows: list[dict[str, Any]] = []
    for scenario in SCENARIOS:
        classic, t_classic = await run_mode(scenario, "classic")
        code, t_code = await run_mode(scenario, "code_mode")
        c, m = _stats(classic, t_classic), _stats(code, t_code)
        rows.append(
            {
                "scenario": scenario.name,
                "question": scenario.question,
                "classic": asdict(c),
                "code_mode": asdict(m),
                # Same tools, same args, same deterministic results in both modes.
                "results_match": tool_trace(classic) == tool_trace(code),
                "token_saving_pct": round(100 * (1 - m.total_tokens / c.total_tokens), 1),
                "latency_saving_pct": round(
                    100 * (1 - m.modelled_latency_s / c.modelled_latency_s), 1
                ),
            }
        )
    return {
        "method": {
            "tokens": "ceil(chars/4) of the serialized request/response",
            "latency_model": {
                "per_call_overhead_s": LATENCY_OVERHEAD_S,
                "prefill_tok_per_s": PREFILL_TOK_PER_S,
                "decode_tok_per_s": DECODE_TOK_PER_S,
            },
            "classic_baseline": "best case: independent calls batched in parallel rounds",
        },
        "scenarios": rows,
    }


def _table(report: dict[str, Any]) -> str:
    head = (
        "| scenario | tool calls | LLM round trips (classic → code) | tokens (classic → code) "
        "| saved | modelled latency (classic → code) | results match |\n"
        "|---|---|---|---|---|---|---|"
    )
    lines = [head]
    for r in report["scenarios"]:
        c, m = r["classic"], r["code_mode"]
        lines.append(
            f"| {r['scenario']} | {c['tool_calls']} | {c['llm_round_trips']} → "
            f"{m['llm_round_trips']} | {c['total_tokens']:,} → {m['total_tokens']:,} | "
            f"{r['token_saving_pct']}% | {c['modelled_latency_s']}s → "
            f"{m['modelled_latency_s']}s | {'✅' if r['results_match'] else '❌'} |"
        )
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else "")
    parser.add_argument("--json", action="store_true", help="print JSON only")
    args = parser.parse_args()
    report = asyncio.run(benchmark())
    RESULTS_PATH.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", "utf-8")
    if args.json:
        print(json.dumps(report, indent=2, ensure_ascii=False))
    else:
        print(_table(report))
        print(f"\nWritten: {RESULTS_PATH.name}  (method + latency model inside)")
    if not all(r["results_match"] for r in report["scenarios"]):
        raise SystemExit("Code Mode diverged from the classic path's tool results")


if __name__ == "__main__":
    main()
