# browser-bridge

**Agent-agnostic browser control for AI agents.**

A local MCP server that lets any AI agent (Hermes, Claude, Codex, etc.)
see and operate your real browser session through Chrome DevTools Protocol.

## Quick start

```bash
pip install -e .
browser-bridge mcp
```

For a reproducible development environment and test run:

```bash
uv sync --extra dev
uv run pytest
```

## Tools

| Tool | Description |
|------|-------------|
| `navigate` | Open URL in current or new tab |
| `snapshot` | Get DOM tree + screenshot |
| `screenshot` | Capture full page or viewport |
| `click` | Click element by selector or coordinates |
| `type` | Type into focused element |
| `fill` | Fill form fields by label/selector |
| `scroll` | Scroll page or element |
| `eval` | Run JavaScript in page context |
| `tabs` | List, open, close, switch tabs |
| `status` | Bridge health + Chrome connection info |

## Chrome Extension

The bridge can run standalone (pure CDP) or with the companion Chrome Extension
for deeper DOM access and content script injection.

## Architecture

```
Agent (Hermes/Claude/Codex)
    │
    ▼
browser-bridge MCP server ←─── Chrome Extension (optional)
    │                              │
    ▼                              ▼
CDP (Chrome DevTools Protocol) ──→ Real Chrome session
```
