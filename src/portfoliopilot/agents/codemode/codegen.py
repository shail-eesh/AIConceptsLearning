"""Typed-API generation: tool JSON Schemas -> a Python stub the model codes against.

CONCEPT: code-mode-mcp (see docs/concepts/code-mode-mcp.md, ADR-009)

Classic tool calling advertises each tool as a JSON-Schema blob, and the model emits one
structured call per round trip. Code Mode instead shows the model an ordinary *typed API*
and asks it to write a short program against it. Cloudflare's `@cloudflare/codemode`
generates TypeScript declarations from tool schemas for the same reason. We generate
**Python stubs**, because our sandbox language is a (restricted) Python subset.

Two sources feed the same generator, so it covers MCP and native tools alike:
  * our own `ToolRegistry` tools (Pydantic args model -> JSON Schema), and
  * MCP servers' advertised tools (`list_tools()` -> `inputSchema`/`outputSchema`).

The output is *documentation for the model*, not executable code. The sandbox binds the
real implementations. Keeping the generator a pure function (specs in, text out) makes it
trivially testable and lets the stub be stamped into traces/evals byte-for-byte.
"""

from __future__ import annotations

import json
import keyword
import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from portfoliopilot.agents.tools.registry import Tool

_IDENT_RE = re.compile(r"[^0-9a-zA-Z_]")


@dataclass(frozen=True)
class ApiFunction:
    """One callable in the generated API, independent of where the tool came from."""

    name: str
    description: str
    parameters: Mapping[str, Any]  # JSON Schema (type: object)
    returns: str = ""  # human-readable result shape; "" = unknown

    @classmethod
    def from_tool(cls, tool: Tool) -> ApiFunction:
        """From a native registry tool: schema comes from its Pydantic args model."""
        return cls(
            name=tool.name,
            description=tool.description,
            parameters=tool.args_model.model_json_schema(),
            returns=tool.returns,
        )

    @classmethod
    def from_mcp(
        cls,
        name: str,
        description: str | None,
        input_schema: Mapping[str, Any],
        output_schema: Mapping[str, Any] | None = None,
    ) -> ApiFunction:
        """From an MCP tool listing (`mcp.types.Tool` fields), incl. its output schema."""
        returns = ""
        if output_schema:
            # FastMCP wraps non-object results as {"result": ...}; the bridge unwraps it,
            # so document the unwrapped shape.
            props = output_schema.get("properties", {})
            if set(props) == {"result"}:
                returns = schema_to_type(props["result"], output_schema.get("$defs", {}))
            else:
                returns = schema_to_type(output_schema, output_schema.get("$defs", {}))
        return cls(
            name=name,
            description=description or "",
            parameters=input_schema,
            returns=returns,
        )


def safe_identifier(name: str) -> str:
    """Turn a tool name into a valid, non-dunder Python identifier.

    MCP tool names may contain '-' or '.', and nothing stops a server from naming a tool
    `__class__`. Leading underscores are stripped because the sandbox forbids `_`-prefixed
    names outright (the classic route to Python sandbox escapes).
    """
    ident = _IDENT_RE.sub("_", name).lstrip("_") or "tool"
    if ident[0].isdigit():
        ident = f"t_{ident}"
    if keyword.iskeyword(ident):
        ident = f"{ident}_"
    return ident


def schema_to_type(schema: Mapping[str, Any], defs: Mapping[str, Any]) -> str:
    """Render a JSON Schema fragment as a Python type annotation string.

    Covers the subset our tools actually use (primitives, arrays, objects, enums, $ref,
    anyOf/Optional). Anything exotic degrades to `Any`, which is honest. The model then
    reads the description instead of a wrong type.
    """
    if "$ref" in schema:
        ref_name = str(schema["$ref"]).rsplit("/", 1)[-1]
        target = defs.get(ref_name)
        return schema_to_type(target, defs) if isinstance(target, Mapping) else "Any"
    if "enum" in schema:
        return f"Literal[{', '.join(json.dumps(v) for v in schema['enum'])}]"
    if "const" in schema:
        return f"Literal[{json.dumps(schema['const'])}]"
    for combo in ("anyOf", "oneOf"):
        if combo in schema:
            parts = [schema_to_type(s, defs) for s in schema[combo]]
            return " | ".join(dict.fromkeys(parts))  # de-dupe, keep order
    match schema.get("type"):
        case "string":
            return "str"
        case "integer":
            return "int"
        case "number":
            # Decimal-as-string is our convention for money; a bare JSON number is rare.
            return "float"
        case "boolean":
            return "bool"
        case "null":
            return "None"
        case "array":
            items = schema.get("items")
            inner = schema_to_type(items, defs) if isinstance(items, Mapping) else "Any"
            return f"list[{inner}]"
        case "object":
            return "dict[str, Any]"
    return "Any"


def _signature(fn: ApiFunction) -> tuple[str, list[str]]:
    """Build the keyword-only parameter list + per-arg doc lines for one function."""
    schema = fn.parameters
    defs = schema.get("$defs", {})
    required = set(schema.get("required", []))
    params: list[str] = []
    docs: list[str] = []
    for arg, prop in schema.get("properties", {}).items():
        annotation = schema_to_type(prop, defs)
        if arg in required:
            params.append(f"{arg}: {annotation}")
        else:
            default = json.dumps(prop.get("default")) if "default" in prop else "None"
            default = {"true": "True", "false": "False", "null": "None"}.get(default, default)
            params.append(f"{arg}: {annotation} = {default}")
        desc = prop.get("description") or prop.get("title") or ""
        docs.append(f"            {arg}: {desc}".rstrip())
    return (f"*, {', '.join(params)}" if params else ""), docs


def generate_api(functions: Iterable[ApiFunction], namespace: str = "tools") -> str:
    """Render the full typed API the model sees inside the `execute_code` tool description.

    Shape (abridged)::

        class tools:
            def get_quotes(*, tickers: list[str]) -> Any:
                \"\"\"Get latest delayed market prices ...
                Args:
                    tickers: NSE tickers, e.g. ['TCS','INFY']
                Returns: dict[ticker, {...}]
                \"\"\"

    Functions are sorted by name so the text is stable, which keeps the prompt-cache prefix
    stable too (see docs/concepts/prompt-versioning-caching.md).
    """
    lines = [
        "# Auto-generated from the tool schemas (MCP + tool registry). Do not edit.",
        f"# Call as `{namespace}.<name>(arg=value, ...)`: keyword arguments only.",
        "# Each call returns parsed JSON (dict / list / str / bool / None).",
        f"class {namespace}:",
    ]
    fns = sorted(functions, key=lambda f: f.name)
    if not fns:
        lines.append("    pass  # no tools are available to this caller")
    for fn in fns:
        params, arg_docs = _signature(fn)
        lines.append(f"    def {safe_identifier(fn.name)}({params}) -> Any:")
        lines.append(f'        """{fn.description.strip()}')
        if arg_docs:
            lines.append("        Args:")
            lines.extend(arg_docs)
        if fn.returns:
            lines.append(f"        Returns: {fn.returns}")
        lines.append('        """')
    return "\n".join(lines) + "\n"


def functions_for(tools: Sequence[Tool]) -> list[ApiFunction]:
    """Convenience: registry tools -> ApiFunctions."""
    return [ApiFunction.from_tool(t) for t in tools]
