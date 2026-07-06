# Concept: Tool registry, schema-from-types & least-privilege scopes

## What it is
A registry of the tools (functions) the LLM may call, where each tool carries:
- a **JSON-Schema of its arguments derived from a Pydantic model** (one source for both
  validation and the schema shown to the model — no hand-written, drift-prone schemas);
- a **permission scope**, and the runtime enforces an **allowlist** so a caller (the chat
  route) can only ever invoke tools within its granted scopes — *least privilege*.

## Where implemented
- Registry + scopes + errors: `src/portfoliopilot/agents/tools/registry.py`
  (`ToolRegistry`, `ToolScope`, `ToolContext`, `Tool`, `ToolPermissionError`,
  `ToolArgsError`).
- The four F2 tools: `src/portfoliopilot/agents/tools/portfolio_tools.py`
  (`get_holdings`, `get_quotes`, `compute_pnl`, `get_watchlist`) + `CHAT_ALLOWED_SCOPES`.
- Tests: `tests/agents/test_tool_registry.py`.
- Grep marker: `# CONCEPT: tool-registry-scopes` / `tool schema design`.

## How it works here
Each tool defines a Pydantic args model; `Tool.to_spec()` calls `model_json_schema()` to
produce the function schema advertised to the model. `ToolRegistry.specs(allowed)` returns
schemas for **only** the tools whose scope is in the allowlist — the model is never even
told about tools it can't use. `invoke()` enforces the allowlist *again* at call time
(defense in depth: a model can hallucinate a tool name it was never shown), validates the
model-supplied arguments against the args model (raising `ToolArgsError` on bad input),
runs the handler, and returns a JSON string.

Handlers receive a `ToolContext` (repositories, quote provider, `owner`) injected by the
API layer — so a tool is decoupled from *how* its dependencies are built and is always
scoped to the current user. Crucially, every number a handler returns comes from the
deterministic domain (`compute_portfolio_pnl`, the repositories), never from the model.

The chat runtime is granted `CHAT_ALLOWED_SCOPES = {portfolio:read, market:read}` — so
`portfolio:write` / `admin` tools (a future mock-order tool, ingestion tools) are
*unreachable* from chat, by construction.

## Why this design
ADR-004 (least-privilege tool permissioning; the chat agent "literally cannot call
admin/ingestion tools") + ADR-008 §3 (model-output errors become a repairable observation,
not a crash). Deriving schema from types keeps the contract honest (the schema can't drift
from the validation), and enforcing scopes in the runtime means security doesn't depend on
the prompt behaving.

## Pros / Cons
- **Pros:** one source of truth for args (validate + schema); permissions enforced by code,
  not prompt; bad args are caught and repairable; handlers stay thin and testable with
  fakes; adding a tool is declarative.
- **Cons:** a little boilerplate per tool (args model + handler + registration); scope
  design needs thought up front; JSON-Schema from Pydantic is verbose (fine for models,
  occasionally needs trimming for token cost).

## Alternatives
- **Hand-written tool JSON schemas:** total control, but they drift from the actual
  validation and are error-prone. Rejected — schema-from-types removes the drift.
- **Decorator-based auto-registration (`@tool`):** ergonomic, popular in frameworks;
  we kept an explicit registry for clarity and easy scope wiring (could add a decorator
  later as sugar).
- **No scopes — expose all tools to every caller:** simplest, but violates least privilege;
  one prompt-injection or model slip could call a destructive tool. Rejected (ADR-004).
- **Framework tool abstractions (LangChain Tools, OpenAI Assistants):** bring their own
  registry/permission opinions; our thin version keeps the security model explicit and
  auditable — the interview-relevant part.

## Interview Q&A
- **Q:** How do you stop the chat agent from calling a dangerous tool? **A:** Every tool has
  a scope; the chat route holds a read-only allowlist. The registry filters what the model
  *sees* and re-checks scope on every `invoke()`, so even a hallucinated tool name is
  refused. Security is enforced by the runtime, not the prompt.
- **Q:** Where do tool argument schemas come from? **A:** From a Pydantic args model —
  `model_json_schema()` produces the schema shown to the model, and the same model validates
  the model's arguments. One source of truth, no drift.
- **Q:** What happens when the model sends bad arguments? **A:** Validation raises
  `ToolArgsError`; the chat loop feeds that back as an observation so the model can repair
  (bounded retries, ADR-008 §3) — it's a model-output error the LLM should reason about, not
  a runtime crash.
- **Q:** Do tools compute the numbers? **A:** No. Tools call the deterministic domain for
  every number; the model only picks which tool and which arguments (hard rule #1).
