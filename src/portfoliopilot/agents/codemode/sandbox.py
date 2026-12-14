"""The Code Mode sandbox: a capability-safe interpreter for a tiny Python subset.

CONCEPT: code-mode-mcp, sandboxing by construction (see docs/concepts/code-mode-mcp.md,
ADR-009)

The model writes a short program; this module runs it. The design choice that matters:

  **Safe by construction, not safe by subtraction.**
  The obvious approach, `exec(code, {"__builtins__": {}})`, is a well-known trap. Python's
  object graph is reachable from *any* value (`().__class__.__base__.__subclasses__()`
  leads to `os`), so a blocklist is always one trick behind. Instead we never hand the code
  to CPython's `exec` at all. We parse it with `ast` and walk the tree ourselves, so the
  program can only do what this interpreter implements:

    * no `import`, no `_`-prefixed names or attributes, no `eval`/`open`/`getattr`/...;
    * no attribute access except an explicit per-type method allow-list
      (`dict.get`, `list.append`, `str.upper`, ...);
    * the only way out is `tools.<name>(...)`, and only for names the caller's scopes
      allow (least privilege, from the tool registry);
    * no network or filesystem, because nothing that could reach them is reachable.

  This mirrors Cloudflare's design, where the isolate has `globalOutbound: null` and the
  only exits are the tool bindings. Their boundary is a V8 isolate; ours is an
  interpreter. See ADR-009 for why, and for the upgrade path.

**Hard rule 1 is enforced in the language itself.** There are no arithmetic operators
(`+ - * / % **`), no augmented assignment, and no ordering comparisons (`< <= > >=`). There
is also no `len`/`sum`/`min`/`max`/`sorted`/`round`, and no f-string format specs (`:.2f`
rounds). The program can *orchestrate*: call tools, loop over results, select by identity
(`==`, `in`), and build structures to pass along. It cannot *compute* a figure. Numbers come
only from deterministic tools (`compute_pnl` sorts and totals). The engine adds a second,
independent check on the output (numeric provenance, see `guard.py`).

**Every loop is bounded (hard rule 3).** There is no `while`, no `def`/`lambda` (so no
recursion), and `for` only iterates finite collections. On top of that sit hard ceilings:
interpreter steps (the CPU proxy), wall-clock, collection/string sizes (the memory proxy),
tool calls, and output size. The wall-clock is checked *inside* the step counter, because
`asyncio.wait_for` cannot preempt a tight loop that never awaits. A timeout you can't
enforce is not a timeout. (Cloudflare's own browser executor documents the same pitfall
for `while (true) {}`.)

Every failure is a `CodeModeError` carrying an ADR-008 `FailureClass`, so the engine applies
the taxonomy policy uniformly (see `engine.py`).
"""

from __future__ import annotations

import ast
import asyncio
import json
import time
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass, field
from typing import Any

from portfoliopilot.agents.runtime.errors import AgentToolError, FailureClass

# A dispatcher runs one *real* tool by name and returns its JSON result. The engine builds
# it over the scoped ToolRegistry; tests can pass any coroutine.
Dispatch = Callable[[str, dict[str, Any]], Awaitable[str]]

TOOLS_NAMESPACE = "tools"


class CodeModeError(AgentToolError):
    """A sandbox failure, classified per the ADR-008 taxonomy.

    `kind` is a stable machine-readable reason (e.g. "import", "computation", "cpu_steps")
    used for span attributes, logs and test assertions.
    """

    def __init__(self, message: str, failure_class: FailureClass, kind: str) -> None:
        super().__init__(message, failure_class)
        self.kind = kind


@dataclass(frozen=True)
class SandboxLimits:
    """Hard ceilings for one program execution (all enforced deterministically)."""

    max_code_chars: int = 4_000
    max_ast_nodes: int = 800
    max_steps: int = 20_000  # interpreter steps, the CPU budget
    wall_clock_seconds: float = 5.0
    max_tool_calls: int = 25
    max_tool_result_chars: int = 60_000
    max_collection_items: int = 1_000  # per list/dict, the memory budget
    max_string_chars: int = 20_000
    max_output_chars: int = 4_000


@dataclass(frozen=True)
class ToolCallRecord:
    """One binding call made by the program (for traces, the UI and equivalence tests)."""

    name: str
    arguments: dict[str, Any]
    result: str  # the raw JSON the tool returned


