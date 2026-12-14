"""CodeModeEngine tests: taxonomy policy, ADR-008 budgets, scopes, equivalence, spans.

The model is scripted (FakeLLMProvider), so every path is deterministic and offline. A
scripted model running out of responses raises, which doubles as the assertion that the
engine made *no more* LLM calls than the policy allows (e.g. no retry after a guardrail).
"""

from __future__ import annotations

import json
from decimal import Decimal
from typing import Any, cast

import pytest
from evals.codemode_benchmark import SCENARIOS, benchmark, build_registry, run_mode, tool_trace
from mcp_servers.marketdata_mcp.server import mcp as marketdata_mcp
from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider as SDKTracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from pydantic import BaseModel

from portfoliopilot.adapters.inmemory import (
    InMemoryPortfolioRepository,
    InMemoryWatchlistRepository,
)
from portfoliopilot.adapters.llm.fake import FakeLLMProvider
from portfoliopilot.adapters.observability.tracing import configure_tracing
from portfoliopilot.adapters.quotes.fake import FakeQuoteProvider
from portfoliopilot.agents.codemode.codegen import ApiFunction, generate_api, safe_identifier
from portfoliopilot.agents.codemode.engine import EXECUTE_CODE, CodeModeEngine
from portfoliopilot.agents.codemode.mcp_bridge import register_mcp_server
from portfoliopilot.agents.runtime.budgets import Budgets
from portfoliopilot.agents.runtime.errors import AgentToolError, FailureClass
from portfoliopilot.agents.tools.portfolio_tools import (
    CHAT_ALLOWED_SCOPES,
    NoArgs,
    build_default_registry,
)
from portfoliopilot.agents.tools.registry import (
    Tool,
    ToolArgsError,
    ToolContext,
    ToolRegistry,
    ToolScope,
)
from portfoliopilot.domain.llm import LLMResponse, Message, Role, ToolCall, Usage

CTX = ToolContext(
    portfolio_repo=InMemoryPortfolioRepository(),
    watchlist_repo=InMemoryWatchlistRepository(),
    quote_provider=FakeQuoteProvider(),
    owner="demo-user",
)
CONVO = [Message.system("sys"), Message.user("question")]


def program(code: str, call_id: str = "c1") -> LLMResponse:
    return LLMResponse(
        message=Message(
            role=Role.ASSISTANT,
            tool_calls=(ToolCall(id=call_id, name=EXECUTE_CODE, arguments={"code": code}),),
        ),
        model="fake/model",
        usage=Usage(input_tokens=100, output_tokens=20, cost_usd=Decimal("0.0001")),
    )


def answer(text: str = "done") -> LLMResponse:
    return LLMResponse(
        message=Message(role=Role.ASSISTANT, content=text),
        model="fake/model",
        usage=Usage(input_tokens=120, output_tokens=10),
    )


def engine(
    llm: FakeLLMProvider,
    registry: ToolRegistry | None = None,
    scopes: set[ToolScope] | None = None,
    **kw: Any,
) -> CodeModeEngine:
    return CodeModeEngine(
        llm,
        registry or build_default_registry(),
        model="fake/model",
        allowed_scopes=scopes or CHAT_ALLOWED_SCOPES,
        sleep=_no_sleep,
        **kw,
    )


async def _no_sleep(_seconds: float) -> None:
    return None


def _observations(llm: FakeLLMProvider, call_index: int) -> list[dict[str, Any]]:
    msgs = cast(list[Message], llm.calls[call_index]["messages"])
    return [json.loads(m.content or "{}") for m in msgs if m.role == Role.TOOL]


# --- The typed API (codegen) -----------------------------------------------------------


def test_only_one_tool_is_advertised_and_it_carries_the_typed_api() -> None:
    eng = engine(FakeLLMProvider([]))
    assert eng.tool_spec.name == EXECUTE_CODE
    for fn in ("get_holdings", "get_quotes", "compute_pnl", "get_watchlist"):
        assert f"def {fn}(" in eng.api
    assert "tickers: list[str]" in eng.api
    assert "worst_first: bool = True" in eng.api
    # Least privilege: the write tool is neither generated nor bound for the chat scopes.
    assert "place_order" not in eng.api
    assert "{{API}}" not in eng.tool_spec.description
    assert "def get_quotes(" in eng.tool_spec.description


def test_codegen_from_an_mcp_listing_and_hostile_names() -> None:
    fn = ApiFunction.from_mcp(
        "latest-headlines",
        "Headlines for tickers.",
        {
            "type": "object",
            "properties": {"tickers": {"type": "array", "items": {"type": "string"}}},
            "required": ["tickers"],
        },
        {"type": "object", "properties": {"result": {"type": "array", "items": {}}}},
    )
    api = generate_api([fn])
    assert "def latest_headlines(*, tickers: list[str]) -> Any:" in api
    assert "Returns: list[Any]" in api
    assert safe_identifier("__class__") == "class__"  # no leading underscore survives
    assert safe_identifier("for") == "for_"
    assert safe_identifier("9lives") == "t_9lives"


# --- MCP bridge ------------------------------------------------------------------------


