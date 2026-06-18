"""Tests for browser-bridge."""

import asyncio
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
