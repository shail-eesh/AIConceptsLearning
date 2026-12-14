"""Bridge MCP server tools into the scoped `ToolRegistry` (and so into Code Mode).

CONCEPT: code-mode-mcp + mcp-servers (ADR-009, ADR-004)

Code Mode's headline use is *MCP*: an agent connected to several MCP servers gets one
typed API over all of them. Cloudflare's `McpConnector` does this by calling `listTools()`
and dispatching through `callTool()`. We do the same against the MCP Python SDK's
`FastMCP` server object, with one important addition: **every bridged tool gets a scope**.
An MCP server can't grant itself permissions. The host decides, at registration, which
scope its tools need (least privilege, ADR-004). After that, MCP tools are ordinary registry
tools. The same allow-list, the same arg validation and the same taxonomy apply, in both
the classic and the Code Mode paths.

`server` is any object with FastMCP's `list_tools()` / `call_tool()` coroutines (in-process).
A remote MCP server would sit behind a `ClientSession` with the same two calls. That swap
is isolated to this module.
"""

from __future__ import annotations

import json
from collections.abc import Collection
from typing import Any, Protocol

from pydantic import BaseModel, ConfigDict, Field, create_model

from portfoliopilot.agents.codemode.codegen import ApiFunction
from portfoliopilot.agents.tools.registry import Tool, ToolContext, ToolRegistry, ToolScope

_JSON_TYPES: dict[str, type] = {
    "string": str,
    "integer": int,
    "number": float,
    "boolean": bool,
    "array": list,
    "object": dict,
}


class MCPToolLike(Protocol):
    name: str
    description: str | None
    inputSchema: dict[str, Any]  # MCP wire field name (camelCase)
    outputSchema: dict[str, Any] | None


class MCPServerLike(Protocol):
    async def list_tools(self) -> Any: ...

    async def call_tool(self, name: str, arguments: dict[str, Any]) -> Any: ...


def _args_model(tool: MCPToolLike) -> type[BaseModel]:
    """Build a Pydantic args model from the MCP tool's input JSON Schema.

    Keeps the registry's invariant that *every* tool validates its arguments before the
    handler runs. Covers the flat schemas our servers use. Extra args are forbidden, so a
    hallucinated parameter is a validation error, not silently ignored.
    """
    schema = tool.inputSchema or {}
    required = set(schema.get("required", []))
    fields: dict[str, Any] = {}
    for arg, prop in schema.get("properties", {}).items():
        py_type: Any = _JSON_TYPES.get(str(prop.get("type")), Any)
        if arg in required:
            fields[arg] = (py_type, Field(description=prop.get("description")))
        else:
            fields[arg] = (py_type | None, Field(default=prop.get("default")))
    return create_model(
        f"MCP_{tool.name}_Args",
        __config__=ConfigDict(extra="forbid"),
        **fields,
    )


def unwrap_tool_result(result: Any) -> Any:
    """Normalize FastMCP's `call_tool` result to plain JSON data.

    FastMCP returns `(content_blocks, structured)`. Structured output for a non-object
    return is wrapped as `{"result": ...}`. Fall back to parsing text content.
    """
    if isinstance(result, tuple) and len(result) == 2:
        structured = result[1]
        if isinstance(structured, dict):
            return structured["result"] if set(structured) == {"result"} else structured
        result = result[0]
    texts = [getattr(block, "text", None) for block in result]
    parsed = [json.loads(t) for t in texts if isinstance(t, str)]
    return parsed[0] if len(parsed) == 1 else parsed


async def register_mcp_server(
    registry: ToolRegistry,
    server: MCPServerLike,
    *,
    scope: ToolScope,
    only: Collection[str] | None = None,
) -> list[str]:
    """Register (a subset of) an MCP server's tools into `registry` under `scope`.

    Returns the registered names. `only` narrows what is imported. Exposing fewer tools
    is least privilege *and* a smaller typed API for the model to read.
    """
    registered: list[str] = []
    for mcp_tool in await server.list_tools():
        if only is not None and mcp_tool.name not in only:
            continue
        name = mcp_tool.name

        async def handler(args: BaseModel, _ctx: ToolContext, _name: str = name) -> Any:
            return unwrap_tool_result(
                await server.call_tool(_name, args.model_dump(exclude_none=True))
            )

        returns = ""
        output_schema = getattr(mcp_tool, "outputSchema", None)
        if output_schema:
            returns = ApiFunction.from_mcp(
                name, mcp_tool.description, mcp_tool.inputSchema, output_schema
            ).returns
        registry.register(
            Tool(
                name=name,
                description=(mcp_tool.description or name).strip(),
                scope=scope,
                args_model=_args_model(mcp_tool),
                handler=handler,
                returns=returns,
            )
        )
        registered.append(name)
    return registered
