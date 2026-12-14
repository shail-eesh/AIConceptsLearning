"""Tool registry with least-privilege scopes.

CONCEPT: tool schema design + least-privilege permissioning
(see docs/concepts/tool-registry-scopes.md)

Each `Tool` bundles: a name, a human description (the model reads it to decide when to
call), a **scope** (a permission string), a Pydantic **args model** (the single source of
both validation AND the JSON Schema advertised to the model), and an async **handler**
that calls the deterministic domain.

Two ADR ideas are enforced here:
  * **Least privilege (ADR-004):** every lookup/invoke is checked against an allowlist of
    scopes. The chat route is given only read scopes, so even if the model hallucinates a
    call to a write/admin tool, the registry refuses it — the permission is enforced by the
    runtime, not by hoping the prompt behaves.
  * **Model-output validation (ADR-008 §3):** arguments from the model are validated
    against the args model; invalid args raise `ToolArgsError`, which the chat loop feeds
    back to the model as an observation to repair (Step 8), rather than crashing.
"""

from __future__ import annotations

import json
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ValidationError

from portfoliopilot.domain.llm import ToolSpec
from portfoliopilot.domain.ports import (
    PortfolioRepository,
    QuoteProvider,
    WatchlistRepository,
)


class ToolScope(StrEnum):
    """Permission scopes. Tools declare one; callers hold an allowlist."""

    PORTFOLIO_READ = "portfolio:read"
    MARKET_READ = "market:read"
    PORTFOLIO_WRITE = "portfolio:write"  # reserved (e.g. mock order tool, Phase 4)
    ADMIN = "admin"  # reserved (ingestion/admin tools) — never in the chat allowlist


@dataclass(frozen=True)
class ToolContext:
    """Dependencies a tool handler may use — injected, not imported.

    Keeps handlers decoupled from *how* repositories/providers are obtained (DI in the
    API layer builds this per request), and carries the `owner` so every tool is scoped
    to the current user's data.
    """

    portfolio_repo: PortfolioRepository
    watchlist_repo: WatchlistRepository
    quote_provider: QuoteProvider
    owner: str


# A handler takes a validated args model + context and returns a JSON-serializable result.
Handler = Callable[[BaseModel, ToolContext], Awaitable[Any]]


@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    scope: ToolScope
    args_model: type[BaseModel]
    handler: Handler
    # Optional human-readable shape of the JSON the handler returns. The classic path
    # doesn't need it (the model sees each result anyway); Code Mode does — the model writes
    # code against the result *before* seeing it, so the generated API documents the shape
    # (see agents/codemode/codegen.py, ADR-009).
    returns: str = ""

    def to_spec(self) -> ToolSpec:
        """Advertise this tool to the LLM — schema derived from the args model."""
        return ToolSpec(
            name=self.name,
            description=self.description,
            parameters=self.args_model.model_json_schema(),
        )


class ToolError(Exception):
    """Base for tool errors (mapped to the ADR-008 failure taxonomy in Phase 3)."""


class ToolPermissionError(ToolError):
    """A tool was requested that the caller's scopes don't allow (guardrail class)."""


class ToolArgsError(ToolError):
    """The model supplied arguments that failed validation (model-output class)."""


class ToolRegistry:
    """Holds tools; enforces the scope allowlist on both discovery and invocation."""

    def __init__(self) -> None:
        self._tools: dict[str, Tool] = {}

    def register(self, tool: Tool) -> None:
        if tool.name in self._tools:
            raise ValueError(f"Tool already registered: {tool.name}")
        self._tools[tool.name] = tool

    def specs(self, allowed: set[ToolScope]) -> list[ToolSpec]:
        """Return specs for only the tools the caller is allowed to see.

        The model is never even *told* about tools outside its allowlist — the first line
        of least-privilege defense (don't advertise what can't be used).
        """
        return [t.to_spec() for t in self._tools.values() if t.scope in allowed]

    def tools(self, allowed: set[ToolScope]) -> list[Tool]:
        """Return the full `Tool` objects the caller may use (same filter as `specs`).

        Code Mode needs more than the wire spec — it generates a typed API (incl. the
        `returns` hint) and binds exactly these names into the sandbox (ADR-009).
        """
        return [t for t in self._tools.values() if t.scope in allowed]

    async def invoke(
        self,
        name: str,
        arguments: dict[str, Any],
        ctx: ToolContext,
        *,
        allowed: set[ToolScope],
    ) -> str:
        """Validate scope + args, run the handler, return a JSON string result."""
        tool = self._tools.get(name)
        # Defense in depth: enforce the allowlist at call time too, not just at discovery —
        # a model can hallucinate a tool name it was never shown.
        if tool is None or tool.scope not in allowed:
            raise ToolPermissionError(f"Tool '{name}' is not available to this caller.")
        try:
            validated = tool.args_model.model_validate(arguments)
        except ValidationError as exc:
            raise ToolArgsError(f"Invalid arguments for '{name}': {exc}") from exc

        result = await tool.handler(validated, ctx)
        # ensure_ascii=False keeps ₹/company names readable; default=str is a safety net
        # (domain dumps are already JSON-safe via model_dump(mode="json")).
        return json.dumps(result, ensure_ascii=False, default=str)
