# PortfolioPilot MCP servers

Two open-source [Model Context Protocol](https://modelcontextprotocol.io) servers you can
install into Claude Desktop (or any MCP client):

- **news** (`mcp_servers.news_mcp.server`) — `search_news(ticker)`, `latest_headlines(watchlist)`
- **market-data** (`mcp_servers.marketdata_mcp.server`) — `get_quote(ticker)`, `corporate_actions(ticker)`

> Demo data is **synthetic** (no real scraping). Each tool signature is stable, so swapping in
> a real RSS/quotes adapter is a drop-in change.

## Install into Claude Desktop
Add to your `claude_desktop_config.json` (`mcpServers` section):

```json
{
  "mcpServers": {
    "portfoliopilot-news": {
      "command": "uv",
      "args": ["run", "python", "-m", "mcp_servers.news_mcp.server"],
      "cwd": "/absolute/path/to/LearningProject"
    },
    "portfoliopilot-marketdata": {
      "command": "uv",
      "args": ["run", "python", "-m", "mcp_servers.marketdata_mcp.server"],
      "cwd": "/absolute/path/to/LearningProject"
    }
  }
}
```

Restart Claude Desktop; the tools appear in the client. Try: *"Use search_news for RELIANCE."*

## Run standalone (stdio)
```bash
uv run python -m mcp_servers.news_mcp.server
uv run python -m mcp_servers.marketdata_mcp.server
```
