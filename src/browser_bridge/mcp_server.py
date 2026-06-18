"""MCP server for browser-bridge.

Exposes browser control tools via FastMCP. Any MCP-compatible agent
(Hermes, Claude Desktop, Cursor, etc.) can connect and operate the browser.
"""

from __future__ import annotations

import base64
import json
from typing import Any

from fastmcp import FastMCP

from browser_bridge.cdp import CDPConnection

# Global connection instance
_conn: CDPConnection | None = None

mcp = FastMCP("browser-bridge")


def _get_conn() -> CDPConnection:
    global _conn
    if _conn is None or not _conn.is_connected:
        _conn = CDPConnection()
    return _conn


async def _ensure_connected() -> CDPConnection:
    conn = _get_conn()
    if not conn.is_connected:
        await conn.connect()
    return conn


# --- Status ---

@mcp.tool()
async def status() -> dict[str, Any]:
    """Get bridge health and Chrome connection info."""
    conn = _get_conn()
    tabs = await conn.list_tabs() if conn.is_connected else []
    return {
        "connected": conn.is_connected,
        "cdp_url": conn._cdp_url,
        "tabs_open": len(tabs),
        "tabs": [{"id": t.target_id, "title": t.title, "url": t.url} for t in tabs],
    }


# --- Tab management ---

@mcp.tool()
async def tabs() -> dict[str, Any]:
    """List all open browser tabs."""
    conn = await _ensure_connected()
    tab_list = await conn.list_tabs()
    return {
        "tabs": [{"id": t.target_id, "title": t.title, "url": t.url} for t in tab_list],
        "count": len(tab_list),
    }


@mcp.tool()
async def new_tab(url: str = "about:blank") -> dict[str, Any]:
    """Open a new browser tab. Optionally navigate to a URL."""
    conn = await _ensure_connected()
    tab = await conn.new_tab(url)
    return {"ok": True, "tab": {"id": tab.target_id, "title": tab.title, "url": tab.url}}


@mcp.tool()
async def activate_tab(target_id: str) -> dict[str, Any]:
    """Switch to a specific tab by its target ID."""
    conn = await _ensure_connected()
    tab = await conn.activate_tab(target_id)
    return {"ok": True, "tab": {"id": tab.target_id, "title": tab.title, "url": tab.url}}


@mcp.tool()
async def close_tab(target_id: str) -> dict[str, Any]:
    """Close a specific tab."""
    conn = await _ensure_connected()
    ok = await conn.close_tab(target_id)
    return {"ok": ok}


# --- Navigation ---

@mcp.tool()
async def navigate(url: str, wait: str = "domcontentloaded") -> dict[str, Any]:
    """Navigate the active tab to a URL."""
    conn = await _ensure_connected()
    final_url = await conn.navigate(url, wait_until=wait)
    return {"ok": True, "url": final_url}


# --- Snapshot & Screenshot ---

@mcp.tool()
async def snapshot(max_depth: int = 8) -> dict[str, Any]:
    """Get the DOM tree of the active page as a simplified accessibility tree.
    Returns url, title, and tree structure."""
    conn = await _ensure_connected()
    result = await conn.snapshot(max_depth=max_depth)
    return result


@mcp.tool()
async def screenshot(full_page: bool = False, selector: str | None = None) -> dict[str, Any]:
    """Take a screenshot of the active page. Returns base64-encoded PNG."""
    conn = await _ensure_connected()
    data, mime = await conn.screenshot(full_page=full_page, selector=selector)
    b64 = base64.b64encode(data).decode()
    return {
        "ok": True,
        "image": b64,
        "mime": mime,
        "size_bytes": len(data),
    }


# --- Interaction ---

@mcp.tool()
async def click(selector: str | None = None, x: int | None = None, y: int | None = None) -> dict[str, Any]:
    """Click an element by CSS selector or coordinates."""
    conn = await _ensure_connected()
    return await conn.click(selector=selector, x=x, y=y)


@mcp.tool()
async def type_text(text: str, selector: str | None = None, delay: int = 50) -> dict[str, Any]:
    """Type text into an element (by selector) or the currently focused element."""
    conn = await _ensure_connected()
    return await conn.type_text(text, selector=selector, delay=delay)


@mcp.tool()
async def fill(fields: dict[str, str]) -> dict[str, Any]:
    """Fill multiple form fields. Keys are CSS selectors, values are text to enter."""
    conn = await _ensure_connected()
    return await conn.fill_form(fields)


@mcp.tool()
async def scroll(direction: str = "down", amount: int = 500, selector: str | None = None) -> dict[str, Any]:
    """Scroll the page or a specific element. Direction: 'up' or 'down'."""
    conn = await _ensure_connected()
    return await conn.scroll(direction=direction, amount=amount, selector=selector)


@mcp.tool()
async def evaluate(expression: str) -> Any:
    """Run JavaScript in the active page context and return the result."""
    conn = await _ensure_connected()
    result = await conn.evaluate(expression)
    return {"ok": True, "result": result}


@mcp.tool()
async def wait_for(selector: str | None = None, text: str | None = None, timeout: int = 10000) -> dict[str, Any]:
    """Wait for a selector to appear or text to be present on the page."""
    conn = await _ensure_connected()
    return await conn.wait_for(selector=selector, text=text, timeout=timeout)


# --- Main ---

def main():
    """Run the MCP server via stdio transport."""
    mcp.run()


if __name__ == "__main__":
    main()
