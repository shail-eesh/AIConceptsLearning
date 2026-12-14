"""Code Mode for MCP (ADR-009): the model writes one program instead of many tool calls.

CONCEPT: code-mode-mcp (see docs/concepts/code-mode-mcp.md)

  codegen.py     tool JSON Schemas (registry + MCP) -> typed Python API for the model
  sandbox.py     capability-safe interpreter: no arithmetic, no I/O, bounded everything
  guard.py       numeric provenance check on program output (hard rule 1, second line)
  mcp_bridge.py  MCP server tools -> scoped registry tools
  engine.py      CodeModeEngine: the ADR-008-bounded loop around it all
"""

from portfoliopilot.agents.codemode.engine import EXECUTE_CODE, CodeModeEngine
from portfoliopilot.agents.codemode.sandbox import CodeModeError, Sandbox, SandboxLimits

__all__ = ["EXECUTE_CODE", "CodeModeEngine", "CodeModeError", "Sandbox", "SandboxLimits"]
