# Concept: MCP servers — protocol, tool schema design, publishing

## What it is
The **Model Context Protocol (MCP)** is an open standard for exposing tools/data to LLM
clients (Claude Desktop and others). We publish two of our own MCP servers (news, market
data), so a stranger can install them into their client — *and* our orchestrator can consume
them internally. MCP servers earn GitHub stars; stars earn recruiter attention.

## Where implemented
- `mcp_servers/news_mcp/server.py` — `search_news`, `latest_headlines` (FastMCP).
- `mcp_servers/marketdata_mcp/server.py` — `get_quote`, `corporate_actions`.
- `mcp_servers/README.md` — Claude Desktop install config.
- Tests: `tests/test_mcp_servers.py` (the impl functions).
- Grep marker: `# CONCEPT: MCP protocol`.

## How it works here
Each server is **self-contained** (no dependency on the main app package) so it publishes
independently. `FastMCP` registers Python functions as MCP tools via `@mcp.tool()`; the
docstring becomes the tool description the model reads, and the type hints become the input
schema — the same "schema from types" idea as our internal tool registry. The actual logic
lives in plain `*_impl` functions so it's unit-testable without standing up the MCP
transport; `mcp.run()` serves them over stdio, which is what Claude Desktop launches. Data is
**synthetic** (demo rule: no real scraping) with stable signatures, so a real RSS/quotes
adapter is a drop-in.

## Why this design
F4. MCP is the emerging standard for tool/data integration with LLM apps; building and
publishing servers demonstrates protocol fluency and produces a shareable developer artifact.
Keeping them standalone (not coupled to the app) is what makes them installable by anyone.

## Pros / Cons
- **Pros:** interoperable (any MCP client); shareable/publishable; self-contained; logic is
  unit-testable independent of transport; type-hinted tools = free schema.
- **Cons:** MCP is young/evolving; stdio transport suits desktop clients but not remote
  multi-tenant use (HTTP/SSE transport is the upgrade); synthetic data limits real utility
  until an RSS/API adapter lands.

## Alternatives
- **A plain REST API instead of MCP:** universally callable, but not natively discoverable by
  LLM clients as tools; MCP is purpose-built for that. We have both (REST for the app, MCP for
  clients).
- **Only internal tools (no MCP):** simpler, but forfeits the publishable artifact and the
  "installable by a stranger" story that F4 is about.
- **Low-level MCP server API instead of FastMCP:** more control over capabilities/resources;
  FastMCP is the ergonomic path and enough for tool servers.

## Interview Q&A
- **Q:** What is MCP and why build servers? **A:** An open protocol for exposing tools/data to
  LLM clients like Claude Desktop. Building servers shows protocol fluency and produces a
  shareable artifact others install — and our own orchestrator consumes them too.
- **Q:** How does the model know how to call your tool? **A:** FastMCP turns the function's
  docstring into the description and its type hints into the input schema — schema from types,
  same discipline as the internal tool registry.
- **Q:** Why keep the servers separate from the app? **A:** So they publish and install
  independently; coupling them to the app package would make a stranger drag the whole system
  along. Logic sits in `*_impl` functions so it's testable without the transport.