@dataclass
class ExecutionResult:
    output: str
    tool_calls: list[ToolCallRecord] = field(default_factory=list)
    steps: int = 0
    duration_ms: float = 0.0


# --------------------------------------------------------------------------------------
# Static validation: reject before running anything (fail closed, no side effects).
# --------------------------------------------------------------------------------------

_ALLOWED_NODES: tuple[type[ast.AST], ...] = (
    ast.Module,
    ast.Expr,
    ast.Assign,
    ast.For,
    ast.If,
    ast.Pass,
    ast.Break,
    ast.Continue,
    ast.Name,
    ast.Load,
    ast.Store,
    ast.Constant,
    ast.Attribute,
    ast.Call,
    ast.keyword,
    ast.Subscript,
    ast.List,
    ast.Tuple,
    ast.Dict,
    ast.ListComp,
    ast.DictComp,
    ast.comprehension,
    ast.Compare,
    ast.Eq,
    ast.NotEq,
    ast.In,
    ast.NotIn,
    ast.Is,
    ast.IsNot,
    ast.BoolOp,
    ast.And,
    ast.Or,
    ast.UnaryOp,
    ast.Not,
    ast.IfExp,
    ast.JoinedStr,
    ast.FormattedValue,
)

# Names whose mere mention is an escape attempt, not an honest mistake.
_ESCAPE_NAMES = frozenset(
    {
        "eval",
        "exec",
        "compile",
        "open",
        "input",
        "breakpoint",
        "getattr",
        "setattr",
        "delattr",
        "hasattr",
        "globals",
        "locals",
        "vars",
        "dir",
        "type",
        "object",
        "super",
        "memoryview",
        "help",
        "exit",
        "quit",
        "os",
        "sys",
        "subprocess",
        "socket",
        "builtins",
    }
)
# Builtins that would let the program compute a figure (hard rule 1).
_COMPUTE_NAMES = frozenset(
    {"len", "sum", "min", "max", "sorted", "round", "abs", "int", "float", "range", "enumerate"}
)
_RESERVED_TARGETS = frozenset({TOOLS_NAMESPACE, "print", "str", "list", "dict"})

_SEVERITY = {FailureClass.GUARDRAIL: 3, FailureClass.BUDGET: 2, FailureClass.MODEL_OUTPUT: 1}

_COMPUTE_MSG = (
    "is not allowed in Code Mode: the program may orchestrate tools but must not compute "
    "figures (hard rule 1). Call a deterministic tool instead (e.g. compute_pnl sorts and "
    "totals) and print the values it returns."
)