async def test_mcp_tools_become_scoped_validated_registry_tools() -> None:
    registry = build_default_registry()
    names = await register_mcp_server(
        registry, marketdata_mcp, scope=ToolScope.MARKET_READ, only={"corporate_actions"}
    )
    assert names == ["corporate_actions"]
    out = json.loads(
        await registry.invoke(
            "corporate_actions", {"ticker": "RELIANCE"}, CTX, allowed=CHAT_ALLOWED_SCOPES
        )
    )
    assert {a["type"] for a in out} == {"agm", "dividend"}
    with pytest.raises(ToolArgsError):  # hallucinated parameter is rejected, not ignored
        await registry.invoke(
            "corporate_actions", {"ticker": "TCS", "x": 1}, CTX, allowed=CHAT_ALLOWED_SCOPES
        )


# --- Equivalence with the classic path -------------------------------------------------


@pytest.mark.parametrize("scenario", SCENARIOS, ids=lambda s: s.name)
async def test_code_mode_produces_the_same_tool_results_as_classic(scenario: Any) -> None:
    classic, _ = await run_mode(scenario, "classic")
    code, _ = await run_mode(scenario, "code_mode")
    assert classic.stopped_reason == code.stopped_reason == "completed"
    assert tool_trace(classic) == tool_trace(code)  # same calls, args, deterministic data
    assert classic.final_text == code.final_text
    assert code.llm_calls == 2
    assert code.llm_calls <= classic.llm_calls


async def test_benchmark_shows_savings_grow_with_fan_out() -> None:
    rows = {r["scenario"]: r for r in (await benchmark())["scenarios"]}
    assert all(r["results_match"] for r in rows.values())
    # Honest trade-off: one tool call = no round trip saved (and a bigger tool description).
    assert rows["pnl_summary"]["classic"]["llm_round_trips"] == 2
    assert rows["pnl_summary"]["code_mode"]["llm_round_trips"] == 2
    for name in ("watchlist_quotes", "corporate_actions_fanout", "daily_briefing"):
        assert rows[name]["code_mode"]["llm_round_trips"] < rows[name]["classic"]["llm_round_trips"]
        assert rows[name]["token_saving_pct"] > 0


async def test_only_printed_output_reaches_the_model() -> None:
    registry = await build_registry()
    llm = FakeLLMProvider([program("h = tools.get_holdings()\nprint('ok')"), answer()])
    result = await engine(llm, registry).run(CONVO, CTX)
    assert result.stopped_reason == "completed"
    assert _observations(llm, 1) == [{"output": "ok\n"}]  # not the holdings JSON


# --- Taxonomy policy in the loop (ADR-008 §3) ------------------------------------------


async def test_guardrail_violation_refuses_without_retrying() -> None:
    llm = FakeLLMProvider([program("import os")])  # a second LLM call would raise
    result = await engine(llm).run(CONVO, CTX)
    assert result.stopped_reason == "guardrail:import"
    assert "outside the sandbox policy" in result.final_text
    assert result.llm_calls == 1


async def test_model_output_errors_get_bounded_repair_then_succeed() -> None:
    llm = FakeLLMProvider(
        [
            program("x = 1 + 1"),  # computation -> repair 1
            program("print(tools.get_holdings())", "c2"),
            answer("fixed"),
        ]
    )
    result = await engine(llm).run(CONVO, CTX)
    assert result.final_text == "fixed"
    obs = _observations(llm, 1)[0]
    assert obs["class"] == "model_output" and obs["kind"] == "computation"


async def test_repair_loop_is_bounded() -> None:
    llm = FakeLLMProvider(
        [program("x = 1 + 1", f"c{i}") for i in range(3)]  # never fixes it
    )
    result = await engine(llm).run(CONVO, CTX)
    assert result.stopped_reason == "repair_exhausted"
    assert result.llm_calls == 3  # initial + max 2 repairs


async def test_provenance_violation_is_withheld_and_repaired() -> None:
    llm = FakeLLMProvider(
        [
            program("h = tools.get_holdings()\nprint('you hold 42 stocks')"),
            program("print(tools.get_holdings())", "c2"),
            answer(),
        ]
    )
    result = await engine(llm).run(CONVO, CTX)
    obs = _observations(llm, 1)[0]
    assert obs["kind"] == "provenance" and "42" in obs["error"]
    assert "output" not in obs  # the unprovenanced output never reached the model
    assert result.stopped_reason == "completed"


def _registry_with(handler: Any, name: str = "flaky") -> ToolRegistry:
    registry = build_default_registry()
    registry.register(
        Tool(
            name=name,
            description="test tool",
            scope=ToolScope.MARKET_READ,
            args_model=NoArgs,
            handler=handler,
        )
    )
    return registry


async def test_transient_tool_errors_are_retried_with_backoff() -> None:
    attempts = {"n": 0}

    async def flaky(_args: BaseModel, _ctx: ToolContext) -> Any:
        attempts["n"] += 1
        if attempts["n"] < 3:
            raise AgentToolError("429", FailureClass.TRANSIENT)
        return {"ok": True}

    llm = FakeLLMProvider([program("print(tools.flaky())"), answer()])
    result = await engine(llm, _registry_with(flaky)).run(CONVO, CTX)
    assert attempts["n"] == 3
    assert result.stopped_reason == "completed"


