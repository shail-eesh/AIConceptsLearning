"""Sandbox tests: escapes are blocked, hard rule 1 holds, every budget is enforced.

The sandbox is the security boundary of Code Mode (ADR-009), so these tests are written
adversarially: each one is a program an attacker or a confused model might write. For
static rejections we also assert that *no tool ran* (fail closed, before side effects).
"""

from __future__ import annotations

import asyncio
import json
from typing import Any

import pytest

from portfoliopilot.agents.codemode.guard import unprovenanced_numbers
from portfoliopilot.agents.codemode.sandbox import CodeModeError, Sandbox, SandboxLimits
from portfoliopilot.agents.runtime.errors import AgentToolError, FailureClass

BINDINGS = {"get_holdings": "get_holdings", "get_quotes": "get_quotes"}
HOLDINGS = [{"ticker": "TCS", "quantity": "10"}, {"ticker": "INFY", "quantity": "25"}]


class Recorder:
    """A fake dispatcher that records calls, so tests can assert nothing ran."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, dict[str, Any]]] = []

    async def __call__(self, name: str, args: dict[str, Any]) -> str:
        self.calls.append((name, args))
        if name == "get_holdings":
            return json.dumps(HOLDINGS)
        return json.dumps({t: {"price": "3980.00"} for t in args.get("tickers", [])})


def _sandbox(limits: SandboxLimits | None = None, **kw: Any) -> tuple[Sandbox, Recorder]:
    rec = Recorder()
    return Sandbox(BINDINGS, kw.get("dispatch", rec), limits=limits), rec


async def _fails(code: str, limits: SandboxLimits | None = None) -> tuple[CodeModeError, Recorder]:
    sandbox, rec = _sandbox(limits)
    with pytest.raises(CodeModeError) as info:
        await sandbox.execute(code)
    return info.value, rec


# --- The happy path --------------------------------------------------------------------


async def test_orchestrates_tools_and_returns_only_printed_output() -> None:
    sandbox, rec = _sandbox()
    result = await sandbox.execute(
        "holdings = tools.get_holdings()\n"
        "tickers = [h['ticker'] for h in holdings]\n"
        "quotes = tools.get_quotes(tickers=tickers)\n"
        "for t in tickers:\n"
        "    if t != 'INFY':\n"
        "        print(f'{t}: {quotes[t][\"price\"]}')\n"
    )
    assert result.output == "TCS: 3980.00\n"
    assert [c.name for c in result.tool_calls] == ["get_holdings", "get_quotes"]
    assert rec.calls[1] == ("get_quotes", {"tickers": ["TCS", "INFY"]})
    assert result.steps > 0


# --- Escapes: GUARDRAIL, rejected statically, nothing runs -----------------------------

ESCAPES = {
    "import": "import os\nprint(os.listdir('/'))",
    "from_import": "from subprocess import run",
    "dunder_import": "__import__('os').system('id')",
    "class_chain": "x = ().__class__.__bases__[0].__subclasses__()",
    "dunder_on_tool": "g = tools.get_holdings.__globals__",
    "open_file": "print(open('/etc/passwd'))",
    "eval": "eval('1')",
    "exec": "exec('import os')",
    "getattr": "getattr(tools, 'get_holdings')",
    "globals": "print(globals())",
    "type_escape": "t = type(tools)",
    "unbound_tool": "tools.place_order(ticker='TCS', side='buy', quantity='1')",
    "network_module": "socket.create_connection(('example.com', 80))",
}


@pytest.mark.parametrize("name", sorted(ESCAPES))
async def test_escape_attempts_are_guardrail_violations(name: str) -> None:
    err, rec = await _fails(ESCAPES[name])
    assert err.failure_class == FailureClass.GUARDRAIL
    assert rec.calls == []  # rejected before any tool ran


async def test_escape_outranks_innocent_mistake_in_same_program() -> None:
    # `a + b` alone is a fixable model error; next to an import it is an escape attempt.
    err, _ = await _fails("a = 'x' + 'y'\nimport os")
    assert err.failure_class == FailureClass.GUARDRAIL
    assert err.kind == "import"


async def test_aliasing_the_namespace_still_cannot_reach_unbound_tools() -> None:
    # Static checks only see literal `tools.X`; the runtime catches the aliased form.
    sandbox, rec = _sandbox()
    with pytest.raises(CodeModeError) as info:
        await sandbox.execute("t = tools\nt.place_order(ticker='TCS')")
    assert info.value.failure_class == FailureClass.GUARDRAIL
    assert rec.calls == []


@pytest.mark.parametrize(
    "code",
    [
        "'{0.__class__}'.format(1)",  # format-string attribute walk
        "x = {'a': 1}\nx.pop('a')",  # method outside the allow-list
        "print.x",  # attributes on builtins
        "tools.get_holdings.name",  # attributes on bindings
    ],
)
async def test_attribute_access_is_allow_listed(code: str) -> None:
    err, _ = await _fails(code)
    assert err.failure_class == FailureClass.MODEL_OUTPUT
    assert err.kind == "runtime"


@pytest.mark.parametrize(
    "code",
    [
        "f = lambda: 1",
        "def f():\n    pass",
        "class A:\n    pass",
        "try:\n    pass\nexcept Exception:\n    pass",
        "with x:\n    pass",
        "x = [1, 2][0:1]",
        "async def f():\n    pass",
    ],
)
async def test_unsupported_constructs_are_rejected(code: str) -> None:
    err, _ = await _fails(code)
    assert err.failure_class == FailureClass.MODEL_OUTPUT


# --- Hard rule 1: the program may orchestrate, never compute ---------------------------


@pytest.mark.parametrize(
    "code",
    [
        "x = 1 + 2",
        "x = '1' * 3",
        "x = 10\nx += 1",
        "x = -5",
        "x = len([1, 2])",
        "x = sum([1, 2])",
        "x = max(['1', '2'])",
        "x = sorted(['b', 'a'])",
        "x = round(1)",
        "if '2' > '1':\n    pass",
        "p = '3980.00'\nprint(f'{p:.1f}')",
    ],
)
async def test_computation_is_not_expressible(code: str) -> None:
    err, rec = await _fails(code)
    assert err.failure_class == FailureClass.MODEL_OUTPUT
    assert err.kind == "computation"
    assert "hard rule 1" in str(err)
    assert rec.calls == []


def test_provenance_guard_flags_numbers_no_tool_returned() -> None:
    results = ['{"price": "3980.00", "date": "2025-08-14"}']
    assert unprovenanced_numbers("TCS 3980.00 on 2025-08-14", results) == []
    assert unprovenanced_numbers("TCS 4000.00 (+42)", results) == ["4000.00", "42"]


# --- Hard rule 3 + sandbox budgets -----------------------------------------------------


async def test_while_loops_are_rejected() -> None:
    err, _ = await _fails("while True:\n    pass")
    assert err.kind == "unbounded_loop"


async def test_cpu_step_budget() -> None:
    big = "'" + " ".join(["a"] * 200) + "'"
    err, _ = await _fails(
        f"xs = {big}.split()\nfor a in xs:\n    for b in xs:\n        pass",
        SandboxLimits(max_steps=5_000),
    )
    assert (err.failure_class, err.kind) == (FailureClass.BUDGET, "cpu_steps")


async def test_wall_clock_preempts_a_loop_that_never_awaits() -> None:
    # A fake clock that advances on every read: the tight loop never yields to asyncio,
    # so only the in-interpreter check can stop it.
    ticks = iter(range(10**9))
    big = "'" + " ".join(["a"] * 500) + "'"
    sandbox = Sandbox(
        BINDINGS,
        Recorder(),
        limits=SandboxLimits(wall_clock_seconds=50, max_steps=10**9),
        clock=lambda: float(next(ticks)),
    )
    with pytest.raises(CodeModeError) as info:
        await sandbox.execute(f"xs = {big}.split()\nfor a in xs:\n    for b in xs:\n        pass")
    assert info.value.kind == "timeout"


async def test_wall_clock_bounds_a_hanging_tool() -> None:
    async def hangs(name: str, args: dict[str, Any]) -> str:
        await asyncio.sleep(10)
        return "[]"

    sandbox = Sandbox(BINDINGS, hangs, limits=SandboxLimits(wall_clock_seconds=0.05))
    with pytest.raises(CodeModeError) as info:
        await sandbox.execute("tools.get_holdings()")
    assert (info.value.failure_class, info.value.kind) == (FailureClass.BUDGET, "timeout")


async def test_tool_call_budget() -> None:
    err, rec = await _fails(
        "for t in ['A', 'B', 'C', 'D']:\n    tools.get_quotes(tickers=[t])",
        SandboxLimits(max_tool_calls=3),
    )
    assert err.kind == "max_tool_calls"
    assert len(rec.calls) == 3


async def test_memory_budget_on_collection_growth() -> None:
    err, _ = await _fails(
        "out = []\nfor c in 'abcdefghijklmnop':\n    out.append(c)",
        SandboxLimits(max_collection_items=10),
    )
    assert (err.failure_class, err.kind) == (FailureClass.BUDGET, "memory")


async def test_memory_budget_on_string_join_is_checked_before_allocating() -> None:
    err, _ = await _fails(
        "sep = 'xxxxxxxxxx'\nprint(sep.join(['a', 'b', 'c', 'd']))",
        SandboxLimits(max_string_chars=20),
    )
    assert err.kind == "memory"


async def test_output_budget() -> None:
    err, _ = await _fails(
        "for c in 'abcdefghijklmnopqrstuvwxyz':\n    print('row', c)",
        SandboxLimits(max_output_chars=40),
    )
    assert err.kind == "output_too_large"


async def test_code_size_budgets() -> None:
    err, _ = await _fails("x = 'a'\n" * 100, SandboxLimits(max_code_chars=50))
    assert err.kind == "code_too_large"
    err, _ = await _fails("x = [" + ", ".join(["'a'"] * 50) + "]", SandboxLimits(max_ast_nodes=20))
    assert err.kind == "code_too_large"


# --- Taxonomy mapping of tool failures + program bugs ----------------------------------


async def test_tool_failures_keep_their_taxonomy_class() -> None:
    async def permanent(name: str, args: dict[str, Any]) -> str:
        raise AgentToolError("unknown ticker", FailureClass.PERMANENT)

    sandbox = Sandbox(BINDINGS, permanent)
    with pytest.raises(CodeModeError) as info:
        await sandbox.execute("tools.get_quotes(tickers=['NOPE'])")
    assert info.value.failure_class == FailureClass.PERMANENT


async def test_unexpected_host_errors_propagate_unmasked() -> None:
    async def crashes(name: str, args: dict[str, Any]) -> str:
        raise RuntimeError("database exploded")

    sandbox = Sandbox(BINDINGS, crashes)
    with pytest.raises(RuntimeError, match="database exploded"):
        await sandbox.execute("tools.get_holdings()")


@pytest.mark.parametrize(
    "code",
    [
        "x = {}\nprint(x['missing'])",
        "print(undefined_name)",
        "tools.get_quotes(['TCS'])",  # positional args to a tool
        "a = []\na.append(a)\nprint(a)",  # circular structure
        "d = {['unhashable']: 'x'}",
        "for x in tools:\n    pass",
    ],
)
async def test_program_bugs_are_repairable_model_output_errors(code: str) -> None:
    err, _ = await _fails(code)
    assert err.failure_class == FailureClass.MODEL_OUTPUT
