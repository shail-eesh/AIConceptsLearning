# ADR-009: Code Mode for MCP: the model writes a program, a sandbox runs it

**Status:** Accepted (opt-in, behind `TOOL_EXECUTION_MODE=code_mode`) · 2026-12-13

**Refs:**
- Cloudflare, *"Code Mode: the better way to use MCP"* (https://blog.cloudflare.com/code-mode/).
- Cloudflare's implementation, `@cloudflare/codemode`, README in `github.com/cloudflare/agents` → `packages/codemode`.
- Anthropic Engineering, *"Code execution with MCP"* (Nov 4, 2025, https://www.anthropic.com/engineering/code-execution-with-mcp).

> **Source note.** The Cloudflare blog host wasn't reachable from the build sandbox. The
> Cloudflare design facts below are quoted from the `@cloudflare/codemode` package README
> (the shipped implementation, read 2026-12-13) and from Anthropic's post. Nothing below
> attributes a number or claim to the blog that wasn't verified in those sources.

## Context

Our chat path (F2) uses classic **function calling**. The model sees N tool schemas and
emits one structured call. We run it and append the result to the transcript. The model
reads everything and emits the next call. For a question with dependent steps ("quote
everything on my watchlist" = `get_watchlist` → `get_quotes`) that is one **LLM round
trip per dependent step**. Every intermediate result is also **re-sent on every later
round**.

Two sources name the same problem and the same fix:
- **Cloudflare** (`@cloudflare/codemode`): *"LLMs are better at writing code than calling
  tools — they've seen millions of lines of real-world code but only contrived
  tool-calling examples."* Code Mode *"generates TypeScript type definitions from your
  tools"* and runs the model's code *"in secure, isolated sandboxes"*. In their Workers
  executor, *"External `fetch()` and `connect()` are blocked by default — enforced at the
  Workers runtime level via `globalOutbound: null`. Sandboxed code can only interact with
  the host through namespaced tool calls."* Console output is captured and returned.
- **Anthropic** (*Code execution with MCP*) names two costs: *"Tool definitions overload
  the context window"* and *"Intermediate tool results consume additional tokens."* With
  code execution, *"the agent only sees what you explicitly log or return."* It also warns
  that code execution *"introduces its own complexity"* and *"requires a secure execution
  environment with appropriate sandboxing, resource limits, and monitoring."*

The tension for **this** project is hard rule 1: *the LLM never computes numbers.* A
sandbox that runs model-written code is, naively, a way for the model to compute numbers.

## Decision

Add a **Code Mode** execution path alongside classic tool calling, selected by a setting
(`tool_execution_mode: classic | code_mode`, default `classic`). The two paths share the
registry, the scopes, the arg validation, the prompts and the event vocabulary. Only
**orchestration** differs.

1. **One tool, typed API.** The model is offered exactly one tool, `execute_code`. Its
   description (versioned: `prompts/code_mode/v1.md`) embeds a **typed Python API
   generated from the tool schemas** (`agents/codemode/codegen.py`). That covers our
   registry tools (Pydantic args → JSON Schema) and MCP servers' tools (`list_tools()` →
   `inputSchema`/`outputSchema`). It is Cloudflare's TypeScript generation, retargeted to
   our sandbox language.
2. **MCP tools become scoped registry tools** (`agents/codemode/mcp_bridge.py`). The host
   assigns each bridged MCP tool a scope at registration, because an MCP server can't grant
   itself permissions (ADR-004). After that, MCP and native tools are indistinguishable,
   in both execution modes.
3. **The sandbox** (`agents/codemode/sandbox.py`) is an **interpreter for an allow-listed
   Python subset**, executed by walking the AST (see "Sandbox choice").
4. **The loop** (`agents/codemode/engine.py`) is the ADR-008 runtime: four budgets around
   the conversation, and the failure taxonomy applied to every sandbox outcome. Only the
   program's `print()` output returns to the model. Intermediate data stays in the
   sandbox.

## Reconciling Code Mode with hard rule 1 ("LLM never computes numbers")

**The line:** model-written code may **orchestrate**. It may call tools, pass one tool's
output into another, loop over results, select by identity (`==`, `in`), and build
structures. It may never **compute** a figure. P&L, totals, percentages, rankings and
thresholds come only from deterministic tools (`compute_pnl` totals *and* sorts).

**Enforced three ways, independently:**

| Layer | Mechanism | Catches |
|---|---|---|
| 1. The language | The interpreter has **no arithmetic** (`+ - * / % **`, `+=`, unary minus), **no ordering comparisons** (`< <= > >=`), no `len/sum/min/max/sorted/round/abs/int/float/range/enumerate`, and **no f-string format specs** (`:.2f` rounds). Rejected statically, before any tool runs (`kind="computation"`). | Any attempt to derive a number |
| 2. Numeric provenance | After execution, **every number in the printed output must appear in some tool result of that execution** (`agents/codemode/guard.py`). If not, the output is **withheld** and the model is asked to repair. | Literals, or a future interpreter bug that lets arithmetic through |
| 3. The answer | The final text is still written by the LLM from tool-sourced observations under the same `chat_system` prompt and guardrails as the classic path. | Same residual risk as classic, no more |

Why selection by `==`/`in` is allowed but `<`/`>` is not: matching a ticker is
**identity** (orchestration). "Positions down more than 5%" is a **numeric threshold**
(computation, ADR-008 §6), so it belongs in a tool. Honest limit: provenance is set
membership on digit strings, not dataflow, so a literal that coincidentally equals a tool
number passes. Layer 1 is the primary control. Layer 2 is the backstop.

## Sandbox choice and threat model

**Threat model.** The program is **untrusted input**. It's model output, and the model may
have read injected text (ADR-004). Assume it will try to: escape to the host (`import os`,
`().__class__.__bases__[0].__subclasses__()`, `open`, `eval`), exfiltrate over the
network, call tools beyond its scope, burn CPU/memory/time (`while True`, giant
comprehensions), flood the model's context with output, or compute figures (rule 1).

**Chosen: a capability-safe AST interpreter for a Python subset ("safe by
construction").** We never call CPython's `exec`. We `ast.parse` the program, **statically
validate** every node against an allow-list, then **interpret** the tree ourselves. The
program can only do what the interpreter implements:

- **No network, no filesystem, no imports.** Nothing that could reach them is reachable.
  This is the same property as Cloudflare's `globalOutbound: null`, reached by omission
  instead of by a runtime switch.
- **No reflection.** Any `_`-prefixed name or attribute is rejected. Attribute access goes
  only through a per-type method allow-list (`dict.get/keys/values/items`,
  `list.append/extend`, `str.upper/lower/strip/startswith/endswith/split/join`). There's no
  `str.format` (format strings can walk attributes) and no `str.replace` (unbounded
  allocation).
- **Allow-listed tool bindings only.** `tools.<name>` resolves only for names generated
  from the tools in the caller's scopes (`ToolRegistry.tools(allowed)`). Unknown names are
  rejected statically, or at runtime if aliased. **Defense in depth:** every binding call
  still goes through `ToolRegistry.invoke(..., allowed=...)`, which re-checks the scope and
  validates args. Chat scopes are read-only, so `place_order` is neither generated, bound,
  nor invokable.
- **Resource limits** (`SandboxLimits`, all deterministic): interpreter **steps** (the CPU
  budget, 20k), **wall-clock** (5 s, checked *inside* the step counter because
  `asyncio.wait_for` can't preempt a loop that never awaits, plus `wait_for` around each
  tool call for hung I/O), **memory** (≤1,000 items per collection, ≤20,000 chars per
  string, `str.join` size pre-checked), **tool calls** (≤25), **output** (≤4,000 chars),
  **code size** (≤4,000 chars, ≤800 AST nodes). There's no `while`, `def` or `lambda`, so
  no unbounded loops or recursion (hard rule 3).
- **Fail closed.** Static violations are raised *before* the first tool call. When a
  program has several violations, the **most severe** wins, so `import os` beside a typo
  is classified as the escape attempt it is.

**Rejected alternatives**

| Option | Why not (here) | When you would choose it |
|---|---|---|
| `exec()` with stripped `__builtins__` | Unsafe by subtraction. CPython's object graph is reachable from any literal, and blocklists lose. | Never, for untrusted code |
| RestrictedPython | Compiles to real bytecode with guarded hooks, which is a larger attack surface and a long CVE history. A new dependency for a weaker guarantee than an interpreter we fully control. | Plone/Zope-style trusted-ish user scripts |
| Subprocess + seccomp/rlimits (or nsjail/gVisor) | Real OS isolation, but Linux-specific, heavyweight per call, and the full language stays available, so hard rule 1 couldn't be enforced in the language. | Running *arbitrary* code (data-science agents) |
| V8 isolate (Cloudflare Worker Loader, Deno, QuickJS) | **Cloudflare's actual choice** and the best production boundary: millisecond isolates, `globalOutbound: null`, RPC bindings. But it adds a JS runtime to a Python monolith (ADR-001), and arithmetic would still need an AST pass. | **The upgrade path:** a hosted multi-tenant deployment. The `Sandbox` interface (code + bindings → output) is the seam. |
| Pyodide/WASM | Strong isolation, full Python, but a heavy runtime, and arithmetic is still allowed. | Client-side notebooks |
| MicroVM per run (Firecracker) | Strongest isolation, but seconds of cold start and ops cost far beyond a 20-line orchestration script. | Long-running autonomous coding agents |
| Don't do Code Mode at all | Measured: classic is fine for one-tool questions. It loses 35–42% more tokens on fan-out (see benchmark). | Stay classic for simple single-call domains |

**Accepted trade-off:** a restricted language means some honest programs get rejected
(e.g. `len(holdings)`). That surfaces as a **repairable** model-output error, and the
model re-plans within the bounded repair budget.

## Bounded execution under ADR-008 budgets

Two layers of bounds, both deterministic:
- **Outer loop (per user turn):** `BudgetTracker`: max iterations (6), max cost, wall-clock,
  and **stall detection keyed on the program text** (resubmitting identical code is no
  progress). On exhaustion: a partial answer with the reason (`max_iterations`,
  `max_cost`, `timeout`, `stalled`).
- **Inner sandbox (per program):** the `SandboxLimits` above. On exhaustion: stop with
  `sandbox_budget:<kind>`.

## Failure taxonomy (ADR-008 §3) applied to Code Mode

Every sandbox failure is a `CodeModeError(AgentToolError)` with a `FailureClass` and a
stable `kind`:

| Class | Code Mode examples | Policy in `CodeModeEngine` |
|---|---|---|
| Transient | tool raises a 429/timeout | retried with exponential backoff (max 3) inside the binding, invisible to the program |
| Permanent | tool says "ticker not found" | no retry; error fed back to the model as the `execute_code` observation |
| Model-output | syntax error, unsupported construct, **computation**, **provenance**, bad tool args, `KeyError` | fed back; **bounded repair (max 2)**, then `repair_exhausted` |
| Guardrail | import, dunder, `eval/open/getattr`, unknown/unscoped tool, registry permission refusal | **refuse, log a warning, no retry**: `guardrail:<kind>` |
| Budget | steps, timeout, memory, tool calls, output, code size | stop with a partial answer: `sandbox_budget:<kind>` |

Unexpected host exceptions (a tool crashing) are **not** masked as model errors. They
propagate unchanged, exactly as in the classic engine.

## Observability (ADR-005)

- `codemode.execute` span per program: `codemode.prompt` (`code_mode@v1`),
  `codemode.code.sha256` (truncated; the code itself is in the event stream, not span
  attributes), `codemode.code.chars`, `codemode.steps`, `codemode.tool_calls`,
  `codemode.output.chars`, `codemode.outcome`, and on failure `codemode.failure_class` +
  `codemode.failure_kind`.
- `codemode.tool_call` child span per binding call: `codemode.tool.name`,
  `codemode.tool.attempts`, `codemode.tool.failure_class`.
- LLM calls keep their existing `llm.complete` spans (tokens, cost, model), so one trace
  shows *LLM → program → tool calls → LLM*.
- The UI stream gains a `code` event (program + output). Each binding call still streams
  as a `tool` event, so the reasoning-trace panel keeps working.

## Measured result (offline benchmark)

`uv run python -m evals.codemode_benchmark` uses the real engines, registry, MCP server,
sandbox and P&L domain. The model's choices are scripted, and classic gets the **best
case** (independent calls batched in parallel rounds). Tokens are `ceil(chars/4)` of the
serialized requests, and latency is a declared model (400 ms/call + 5k tok/s prefill + 80
tok/s decode).

| Scenario | Tool calls | LLM round trips | Tokens (classic → code) | Saved |
|---|---|---|---|---|
| pnl_summary | 1 | 2 → 2 | 2,315 → 2,744 | **−18.5%** (Code Mode costs more) |
| watchlist_quotes | 2 | 3 → 2 | 2,954 → 2,698 | 8.7% |
| corporate_actions_fanout | 13 | 3 → 2 | 4,176 → 2,698 | 35.4% |
| daily_briefing | 15 | 3 → 2 | 5,113 → 2,977 | 41.8% |

In every scenario the tool calls, arguments and deterministic results are **identical**
in both modes (`results_match`, asserted in tests and CI).

## Consequences

(+) Fewer round trips and tokens wherever there are dependent steps or fan-out, and the
savings grow with intermediate data. One typed API across MCP servers and native tools.
Hard rule 1 is enforced *in the language*, which is a stronger guarantee than the classic
path's prompt instruction.
(−) Not free. For single-call questions Code Mode is slightly **more** expensive (a bigger
tool description, and the model writes code). A new security boundary to own and test (56
adversarial sandbox tests). A restricted language means occasional repair rounds. The
sandbox is single-tenant-grade. A hosted multi-tenant deployment should move execution
behind the same interface into a V8 isolate or microVM.

**Hence default `classic`.** Flip to `code_mode` per deployment once the eval gate shows the
target model writes valid programs reliably. The upgrade path after that is router-driven
selection (F6): fan-out questions → Code Mode, single lookups → classic.