async def test_permanent_tool_errors_are_fed_back_as_observations() -> None:
    async def broken(_args: BaseModel, _ctx: ToolContext) -> Any:
        raise AgentToolError("ticker not found", FailureClass.PERMANENT)

    llm = FakeLLMProvider([program("tools.flaky()"), answer("that ticker doesn't exist")])
    result = await engine(llm, _registry_with(broken)).run(CONVO, CTX)
    assert _observations(llm, 1)[0]["class"] == "permanent"
    assert result.final_text == "that ticker doesn't exist"


async def test_sandbox_budget_stops_with_partial_answer() -> None:
    from portfoliopilot.agents.codemode.sandbox import SandboxLimits

    llm = FakeLLMProvider([program("for t in 'abcdef':\n    tools.get_holdings()")])
    result = await engine(llm, limits=SandboxLimits(max_tool_calls=2)).run(CONVO, CTX)
    assert result.stopped_reason == "sandbox_budget:max_tool_calls"


# --- Outer ADR-008 budgets -------------------------------------------------------------


async def test_iteration_budget() -> None:
    llm = FakeLLMProvider([program(f"print('{i}')", f"c{i}") for i in range(5)])
    # Distinct programs that never answer: the iteration budget ends the run.
    result = await engine(llm, budgets=Budgets(max_iterations=2, stall_window=9)).run(CONVO, CTX)
    assert result.stopped_reason == "max_iterations"
    assert result.llm_calls == 2


async def test_stall_detection_on_resubmitted_program() -> None:
    same = "print(tools.get_holdings())"
    llm = FakeLLMProvider([program(same, f"c{i}") for i in range(5)])
    result = await engine(llm, budgets=Budgets(max_iterations=10, stall_window=3)).run(CONVO, CTX)
    assert result.stopped_reason == "stalled"
    assert result.llm_calls == 3


async def test_cost_budget() -> None:
    llm = FakeLLMProvider([program(f"print('{i}')", f"c{i}") for i in range(5)])
    budgets = Budgets(max_iterations=10, max_cost_usd=Decimal("0.0002"), stall_window=9)
    result = await engine(llm, budgets=budgets).run(CONVO, CTX)
    assert result.stopped_reason == "max_cost"


# --- Least privilege: two independent layers -------------------------------------------


async def test_tools_outside_scope_are_not_even_bound() -> None:
    llm = FakeLLMProvider([program("tools.get_quotes(tickers=['TCS'])")])
    result = await engine(llm, scopes={ToolScope.PORTFOLIO_READ}).run(CONVO, CTX)
    assert result.stopped_reason == "guardrail:unknown_tool"


async def test_registry_still_refuses_if_a_binding_leaks() -> None:
    # Simulate a bug that binds the write tool: the registry's own scope check holds.
    llm = FakeLLMProvider([program("tools.place_order(ticker='TCS', side='buy', quantity='1')")])
    eng = engine(llm)
    eng._bindings["place_order"] = "place_order"
    result = await eng.run(CONVO, CTX)
    assert result.stopped_reason == "guardrail:tool_error"


# --- Observability (ADR-005) -----------------------------------------------------------


async def test_execution_and_tool_calls_emit_spans() -> None:
    configure_tracing()
    provider = cast(SDKTracerProvider, trace.get_tracer_provider())
    exporter = InMemorySpanExporter()
    provider.add_span_processor(SimpleSpanProcessor(exporter))

    llm = FakeLLMProvider([program("print(tools.get_holdings())"), answer()])
    await engine(llm).run(CONVO, CTX)

    spans = {s.name: s for s in exporter.get_finished_spans()}
    execute = spans["codemode.execute"]
    assert execute.attributes is not None
    assert execute.attributes["codemode.outcome"] == "ok"
    assert execute.attributes["codemode.tool_calls"] == 1
    assert execute.attributes["codemode.prompt"] == "code_mode@v1"
    tool_span = spans["codemode.tool_call"]
    assert tool_span.attributes is not None
    assert tool_span.attributes["codemode.tool.name"] == "get_holdings"
    assert tool_span.parent is not None
    assert tool_span.parent.span_id == execute.context.span_id  # nested under the program


# --- Wiring: the setting selects the engine --------------------------------------------


def test_setting_selects_code_mode_engine(monkeypatch: pytest.MonkeyPatch) -> None:
    from portfoliopilot.api import dependencies
    from portfoliopilot.config import Settings

    llm = FakeLLMProvider([])
    registry = build_default_registry()
    monkeypatch.setattr(
        dependencies, "get_settings", lambda: Settings(tool_execution_mode="code_mode")
    )
    assert isinstance(dependencies.get_chat_engine(llm, registry), CodeModeEngine)
    monkeypatch.setattr(dependencies, "get_settings", lambda: Settings())
    assert not isinstance(dependencies.get_chat_engine(llm, registry), CodeModeEngine)