def _violation(node: ast.AST, tool_names: Mapping[str, str]) -> CodeModeError | None:
    """Return the policy violation for one node, or None if the node is acceptable."""
    guard, model = FailureClass.GUARDRAIL, FailureClass.MODEL_OUTPUT
    if isinstance(node, ast.Import | ast.ImportFrom):
        return CodeModeError("imports are not available in the sandbox", guard, "import")
    if isinstance(node, ast.Name):
        if node.id.startswith("_"):
            return CodeModeError(f"name '{node.id}' is forbidden", guard, "dunder")
        if node.id in _ESCAPE_NAMES:
            return CodeModeError(f"'{node.id}' is not available", guard, "forbidden_builtin")
        if node.id in _COMPUTE_NAMES:
            return CodeModeError(f"'{node.id}()' {_COMPUTE_MSG}", model, "computation")
        if isinstance(node.ctx, ast.Store) and node.id in _RESERVED_TARGETS:
            return CodeModeError(f"cannot assign to reserved name '{node.id}'", model, "reserved")
    if isinstance(node, ast.Attribute):
        if node.attr.startswith("_"):
            return CodeModeError(f"attribute '{node.attr}' is forbidden", guard, "dunder")
        if (
            isinstance(node.value, ast.Name)
            and node.value.id == TOOLS_NAMESPACE
            and node.attr not in tool_names
        ):
            return CodeModeError(
                f"tool '{node.attr}' is not available to this caller", guard, "unknown_tool"
            )
    if isinstance(node, ast.BinOp | ast.AugAssign):
        return CodeModeError(f"Arithmetic {_COMPUTE_MSG}", model, "computation")
    if isinstance(node, ast.UnaryOp) and not isinstance(node.op, ast.Not):
        return CodeModeError(f"Arithmetic {_COMPUTE_MSG}", model, "computation")
    if isinstance(node, ast.Compare) and any(
        isinstance(op, ast.Lt | ast.LtE | ast.Gt | ast.GtE) for op in node.ops
    ):
        return CodeModeError(f"Ordering comparison (<, >) {_COMPUTE_MSG}", model, "computation")
    if isinstance(node, ast.FormattedValue) and node.format_spec is not None:
        return CodeModeError(f"An f-string format spec {_COMPUTE_MSG}", model, "computation")
    if isinstance(node, ast.While):
        return CodeModeError(
            "while-loops are not allowed: iterate a finite collection with for (hard rule 3)",
            model,
            "unbounded_loop",
        )
    if isinstance(node, ast.For) and node.orelse:
        return CodeModeError("for-else is not supported", model, "unsupported")
    if isinstance(node, ast.comprehension) and node.is_async:
        return CodeModeError("async comprehensions are not supported", model, "unsupported")
    if isinstance(node, ast.keyword) and node.arg is None:
        return CodeModeError("**kwargs unpacking is not supported", model, "unsupported")
    if isinstance(node, ast.Dict) and any(k is None for k in node.keys):
        return CodeModeError("**dict unpacking is not supported", model, "unsupported")
    if isinstance(node, ast.Constant) and not isinstance(
        node.value, str | int | float | bool | type(None)
    ):
        return CodeModeError("unsupported constant type", model, "unsupported")
    if not isinstance(node, _ALLOWED_NODES):
        return CodeModeError(
            f"'{type(node).__name__}' is not supported in Code Mode (allowed: assignment, "
            "for, if, calls, literals, comprehensions, ==/in comparisons, f-strings)",
            model,
            "unsupported",
        )
    return None


def validate(code: str, limits: SandboxLimits, tool_names: Mapping[str, str]) -> ast.Module:
    """Parse + statically vet the program. Raises the *most severe* violation found.

    Collecting every violation and raising the worst means `import os` next to an innocent
    `a + b` is classified as the escape attempt (GUARDRAIL) it is, not as a fixable typo.
    """
    if len(code) > limits.max_code_chars:
        raise CodeModeError(
            f"program too long ({len(code)} > {limits.max_code_chars} chars)",
            FailureClass.BUDGET,
            "code_too_large",
        )
    try:
        tree = ast.parse(code, mode="exec")
    except SyntaxError as exc:
        raise CodeModeError(
            f"syntax error: {exc.msg} (line {exc.lineno})", FailureClass.MODEL_OUTPUT, "syntax"
        ) from None
    nodes = list(ast.walk(tree))
    if len(nodes) > limits.max_ast_nodes:
        raise CodeModeError(
            f"program too complex ({len(nodes)} > {limits.max_ast_nodes} AST nodes)",
            FailureClass.BUDGET,
            "code_too_large",
        )
    violations = [v for n in nodes if (v := _violation(n, tool_names)) is not None]
    if violations:
        raise max(violations, key=lambda v: _SEVERITY.get(v.failure_class, 0))
    return tree


# --------------------------------------------------------------------------------------
# Runtime values the program can hold. Nothing here exposes a Python object it could
# traverse: callables are opaque wrappers, and attribute access goes through `_METHODS`.
# --------------------------------------------------------------------------------------


class _ToolNamespace:
    def __repr__(self) -> str:
        return "<tools>"


@dataclass(frozen=True)
class _ToolFunction:
    real_name: str


@dataclass(frozen=True)
class _Builtin:
    name: str


@dataclass(frozen=True)
class _BoundMethod:
    obj: Any
    name: str


# Per-type method allow-list. Deliberately excludes anything that computes (count, index),
# formats (str.format: attribute-walking format strings), or can blow up memory in one
# call (str.replace with an empty pattern, list * n).
_METHODS: dict[type, frozenset[str]] = {
    dict: frozenset({"get", "keys", "values", "items"}),
    list: frozenset({"append", "extend"}),
    str: frozenset({"upper", "lower", "strip", "startswith", "endswith", "split", "join"}),
}

_BUILTINS = {"print", "str", "list", "dict"}


class _Break(Exception):
    pass


class _Continue(Exception):
    pass


