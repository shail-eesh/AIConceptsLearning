"""The one true agentic loop (F6) — multi-step research on the ADR-008 runtime.

CONCEPT: planning agent + full ADR-008 machinery
(see docs/concepts/router-orchestrator.md, agent-runtime-adr008.md)

Unlike the news-watcher (a workflow), the research query's path genuinely varies, so this is a
real LLM-directed loop — and it runs the FULL runtime: a state machine, four budgets, the
tool-failure taxonomy (transient→retry, permanent/model-output→feed back to the LLM), stall
detection, and context compaction. It's the deliberate "I can build a true agent AND know when
not to" showcase. On any budget exhaustion it returns a partial answer with an explanation.

Tools are executed via an injected `execute_tool` callback (which raises `AgentToolError` with
a taxonomy class on failure) so the loop's error handling is testable independent of the real
registry — that's how the trajectory evals script "news API down" / "ambiguous ticker".
"""

from __future__ import annotations

import asyncio
import json
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass, field
from decimal import Decimal

from portfoliopilot.agents.prompts import PromptLibrary
from portfoliopilot.agents.runtime.budgets import Budgets, BudgetStatus, BudgetTracker
from portfoliopilot.agents.runtime.errors import AgentToolError, FailureClass, policy_for
from portfoliopilot.agents.runtime.machine import AgentRun, RunState
from portfoliopilot.domain.llm import LLMProvider, Message, Role, ToolSpec

ExecuteTool = Callable[[str, dict[str, object]], Awaitable[str]]
Sleeper = Callable[[float], Awaitable[None]]

_prompt_library = PromptLibrary()
_PARTIAL = (
    "I couldn't fully complete this within my budget. Here's what I gathered — try narrowing "
    "the question."
)
# Compact history once the transcript exceeds this many messages (ADR-008 §5).
_COMPACT_AT = 24


@dataclass
class ResearchResult:
    final_text: str
    trajectory: list[str] = field(default_factory=list)  # tool names in call order
    stopped_reason: str = "completed"
    cost_usd: Decimal = Decimal("0")
    run: AgentRun | None = None


class ResearchAgent:
    def __init__(
        self,
        llm: LLMProvider,
        execute_tool: ExecuteTool,
        tools: Sequence[ToolSpec],
        *,
        model: str,
        budgets: Budgets | None = None,
        sleep: Sleeper = asyncio.sleep,
    ) -> None:
        self._llm = llm
        self._execute = execute_tool
        self._tools = list(tools)
        self._model = model
        self._budgets = budgets or Budgets()
        self._sleep = sleep

    async def run(self, run_id: str, query: str) -> ResearchResult:
        run = AgentRun(run_id=run_id)
        tracker = BudgetTracker(self._budgets)
        tracker.start()
        system = _prompt_library.load("research_agent")
        convo: list[Message] = [Message(role=Role.SYSTEM, content=system.text), Message.user(query)]
        trajectory: list[str] = []

        while True:
            status = tracker.check()
            if status != BudgetStatus.OK:
                run.transition_to(RunState.DONE, status.value)
                return ResearchResult(_PARTIAL, trajectory, status.value, tracker.cost_usd, run)

            if run.state == RunState.OBSERVING:
                run.transition_to(RunState.PLANNING, "re-plan")
            response = await self._llm.complete(
                convo, model=self._model, tools=self._tools, max_tokens=600
            )
            assistant = response.message
            convo.append(assistant)

            # Signature for stall detection: the tool+args being requested (or "final").
            if assistant.tool_calls:
                first = assistant.tool_calls[0]
                signature = f"{first.name}:{json.dumps(first.arguments, sort_keys=True)}"
            else:
                signature = "final"
            tracker.record_step(cost_usd=response.usage.cost_usd, signature=signature)

            if not assistant.tool_calls:
                run.transition_to(RunState.DONE, "goal met")
                return ResearchResult(
                    assistant.content or "", trajectory, "completed", tracker.cost_usd, run
                )

            run.transition_to(RunState.ACTING, "act")
            for call in assistant.tool_calls:
                observation = await self._run_tool(call.name, call.arguments)
                trajectory.append(call.name)
                convo.append(
                    Message(
                        role=Role.TOOL, content=observation, tool_call_id=call.id, name=call.name
                    )
                )
            run.transition_to(RunState.OBSERVING, "observe")
            convo = self._maybe_compact(convo)

    async def _run_tool(self, name: str, arguments: dict[str, object]) -> str:
        """Execute a tool, applying the ADR-008 failure taxonomy. Returns an observation."""
        transient = policy_for(FailureClass.TRANSIENT)
        for attempt in range(transient.max_attempts + 1):
            try:
                return await self._execute(name, arguments)
            except AgentToolError as exc:
                if exc.failure_class == FailureClass.TRANSIENT and attempt < transient.max_attempts:
                    await self._sleep(transient.backoff(attempt))  # retry w/ backoff
                    continue
                # Permanent / model-output / exhausted-transient / guardrail: feed the error
                # back to the LLM as an observation so it can re-plan (ADR-008 §3).
                return json.dumps({"error": str(exc), "class": exc.failure_class.value})
        return json.dumps({"error": "tool failed after retries", "tool": name})

    @staticmethod
    def _maybe_compact(convo: list[Message]) -> list[Message]:
        """Summarize/trim old observations once the transcript grows (ADR-008 §5).

        Keeps the system prompt + the original user turn + the most recent messages; older
        tool observations are dropped (their conclusions are already reflected in later turns).
        A production version would summarize; here we truncate and pin the critical anchors.
        """
        if len(convo) <= _COMPACT_AT:
            return convo
        system, user = convo[0], convo[1]
        recent = convo[-(_COMPACT_AT - 2) :]
        return [system, user, *recent]
