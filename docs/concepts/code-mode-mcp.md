# Concept: Code Mode for MCP

## What it is
**Classic tool calling** is a ping-pong. The model asks for one tool, the host runs it and
pastes the result into the conversation, and the model reads *everything so far* and asks
for the next one. Three dependent steps cost three LLM round trips. Every intermediate
result rides along in every later request.

**Code Mode** (Cloudflare's name, from `@cloudflare/codemode`; Anthropic describes the same
pattern as *code execution with MCP*) turns that inside out. The model is shown a **typed
API** generated from the tool schemas and writes **one small program** that makes all the
calls. A **sandbox** runs it, and only what the program prints goes back to the model.
Cloudflare's rationale: *"LLMs are better at writing code than calling tools — they've seen
millions of lines of real-world code but only contrived tool-calling examples."*

It's the same move as replacing N chatty RPCs with one batched call, except the "batch"
is a program the model writes.

## Where implemented
- `src/portfoliopilot/agents/codemode/codegen.py:154`: `generate_api`. Tool JSON Schemas (registry + MCP) → typed Python stub.
- `src/portfoliopilot/agents/codemode/sandbox.py:262`: `validate`. The static allow-list pass (fail closed).
- `src/portfoliopilot/agents/codemode/sandbox.py:390`: `_tick`. CPU steps + cooperative wall-clock preemption.
- `src/portfoliopilot/agents/codemode/guard.py:36`: `unprovenanced_numbers`. The hard-rule-1 backstop.
- `src/portfoliopilot/agents/codemode/mcp_bridge.py:92`: `register_mcp_server`. MCP tools → scoped registry tools.
- `src/portfoliopilot/agents/codemode/engine.py:84`: `CodeModeEngine`. The ADR-008-bounded loop and taxonomy policy.
- `src/portfoliopilot/config.py:92`: `tool_execution_mode` (`classic` | `code_mode`).
- `prompts/code_mode/v1.md`: the versioned `execute_code` description (`{{API}}` placeholder).
- `evals/codemode_benchmark.py`: classic vs Code Mode, offline.
- Tests: `tests/agents/test_codemode_sandbox.py` (escapes, rule 1, budgets), `tests/agents/test_codemode_engine.py` (taxonomy, equivalence, spans).
- Grep marker: `# CONCEPT: code-mode-mcp`.

## How it works here
1. **Generate the API.** `CodeModeEngine` asks the registry for the tools in the caller's
   scopes (`registry.tools(allowed)`). `generate_api` renders them as a Python class stub
   with keyword-only typed parameters, docstrings and a `Returns:` shape. MCP tools are
   first bridged into the registry with a host-assigned scope (`register_mcp_server`), so
   they show up in the same API.
2. **Advertise one tool.** The model sees only `execute_code(code: str)`. Its description
   is `prompts/code_mode/v1.md` with the API pasted in.
3. **Model writes a program**, e.g.:
   ```python
   wl = tools.get_watchlist()
   quotes = tools.get_quotes(tickers=wl["tickers"])
   for t in wl["tickers"]:
       print(t, quotes[t]["price"])
   ```
4. **Validate statically** (`validate`). Every AST node is checked against an allow-list:
   no imports, no `_` names, no `eval/open/getattr`, no arithmetic, no `<`/`>`, no `while`,
   only bound `tools.X`. Violations are raised *before any tool runs*, the most severe
   first.
5. **Interpret.** We walk the AST ourselves (no `exec`). Each `tools.X(...)` becomes a
   dispatch through `ToolRegistry.invoke(..., allowed=scopes)`, which re-checks scope and
   validates args, with transient retries and a `codemode.tool_call` span. Every step ticks
   the CPU/time budget, and every value is size-checked (the memory budget).
6. **Provenance check.** The numbers in the printed output must be a subset of the numbers
   in this run's tool results, or the output is withheld.
7. **Observe and answer.** Only `{"output": ...}` returns to the model, which writes the
   final answer. Typically that's **two LLM calls total**, however many tools ran.

## Why this design
- **ADR-009** is the decision, the sandbox choice and the threat model.
- **Hard rule 1** (*LLM never computes numbers*) is the hard constraint. We resolve it by
  splitting **orchestration** (allowed: call, pass, loop, select by `==`/`in`) from
  **computation** (forbidden in the language: arithmetic, ordering, aggregation,
  rounding). Numbers can only come from deterministic tools. The guard re-checks the
  output.