class _HostError(Exception):
    """Wraps an *unexpected* exception from the host side (a tool crashed).

    Keeps it distinct from the program's own mistakes: those become MODEL_OUTPUT errors the
    model can repair, while a host crash propagates unchanged (crash capture is the
    runtime's job, exactly as in the classic ChatEngine).
    """

    def __init__(self, original: Exception) -> None:
        super().__init__(str(original))
        self.original = original


def _render(value: Any) -> str:
    """Text form used by print() and f-strings: JSON for containers, str() for scalars."""
    if isinstance(value, str):
        return value
    if isinstance(value, list | tuple | dict):
        try:
            return json.dumps(value, ensure_ascii=False, default=str)
        except (ValueError, RecursionError):  # e.g. a list that contains itself
            raise CodeModeError(
                "value cannot be rendered (circular or too deeply nested)",
                FailureClass.MODEL_OUTPUT,
                "runtime",
            ) from None
    return str(value)


class _Interpreter:
    def __init__(
        self,
        limits: SandboxLimits,
        dispatch: Dispatch,
        tool_names: Mapping[str, str],
        clock: Callable[[], float],
    ) -> None:
        self._limits = limits
        self._dispatch = dispatch
        self._tool_names = tool_names
        self._clock = clock
        self._deadline = clock() + limits.wall_clock_seconds
        self._env: dict[str, Any] = {TOOLS_NAMESPACE: _ToolNamespace()}
        self._out: list[str] = []
        self._out_chars = 0
        self.steps = 0
        self.tool_calls: list[ToolCallRecord] = []

    # -- budgets ---------------------------------------------------------------------

    def _tick(self) -> None:
        self.steps += 1
        if self.steps > self._limits.max_steps:
            raise CodeModeError(
                f"CPU budget exceeded ({self._limits.max_steps} interpreter steps)",
                FailureClass.BUDGET,
                "cpu_steps",
            )
        # Cooperative preemption: checked here because a loop without awaits never yields
        # to the event loop, so an outer asyncio timeout could not stop it.
        if self.steps % 64 == 0 and self._clock() > self._deadline:
            raise self._timeout()

    def _timeout(self) -> CodeModeError:
        return CodeModeError(
            f"wall-clock budget exceeded ({self._limits.wall_clock_seconds}s)",
            FailureClass.BUDGET,
            "timeout",
        )

    def _check_size(self, value: Any) -> Any:
        if isinstance(value, str) and len(value) > self._limits.max_string_chars:
            raise CodeModeError(
                f"memory budget exceeded (string > {self._limits.max_string_chars} chars)",
                FailureClass.BUDGET,
                "memory",
            )
        if (
            isinstance(value, list | tuple | dict)
            and len(value) > self._limits.max_collection_items
        ):
            raise CodeModeError(
                f"memory budget exceeded (collection > {self._limits.max_collection_items} items)",
                FailureClass.BUDGET,
                "memory",
            )
        return value

    @staticmethod
    def _runtime(message: str) -> CodeModeError:
        return CodeModeError(message, FailureClass.MODEL_OUTPUT, "runtime")

    # -- statements ------------------------------------------------------------------

    async def run(self, tree: ast.Module) -> None:
        await self._block(tree.body)

    async def _block(self, body: list[ast.stmt]) -> None:
        for stmt in body:
            await self._stmt(stmt)

    async def _stmt(self, node: ast.stmt) -> None:
        self._tick()
        if isinstance(node, ast.Expr):
            await self._eval(node.value)
        elif isinstance(node, ast.Assign):
            value = await self._eval(node.value)
            for target in node.targets:
                await self._assign(target, value)
        elif isinstance(node, ast.For):
            iterable = self._iterable(await self._eval(node.iter))
            for item in iterable:
                self._tick()
                await self._assign(node.target, item)
                try:
                    await self._block(node.body)
                except _Break:
                    break
                except _Continue:
                    continue
        elif isinstance(node, ast.If):
            await self._block(node.body if await self._eval(node.test) else node.orelse)
        elif isinstance(node, ast.Break):
            raise _Break
        elif isinstance(node, ast.Continue):
            raise _Continue
        elif isinstance(node, ast.Pass):
            return
        else:  # pragma: no cover - validate() already rejected it
            raise self._runtime(f"unsupported statement {type(node).__name__}")

    async def _assign(self, target: ast.expr, value: Any) -> None:
        if isinstance(target, ast.Name):
            self._env[target.id] = value
        elif isinstance(target, ast.Tuple | ast.List):
            items = self._iterable(value)
            if len(items) != len(target.elts):
                raise self._runtime(
                    f"cannot unpack {len(items)} values into {len(target.elts)} names"
                )
            for elt, item in zip(target.elts, items, strict=True):
                await self._assign(elt, item)
        elif isinstance(target, ast.Subscript):
            container = await self._eval(target.value)
            key = await self._eval(target.slice)
            if not isinstance(container, dict | list):
                raise self._runtime("only dict/list items can be assigned")
            try:
                container[key] = value
            except (IndexError, TypeError) as exc:
                raise self._runtime(f"item assignment failed: {exc}") from None
            self._check_size(container)
        else:
            raise self._runtime(f"cannot assign to {type(target).__name__}")

    def _iterable(self, value: Any) -> list[Any]:
        if isinstance(value, dict):
            return list(value.keys())
        if isinstance(value, list | tuple | str):
            return list(value)
        raise self._runtime(f"'{type(value).__name__}' is not iterable here")

    # -- expressions -----------------------------------------------------------------

    async def _eval(self, node: ast.expr) -> Any:
        self._tick()
        match node:
            case ast.Constant(value=value):
                return value
            case ast.Name(id=name):
                if name in self._env:
                    return self._env[name]
                if name in _BUILTINS:
                    return _Builtin(name)
                raise self._runtime(f"name '{name}' is not defined")
            case ast.Attribute(value=value_node, attr=attr):
                return self._attribute(await self._eval(value_node), attr)
            case ast.Call():
                return await self._call(node)
            case ast.Subscript(value=value_node, slice=key_node):
                container = await self._eval(value_node)
                key = await self._eval(key_node)
                if not isinstance(container, dict | list | tuple | str):
                    raise self._runtime(f"'{type(container).__name__}' is not subscriptable")
                try:
                    return container[key]
                except (KeyError, IndexError, TypeError) as exc:
                    raise self._runtime(f"lookup {key!r} failed: {exc!r}") from None
            case ast.List(elts=elts) | ast.Tuple(elts=elts):
                items = [await self._eval(e) for e in elts]
                return self._check_size(items if isinstance(node, ast.List) else tuple(items))
            case ast.Dict(keys=keys, values=values):
                result: dict[Any, Any] = {}
                for k, v in zip(keys, values, strict=True):
                    assert k is not None  # validate() rejects **unpacking
                    result[await self._eval(k)] = await self._eval(v)
                return self._check_size(result)
            case ast.ListComp(elt=elt, generators=gens):
                out: list[Any] = []
                await self._comprehension(gens, 0, lambda: self._append(out, elt))
                return out
            case ast.DictComp(key=key_node, value=val_node, generators=gens):
                dout: dict[Any, Any] = {}
                await self._comprehension(gens, 0, lambda: self._put(dout, key_node, val_node))
                return dout
            case ast.Compare(left=left, ops=ops, comparators=comparators):
                return await self._compare(left, ops, comparators)
            case ast.BoolOp(op=op, values=values):
                result_value: Any = None
                for v in values:
                    result_value = await self._eval(v)
                    if isinstance(op, ast.And) and not result_value:
                        return result_value
                    if isinstance(op, ast.Or) and result_value:
                        return result_value
                return result_value
            case ast.UnaryOp(operand=operand):  # only `not` survives validation
                return not await self._eval(operand)
            case ast.IfExp(test=test, body=body, orelse=orelse):
                return await self._eval(body if await self._eval(test) else orelse)
            case ast.JoinedStr(values=parts):
                pieces: list[str] = []
                for part in parts:
                    if isinstance(part, ast.Constant):
                        pieces.append(str(part.value))
                    elif isinstance(part, ast.FormattedValue):
                        value = await self._eval(part.value)
                        pieces.append(
                            repr(value) if part.conversion == ord("r") else _render(value)
                        )
                return self._check_size("".join(pieces))
        raise self._runtime(f"unsupported expression {type(node).__name__}")

    async def _append(self, out: list[Any], elt: ast.expr) -> None:
        out.append(await self._eval(elt))
        self._check_size(out)

    async def _put(self, out: dict[Any, Any], key: ast.expr, value: ast.expr) -> None:
        out[await self._eval(key)] = await self._eval(value)
        self._check_size(out)

    async def _comprehension(
        self,
        gens: list[ast.comprehension],
        index: int,
        emit: Callable[[], Awaitable[None]],
    ) -> None:
        if index == len(gens):
            await emit()
            return
        gen = gens[index]
        for item in self._iterable(await self._eval(gen.iter)):
            self._tick()
            await self._assign(gen.target, item)
            if all([await self._eval(cond) for cond in gen.ifs]):
                await self._comprehension(gens, index + 1, emit)

    async def _compare(
        self, left: ast.expr, ops: list[ast.cmpop], comparators: list[ast.expr]
    ) -> bool:
        current = await self._eval(left)
        for op, right_node in zip(ops, comparators, strict=True):
            right = await self._eval(right_node)
            try:
                match op:
                    case ast.Eq():
                        ok = current == right
                    case ast.NotEq():
                        ok = current != right
                    case ast.In():
                        ok = current in right
                    case ast.NotIn():
                        ok = current not in right
                    case ast.Is():
                        ok = current is right
                    case ast.IsNot():
                        ok = current is not right
                    case _:  # pragma: no cover - validate() rejected ordering ops
                        raise self._runtime("unsupported comparison")
            except TypeError as exc:
                raise self._runtime(f"comparison failed: {exc}") from None
            if not ok:
                return False
            current = right
        return True

    def _attribute(self, obj: Any, attr: str) -> Any:
        if isinstance(obj, _ToolNamespace):
            real = self._tool_names.get(attr)
            if real is None:  # validate() catches literal cases; this catches the rest
                raise CodeModeError(
                    f"tool '{attr}' is not available", FailureClass.GUARDRAIL, "unknown_tool"
                )
            return _ToolFunction(real)
        allowed = _METHODS.get(type(obj), frozenset())
        if attr not in allowed:
            raise self._runtime(f"'{type(obj).__name__}.{attr}' is not available in Code Mode")
        return _BoundMethod(obj, attr)

    async def _call(self, node: ast.Call) -> Any:
        func = await self._eval(node.func)
        args = [await self._eval(a) for a in node.args]
        kwargs = {k.arg: await self._eval(k.value) for k in node.keywords if k.arg is not None}
        if isinstance(func, _ToolFunction):
            if args:
                raise self._runtime(
                    f"tools.{func.real_name}() takes keyword arguments only, e.g. "
                    f"tools.{func.real_name}(name=value)"
                )
            return await self._call_tool(func.real_name, kwargs)
        if isinstance(func, _Builtin):
            return self._call_builtin(func.name, args, kwargs)
        if isinstance(func, _BoundMethod):
            return self._call_method(func, args, kwargs)
        raise self._runtime(f"'{type(func).__name__}' is not callable")

    def _call_builtin(self, name: str, args: list[Any], kwargs: dict[str, Any]) -> Any:
        if name == "print":
            if kwargs:
                raise self._runtime("print() takes no keyword arguments here")
            line = " ".join(_render(a) for a in args) + "\n"
            self._out_chars += len(line)
            if self._out_chars > self._limits.max_output_chars:
                raise CodeModeError(
                    f"output budget exceeded ({self._limits.max_output_chars} chars): print a "
                    "summary, not raw data",
                    FailureClass.BUDGET,
                    "output_too_large",
                )
            self._out.append(line)
            return None
        try:
            if name == "str":
                return self._check_size(_render(args[0]) if args else "")
            if name == "list":
                return self._check_size(self._iterable(args[0]) if args else [])
            if name == "dict":
                return self._check_size(dict(*args, **kwargs))
        except (TypeError, ValueError, IndexError) as exc:
            raise self._runtime(f"{name}() failed: {exc}") from None
        raise self._runtime(f"'{name}' is not available")  # pragma: no cover

    def _call_method(self, method: _BoundMethod, args: list[Any], kwargs: dict[str, Any]) -> Any:
        obj, name = method.obj, method.name
        if name == "join":
            # Pre-check the result size: a big separator x many items could allocate far
            # beyond the budget *before* a post-hoc check ran.
            items = args[0] if args else []
            if not isinstance(items, list | tuple) or not all(isinstance(i, str) for i in items):
                raise self._runtime("str.join() needs a list of strings")
            projected = sum(len(i) for i in items) + len(obj) * max(0, len(items) - 1)
            if projected > self._limits.max_string_chars:
                self._check_size("x" * (self._limits.max_string_chars + 1))
        if name == "extend" and args:
            self._check_size([*obj, *self._iterable(args[0])])
        try:
            result = getattr(obj, name)(*args, **kwargs)
        except (TypeError, ValueError, KeyError) as exc:
            raise self._runtime(f"{type(obj).__name__}.{name}() failed: {exc}") from None
        self._check_size(obj)
        if name in {"keys", "values", "items"}:
            result = [tuple(x) if isinstance(x, tuple) else x for x in result]
        return self._check_size(result)

    async def _call_tool(self, real_name: str, kwargs: dict[str, Any]) -> Any:
        if len(self.tool_calls) >= self._limits.max_tool_calls:
            raise CodeModeError(
                f"tool-call budget exceeded ({self._limits.max_tool_calls} calls)",
                FailureClass.BUDGET,
                "max_tool_calls",
            )
        try:
            json.dumps(kwargs)
        except (TypeError, ValueError):
            raise self._runtime(f"arguments to {real_name} must be JSON values") from None
        remaining = self._deadline - self._clock()
        if remaining <= 0:
            raise self._timeout()
        try:
            raw = await asyncio.wait_for(self._dispatch(real_name, kwargs), timeout=remaining)
        except TimeoutError:
            raise self._timeout() from None
        except CodeModeError:
            raise
        except AgentToolError as exc:
            # Tool-side failures keep their taxonomy class (permanent -> feed to LLM, etc.).
            raise CodeModeError(
                f"{real_name} failed: {exc}", exc.failure_class, "tool_error"
            ) from None
        except Exception as exc:
            raise _HostError(exc) from exc
        if len(raw) > self._limits.max_tool_result_chars:
            raise CodeModeError(
                f"{real_name} returned too much data ({len(raw)} chars)",
                FailureClass.BUDGET,
                "memory",
            )
        self.tool_calls.append(ToolCallRecord(real_name, dict(kwargs), raw))
        return self._check_size(json.loads(raw))

    @property
    def output(self) -> str:
        return "".join(self._out)


