"""Tests for browser-bridge."""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from browser_bridge.cdp import CDPConnection, TabInfo


class TestCDPConnection:
    def test_discover_cdp_url_no_chrome(self):
        """When no Chrome is running on common ports, returns None."""
        conn = CDPConnection()
        url = conn._discover_cdp_url()
        # Will be None or a valid URL depending on test env
        assert url is None or url.startswith("http://127.0.0.1:")

    def test_find_chrome_binary(self):
        """Should find a Chrome binary or return None gracefully."""
        conn = CDPConnection()
        bin_path = conn._find_chrome_binary()
        if bin_path:
            import os
            assert os.path.exists(bin_path)
        # None is also acceptable — just checking no crash

    def test_tab_info_dataclass(self):
        tab = TabInfo(target_id="abc123", title="Test", url="https://example.com")
        assert tab.target_id == "abc123"
        assert tab.title == "Test"
        assert tab.url == "https://example.com"
        assert tab.type == "page"

    @pytest.mark.asyncio
    async def test_connection_without_chrome(self):
        """Connection fails gracefully when no Chrome is available."""
        conn = CDPConnection(cdp_url="http://127.0.0.1:19999")
        conn._cdp_url = "http://127.0.0.1:19999"  # force a non-existent port
        with pytest.raises(Exception):
            await conn.connect()

    @pytest.mark.asyncio
    async def test_failed_connection_stops_playwright(self):
        """A failed CDP connection must not leak the Playwright driver."""
        playwright = MagicMock()
        playwright.chromium.connect_over_cdp = AsyncMock(
            side_effect=ConnectionError("CDP unavailable")
        )
        playwright.stop = AsyncMock()
        manager = MagicMock()
        manager.start = AsyncMock(return_value=playwright)

        conn = CDPConnection(cdp_url="http://127.0.0.1:19999")
        with patch("browser_bridge.cdp.async_playwright", return_value=manager):
            with pytest.raises(ConnectionError, match="CDP unavailable"):
                await conn.connect()

        playwright.stop.assert_awaited_once()
        assert conn._playwright is None
        assert conn._browser is None

    @pytest.mark.asyncio
    async def test_disconnect_stops_playwright_when_browser_close_fails(self):
        """Driver cleanup still runs when browser shutdown raises."""
        browser = MagicMock()
        browser.close = AsyncMock(side_effect=RuntimeError("close failed"))
        playwright = MagicMock()
        playwright.stop = AsyncMock()
        conn = CDPConnection(cdp_url="http://127.0.0.1:19999")
        conn._browser = browser
        conn._playwright = playwright

        with pytest.raises(RuntimeError, match="close failed"):
            await conn.disconnect()

        playwright.stop.assert_awaited_once()
        assert conn._playwright is None
        assert conn._browser is None

    @pytest.mark.asyncio
    async def test_connection_error_is_not_masked_by_cleanup_failure(self):
        """The actionable connection failure wins over a secondary close error."""
        browser = MagicMock()
        browser.contexts = []
        browser.new_context = AsyncMock(side_effect=ConnectionError("context failed"))
        browser.close = AsyncMock(side_effect=RuntimeError("close failed"))
        playwright = MagicMock()
        playwright.chromium.connect_over_cdp = AsyncMock(return_value=browser)
        playwright.stop = AsyncMock()
        manager = MagicMock()
        manager.start = AsyncMock(return_value=playwright)

        conn = CDPConnection(cdp_url="http://127.0.0.1:19999")
        with patch("browser_bridge.cdp.async_playwright", return_value=manager):
            with pytest.raises(ConnectionError, match="context failed"):
                await conn.connect()

        playwright.stop.assert_awaited_once()
        assert conn._browser is None

    @pytest.mark.asyncio
    async def test_reconnect_cleans_stale_driver_before_starting(self):
        """An unexpected browser disconnect must not orphan the old driver."""
        stale_browser = MagicMock()
        stale_browser.is_connected.return_value = False
        stale_browser.close = AsyncMock()
        stale_playwright = MagicMock()
        stale_playwright.stop = AsyncMock()

        new_browser = MagicMock()
        new_browser.contexts = [MagicMock(pages=[MagicMock()])]
        new_browser.is_connected.return_value = True
        new_playwright = MagicMock()
        new_playwright.chromium.connect_over_cdp = AsyncMock(return_value=new_browser)
        manager = MagicMock()
        manager.start = AsyncMock(return_value=new_playwright)

        conn = CDPConnection(cdp_url="http://127.0.0.1:9222")
        conn._browser = stale_browser
        conn._playwright = stale_playwright
        with patch("browser_bridge.cdp.async_playwright", return_value=manager):
            await conn.connect()

        stale_browser.close.assert_awaited_once()
        stale_playwright.stop.assert_awaited_once()
        assert conn._browser is new_browser

    @pytest.mark.asyncio
    async def test_active_page_without_pages(self):
        """active_page raises when no pages exist."""
        conn = CDPConnection()
        with pytest.raises(RuntimeError, match="No active page"):
            _ = conn.active_page

    def test_is_available_no_display(self):
        """is_available returns False when no display/connection."""
        conn = CDPConnection()
        # Without connecting, should not be available
        assert not conn.is_connected


class TestMCPServer:
    def test_get_conn_reuses_disconnected_instance(self):
        """The MCP layer lets connect() clean a stale connection in place."""
        from browser_bridge import mcp_server

        existing = CDPConnection(cdp_url="http://127.0.0.1:19999")
        original = mcp_server._conn
        try:
            mcp_server._conn = existing
            assert mcp_server._get_conn() is existing
        finally:
            mcp_server._conn = original

    @pytest.mark.asyncio
    async def test_status_tool(self):
        """Status tool returns dict with expected keys."""
        from browser_bridge.mcp_server import status
        result = await status()
        assert isinstance(result, dict)
        assert "connected" in result

    @pytest.mark.asyncio
    async def test_status_not_connected(self):
        """Status reports not connected when no Chrome."""
        from browser_bridge.mcp_server import status
        result = await status()
        assert result["connected"] is False