- **Hard rule 3** (bounded loops): there's no `while`, `def` or `lambda`. `for` walks
  finite collections. There are step, time, memory, tool-call and output ceilings, and the
  outer `BudgetTracker` (iterations, cost, wall-clock, stall keyed on the program text).
- **Hard rule 4** (taxonomy): each sandbox failure carries a `FailureClass`. The engine
  retries transient errors, repairs model-output errors (max 2), feeds permanent errors
  back, refuses guardrail violations, and stops on budget.
- **ADR-004** least privilege: only scoped tools are *generated*, only those are *bound*,
  and the registry still *refuses* everything else. That's three layers.
- **Hard rule 7** (prompts versioned) and **rule 8** (OTel spans) hold unchanged.

## Pros / Cons
- **Pros:** fewer round trips wherever steps depend on each other. Intermediate data stays
  out of the context window (−35% to −42% tokens on our fan-out scenarios). One typed API
  across MCP servers and native tools. Rule 1 is enforced by an interpreter instead of a
  prompt.
- **Cons:** for a single tool call it's **slightly worse** (−18.5% in our benchmark):
  the API text is a bigger tool description, and writing code costs output tokens. You own
  a security boundary now. The restricted language rejects some honest programs (`len`),
  which costs a repair round. Our sandbox is single-tenant-grade. Multi-tenant hosting
  should move to a real isolate.

## Alternatives
- **Classic function calling.** Simplest, and best for one-shot lookups. Keep it as the
  default, which we do.
- **`exec()` with stripped builtins.** Never: CPython's object graph is reachable from any
  literal (`().__class__.__bases__...`).
- **RestrictedPython.** A guarded real-bytecode approach, with a bigger surface than an
  interpreter we fully control.
- **Subprocess + seccomp, gVisor, Firecracker.** Real OS isolation for *arbitrary* code
  (data-science agents). Overkill for 20-line orchestration, and it can't express
  "no arithmetic".
- **V8 isolate (Cloudflare Worker Loader, Deno, QuickJS).** Cloudflare's actual choice,
  with `globalOutbound: null` and RPC bindings. This is **the upgrade path** behind our
  `Sandbox` seam for a hosted, multi-tenant deployment.
- **Parallel tool calls in classic mode.** This already batches *independent* calls (our
  benchmark gives classic that best case). It can't remove round trips between *dependent*
  steps, or keep bulky results out of context.

## Interview Q&A
- **Q:** If the model writes code, isn't it computing numbers, violating your own rule?
  **A:** No. The language it writes in has no arithmetic, no ordering comparisons, and no
  aggregation builtins. It can call tools and move their outputs around, but any figure has
  to come from a deterministic tool like `compute_pnl`. A provenance check also withholds
  printed numbers no tool returned. The rule is enforced by the interpreter, not by a
  prompt.
- **Q:** Why not just `exec` the code in a restricted namespace?
  **A:** Because Python sandboxes built by subtraction always leak.
  `().__class__.__base__.__subclasses__()` reaches `os` from an empty tuple. We parse the
  AST and interpret an allow-listed subset, so the program can only do what we implemented.
  Nothing that could open a file or socket is reachable.
- **Q:** How do you stop `while True: pass`?
  **A:** `while` doesn't exist in the language, and neither do `def` or `lambda`. Even so,
  there's a step budget, and the wall-clock is checked *inside* the step counter, because
  an asyncio timeout can't preempt a loop that never awaits. Cloudflare documents the same
  limitation for their browser executor.
- **Q:** Did Code Mode actually help?
  **A:** We measured it offline with the real engines and an MCP server, and gave classic
  its best case (parallel batching). On a one-tool question it was 18.5% *worse*. On fan-out
  it was 35–42% fewer tokens and 3 → 2 round trips, with identical tool results. So it's
  opt-in, and the next step is letting the router pick per question.
- **Q:** What about MCP specifically?
  **A:** MCP tools are listed (`list_tools`), turned into typed functions, and bridged into
  the registry with a **host-assigned scope**, because a server can't grant itself
  permissions. From then on, MCP tools go through the same allow-list, validation and
  taxonomy as native ones.