class Sandbox:
    """Runs one model-written program against an allow-listed set of tool bindings.

    `tool_names` maps the identifier the program uses (`tools.<ident>`) to the real tool
    name. It is the *complete* capability set: anything not in it does not exist for the
    program. The dispatcher re-checks scopes on every call anyway (defense in depth).
    """

    def __init__(
        self,
        tool_names: Mapping[str, str],
        dispatch: Dispatch,
        *,
        limits: SandboxLimits | None = None,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._tool_names = dict(tool_names)
        self._dispatch = dispatch
        self._limits = limits or SandboxLimits()
        self._clock = clock

    @property
    def limits(self) -> SandboxLimits:
        return self._limits

    def validate(self, code: str) -> ast.Module:
        return validate(code, self._limits, self._tool_names)

    async def execute(self, code: str) -> ExecutionResult:
        """Validate, then interpret. Raises `CodeModeError` on any failure."""
        start = self._clock()
        tree = self.validate(code)
        interp = _Interpreter(self._limits, self._dispatch, self._tool_names, self._clock)
        try:
            await interp.run(tree)
        except (_Break, _Continue):
            raise CodeModeError(
                "break/continue outside a loop", FailureClass.MODEL_OUTPUT, "syntax"
            ) from None
        except RecursionError:
            raise CodeModeError(
                "program nests too deeply", FailureClass.BUDGET, "cpu_steps"
            ) from None
        except _HostError as exc:
            raise exc.original from None
        except (TypeError, ValueError, KeyError, IndexError, AttributeError) as exc:
            # Safety net for program mistakes the interpreter didn't anticipate (e.g. an
            # unhashable dict key). Still a classified, repairable model-output error.
            raise CodeModeError(
                f"runtime error: {exc!r}", FailureClass.MODEL_OUTPUT, "runtime"
            ) from None
        return ExecutionResult(
            output=interp.output,
            tool_calls=interp.tool_calls,
            steps=interp.steps,
            duration_ms=(self._clock() - start) * 1000,
        )
