"""Code Mode engine: the model writes one program instead of many tool calls.

CONCEPT: code-mode-mcp (see docs/concepts/code-mode-mcp.md, ADR-009)

The classic `ChatEngine` advertises N tools and does one LLM round trip per dependent step:
`get_watchlist` -> observe -> `get_quotes` -> observe -> answer. Every observation is
appended to the transcript and re-sent on every later round.

Code Mode advertises exactly ONE tool, `execute_code`, whose description is the typed API
generated from the tool schemas (`codegen.py`). The model writes a program that makes all
the dependent calls. The sandbox runs it (`sandbox.py`), and only what the program
`print()`s goes back to the model. Typical shape: two LLM round trips (write the program,
then answer), whatever the number of tool calls.

What stays exactly the same as the classic path, by design:
  * the tools: same `ToolRegistry`, same scopes (least privilege), same arg validation;
  * hard rule 1: numbers come from deterministic tools only. The sandbox can't do
    arithmetic, and the provenance guard (`guard.py`) re-checks the output;
  * ADR-008: the outer loop runs under `BudgetTracker` (iterations, cost, wall-clock,
    stall). The sandbox adds per-program CPU/memory/time/tool-call/output ceilings, and
    every failure is classified (transient -> retried here, model-output -> bounded repair,
    permanent -> fed back as an observation, guardrail -> refuse + log, budget -> stop
    with a partial answer);
  * the event vocabulary (`tool` / `final`), so the SSE UI works unchanged. Each binding
    call inside the program is streamed as a `tool` event, plus one `code` event per
    program.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
from collections.abc import AsyncIterator, Awaitable, Callable
from decimal import Decimal
from typing import Any

from portfoliopilot.adapters.observability.tracing import get_tracer
from portfoliopilot.agents.chat.engine import (
    ChatEvent,
    ChatResult,
    collect_result,
    usage_fields,
)
from portfoliopilot.agents.codemode.codegen import (
    functions_for,
    generate_api,
    safe_identifier,
)
from portfoliopilot.agents.codemode.guard import unprovenanced_numbers
from portfoliopilot.agents.codemode.sandbox import (
    CodeModeError,
    ExecutionResult,
    Sandbox,
    SandboxLimits,
)
from portfoliopilot.agents.prompts import PromptLibrary
from portfoliopilot.agents.runtime.budgets import Budgets, BudgetStatus, BudgetTracker
from portfoliopilot.agents.runtime.errors import AgentToolError, FailureClass, policy_for
from portfoliopilot.agents.tools.registry import (
    ToolArgsError,
    ToolContext,
    ToolPermissionError,
    ToolRegistry,
    ToolScope,
)
from portfoliopilot.domain.llm import LLMProvider, Message, Role, ToolSpec

logger = logging.getLogger(__name__)

EXECUTE_CODE = "execute_code"

_PARTIAL = (
    "I couldn't fully complete this within my budget. Here's what I gathered so far. Try "
    "narrowing the question."
)
_REFUSAL = (
    "I can't run that: the generated program tried to do something outside the sandbox "
    "policy, and the attempt has been logged. Please rephrase the question."
)


class CodeModeEngine:
    """Runs one user turn in Code Mode. Same interface as `ChatEngine` (`TurnEngine`)."""

    def __init__(
        self,
        llm: LLMProvider,
        registry: ToolRegistry,
        *,
        model: str,
        allowed_scopes: set[ToolScope],
        budgets: Budgets | None = None,
        limits: SandboxLimits | None = None,
        prompts: PromptLibrary | None = None,
        max_tokens: int = 1024,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> None:
        self._llm = llm
        self._registry = registry
        self._model = model
        self._allowed = allowed_scopes
        # ADR-008 §2: same four budgets as the research agent. A Code Mode turn needs ~2
        # rounds, so 6 iterations leaves room for the bounded repairs below.
        self._budgets = budgets or Budgets(max_iterations=6)
        self._limits = limits or SandboxLimits()
        self._max_tokens = max_tokens
        self._sleep = sleep
        # ADR-008 §3: model-output errors get a bounded repair loop (max 2).
        self._max_repairs = policy_for(FailureClass.MODEL_OUTPUT).max_attempts

        # Least privilege: only tools in the caller's scopes are generated AND bound.
        tools = registry.tools(allowed_scopes)
        self._bindings = {safe_identifier(t.name): t.name for t in tools}
        self._api = generate_api(functions_for(tools))
        template = (prompts or PromptLibrary()).load("code_mode")
        self._prompt_ref = template.ref
        self._spec = ToolSpec(
            name=EXECUTE_CODE,
            description=template.text.replace("{{API}}", self._api.rstrip()),
            parameters={
                "type": "object",
                "properties": {
                    "code": {
                        "type": "string",
                        "description": "The program to run (restricted Python subset).",
                    }
                },
                "required": ["code"],
            },
        )

    @property
    def model(self) -> str:
        return self._model

    @property
    def api(self) -> str:
        """The generated typed API (for docs, evals and tests)."""
        return self._api

    @property
    def tool_spec(self) -> ToolSpec:
        """The single tool advertised to the model."""
        return self._spec

    def _sandbox(self, ctx: ToolContext) -> Sandbox:
        async def dispatch(name: str, arguments: dict[str, Any]) -> str:
            return await self._dispatch(name, arguments, ctx)

        return Sandbox(self._bindings, dispatch, limits=self._limits)

    async def _dispatch(self, name: str, arguments: dict[str, Any], ctx: ToolContext) -> str:
        """One binding call: registry invoke + taxonomy mapping + transient retry + span.

        The registry re-checks the scope allow-list on every call (defense in depth: the
        sandbox only *binds* allowed names, and the registry still refuses anything else).
        """
        transient = policy_for(FailureClass.TRANSIENT)
        with get_tracer().start_as_current_span("codemode.tool_call") as span:
            span.set_attribute("codemode.tool.name", name)
            for attempt in range(transient.max_attempts + 1):
                try:
                    result = await self._registry.invoke(
                        name, arguments, ctx, allowed=self._allowed
                    )
                    span.set_attribute("codemode.tool.attempts", attempt + 1)
                    return result
                except ToolArgsError as exc:
                    span.set_attribute("codemode.tool.failure_class", "model_output")
                    raise AgentToolError(str(exc), FailureClass.MODEL_OUTPUT) from exc
                except ToolPermissionError as exc:
                    span.set_attribute("codemode.tool.failure_class", "guardrail")
                    raise AgentToolError(str(exc), FailureClass.GUARDRAIL) from exc
                except AgentToolError as exc:
                    retry = exc.failure_class == FailureClass.TRANSIENT
                    if retry and attempt < transient.max_attempts:
                        await self._sleep(transient.backoff(attempt))
                        continue
                    span.set_attribute("codemode.tool.failure_class", exc.failure_class.value)
                    raise
        raise AssertionError("unreachable")  # pragma: no cover

    async def _execute(self, code: str, ctx: ToolContext) -> ExecutionResult:
        """Run one program inside a `codemode.execute` span, then apply the provenance guard."""
        with get_tracer().start_as_current_span("codemode.execute") as span:
            span.set_attribute("codemode.prompt", self._prompt_ref)
            span.set_attribute("codemode.code.chars", len(code))
            span.set_attribute(
                "codemode.code.sha256", hashlib.sha256(code.encode()).hexdigest()[:16]
            )
            try:
                result = await self._sandbox(ctx).execute(code)
                bad = unprovenanced_numbers(result.output, (c.result for c in result.tool_calls))
                if bad:
                    raise CodeModeError(
                        "the program printed numbers that no tool returned "
                        f"({', '.join(bad[:5])}). Print tool values exactly and don't print "
                        "numeric literals (hard rule 1).",
                        FailureClass.MODEL_OUTPUT,
                        "provenance",
                    )
            except CodeModeError as exc:
                span.set_attribute("codemode.outcome", "error")
                span.set_attribute("codemode.failure_class", exc.failure_class.value)
                span.set_attribute("codemode.failure_kind", exc.kind)
                raise
            span.set_attribute("codemode.outcome", "ok")
            span.set_attribute("codemode.steps", result.steps)
            span.set_attribute("codemode.tool_calls", len(result.tool_calls))
            span.set_attribute("codemode.output.chars", len(result.output))
            return result

    async def run_events(
        self, messages: list[Message], ctx: ToolContext
    ) -> AsyncIterator[ChatEvent]:
        convo = list(messages)
        tracker = BudgetTracker(self._budgets)
        tracker.start()
        cost = Decimal("0")
        calls = in_tok = out_tok = repairs = 0

        def final(text: str, reason: str) -> ChatEvent:
            return ChatEvent(
                "final",
                {
                    "text": text,
                    "stopped_reason": reason,
                    "cost_usd": str(cost),
                    **usage_fields(calls, in_tok, out_tok),
                },
            )

        while (status := tracker.check()) == BudgetStatus.OK:
            response = await self._llm.complete(
                convo, model=self._model, tools=[self._spec], max_tokens=self._max_tokens
            )
            cost += response.usage.cost_usd
            calls += 1
            in_tok += response.usage.input_tokens
            out_tok += response.usage.output_tokens
            assistant = response.message
            convo.append(assistant)

            if not assistant.tool_calls:
                tracker.record_step(cost_usd=response.usage.cost_usd, signature="final")
                yield final(assistant.content or "", "completed")
                return

            # Stall signature = the program text: resubmitting the same code is no progress.
            first = assistant.tool_calls[0]
            tracker.record_step(
                cost_usd=response.usage.cost_usd,
                signature=json.dumps(first.arguments, sort_keys=True),
            )
            for call in assistant.tool_calls:
                observation, stop = await self._handle_call(call.name, call.arguments, ctx)
                for event in observation.events:
                    yield event
                if stop is not None:
                    yield final(*stop)
                    return
                if observation.repairable:
                    repairs += 1
                    if repairs > self._max_repairs:
                        yield final(_PARTIAL, "repair_exhausted")
                        return
                convo.append(
                    Message(
                        role=Role.TOOL,
                        content=observation.content,
                        tool_call_id=call.id,
                        name=call.name,
                    )
                )

        yield final(_PARTIAL, status.value)

    async def _handle_call(
        self, name: str, arguments: dict[str, Any], ctx: ToolContext
    ) -> tuple[_Observation, tuple[str, str] | None]:
        """Execute one `execute_code` call. Returns (observation, stop) where `stop` is
        `(final_text, reason)` when the taxonomy says the run must end now."""
        code = arguments.get("code")
        if name != EXECUTE_CODE or not isinstance(code, str):
            msg = f"Only '{EXECUTE_CODE}' with a string 'code' argument is available."
            return _Observation.error(msg, FailureClass.MODEL_OUTPUT, "", repairable=True), None

        try:
            result = await self._execute(code, ctx)
        except CodeModeError as exc:
            obs = _Observation.error(
                str(exc),
                exc.failure_class,
                code,
                kind=exc.kind,
                repairable=exc.failure_class == FailureClass.MODEL_OUTPUT,
            )
            if exc.failure_class == FailureClass.GUARDRAIL:
                # ADR-008 §3: refuse gracefully, log, no retry.
                logger.warning(
                    "codemode guardrail violation",
                    extra={"kind": exc.kind, "detail": str(exc)},
                )
                return obs, (_REFUSAL, f"guardrail:{exc.kind}")
            if exc.failure_class == FailureClass.BUDGET:
                return obs, (_PARTIAL, f"sandbox_budget:{exc.kind}")
            # MODEL_OUTPUT (bounded repair) and PERMANENT / exhausted TRANSIENT: feed the
            # error back to the model as an observation so it can re-plan.
            return obs, None

        events = [
            ChatEvent(
                "tool",
                {
                    "name": c.name,
                    "arguments": c.arguments,
                    "result": c.result,
                    "error": None,
                    "via": EXECUTE_CODE,
                },
            )
            for c in result.tool_calls
        ]
        events.append(
            ChatEvent(
                "code",
                {
                    "code": code,
                    "output": result.output,
                    "steps": result.steps,
                    "tool_calls": len(result.tool_calls),
                    "error": None,
                },
            )
        )
        # Only the printed output goes back to the model. Intermediate tool results stay
        # in the sandbox: that's the token saving.
        content = json.dumps({"output": result.output}, ensure_ascii=False)
        return _Observation(content, events, repairable=False), None

    async def run(self, messages: list[Message], ctx: ToolContext) -> ChatResult:
        result = ChatResult(final_text="")
        async for event in self.run_events(messages, ctx):
            collect_result(result, event)
        return result


class _Observation:
    """What one `execute_code` call produced: the tool message + events to stream."""

    def __init__(self, content: str, events: list[ChatEvent], *, repairable: bool) -> None:
        self.content = content
        self.events = events
        self.repairable = repairable

    @classmethod
    def error(
        cls,
        message: str,
        failure_class: FailureClass,
        code: str,
        *,
        kind: str = "invalid_call",
        repairable: bool,
    ) -> _Observation:
        payload = {"error": message, "class": failure_class.value, "kind": kind}
        event = ChatEvent(
            "code",
            {"code": code, "output": "", "steps": 0, "tool_calls": 0, "error": payload},
        )
        return cls(json.dumps(payload, ensure_ascii=False), [event], repairable=repairable)
