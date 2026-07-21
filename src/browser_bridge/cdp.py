"""CDP connection management for browser-bridge.

Wraps Playwright's async CDP session into a clean interface for MCP tools.
Supports:
- Connection to existing Chrome via remote debugging port
- Launch new Chrome session if needed
- Tab management (list, open, close, activate)
"""

from __future__ import annotations

import asyncio
import os
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.request import urlopen

from playwright.async_api import Browser, BrowserContext, Page, async_playwright

CDP_PORTS = [9223, 9222, 9224]
CHROME_BIN_CANDIDATES = [
    "google-chrome-stable",
    "google-chrome",
    "chromium-browser",
    "chromium",
    "/usr/bin/google-chrome-stable",
    "/usr/bin/chromium-browser",
]


@dataclass
class TabInfo:
    target_id: str
    title: str
    url: str
    type: str = "page"


class CDPConnection:
    """Manages a CDP connection to a Chrome instance.

    Uses Playwright's CDP integration for reliable, async-first browser control.
    """

    def __init__(
        self,
        cdp_url: str | None = None,
        headless: bool = False,
        user_data_dir: str | None = None,
    ):
        self._cdp_url = cdp_url or self._discover_cdp_url()
        self._headless = headless
        self._user_data_dir = user_data_dir or str(
            Path.home() / ".browser-bridge" / "chrome-profile"
        )
        self._playwright = None
        self._browser: Browser | None = None
        self._context: BrowserContext | None = None
        self._pages: dict[str, Page] = {}
        self._active_page: Page | None = None

    @staticmethod
    def _discover_cdp_url() -> str | None:
        for port in CDP_PORTS:
            url = f"http://127.0.0.1:{port}"
            try:
                req = urlopen(f"{url}/json/version", timeout=1)
                if req.status == 200:
                    return url
            except Exception:
                continue
        return None

    @property
    def is_connected(self) -> bool:
        return self._browser is not None and self._browser.is_connected()

    async def connect(self) -> None:
        if self.is_connected:
            return
        if self._browser is not None or self._playwright is not None:
            try:
                await self.disconnect()
            except Exception:
                # The stale handles are cleared even when their shutdown fails,
                # so a fresh connection can still be attempted.
                pass

        self._playwright = await async_playwright().start()
        try:
            if self._cdp_url:
                self._browser = await self._playwright.chromium.connect_over_cdp(self._cdp_url)
                contexts = self._browser.contexts
                self._context = contexts[0] if contexts else await self._browser.new_context()
            else:
                chrome_bin = self._find_chrome_binary()
                if not chrome_bin:
                    raise RuntimeError("No Chrome binary found. Install chromium or set CHROME_BIN.")
                self._browser = await self._playwright.chromium.launch(
                    headless=self._headless,
                    executable_path=chrome_bin,
                    args=["--no-first-run", "--disable-background-networking"],
                )
                self._context = (
                    self._browser.contexts[0]
                    if self._browser.contexts
                    else await self._browser.new_context()
                )
            await self._index_pages()
            # Ensure at least one page exists
            if self._context and not self._context.pages:
                await self._context.new_page()
                await self._index_pages()
        except BaseException:
            try:
                await self.disconnect()
            except Exception:
                # Preserve the connection error; disconnect already attempted
                # every cleanup step and cleared the local connection state.
                pass
            raise

    async def disconnect(self) -> None:
        browser = self._browser
        playwright = self._playwright
        self._browser = None
        self._playwright = None
        self._context = None
        self._pages = {}
        self._active_page = None
        try:
            if browser:
                await browser.close()
        finally:
            if playwright:
                await playwright.stop()

    def _find_chrome_binary(self) -> str | None:
        env_bin = os.environ.get("CHROME_BIN")
        if env_bin and shutil.which(env_bin):
            return env_bin
        for c in CHROME_BIN_CANDIDATES:
            p = shutil.which(c)
            if p:
                return p
        return None

    async def _index_pages(self) -> None:
        if not self._context:
            return
        self._pages.clear()
        for page in self._context.pages:
            tid = str(id(page))[:12]
            self._pages[tid] = page
        if self._context.pages and not self._active_page:
            self._active_page = self._context.pages[0]

    # --- Tab management ---

    async def list_tabs(self) -> list[TabInfo]:
        if not self._context:
            return []
        tabs = []
        for page in self._context.pages:
            try:
                tabs.append(TabInfo(
                    target_id=str(id(page))[:12],
                    title=await page.title(),
                    url=page.url,
                ))
            except Exception:
                continue
        return tabs

    async def new_tab(self, url: str = "about:blank") -> TabInfo:
        if not self._context:
            raise RuntimeError("Not connected")
        page = await self._context.new_page()
        if url != "about:blank":
            await page.goto(url, wait_until="domcontentloaded")
        tid = str(id(page))[:12]
        self._pages[tid] = page
        self._active_page = page
        return TabInfo(target_id=tid, title=await page.title(), url=page.url)

    async def activate_tab(self, target_id: str) -> TabInfo:
        if target_id not in self._pages:
            raise ValueError(f"Unknown tab {target_id}")
        page = self._pages[target_id]
        await page.bring_to_front()
        self._active_page = page
        return TabInfo(target_id=target_id, title=await page.title(), url=page.url)

    async def close_tab(self, target_id: str) -> bool:
        if target_id not in self._pages:
            return False
        page = self._pages[target_id]
        await page.close()
        del self._pages[target_id]
        if self._active_page == page:
            self._active_page = (
                self._context.pages[0] if self._context and self._context.pages else None
            )
        return True

    # --- Page operations ---

    @property
    def active_page(self) -> Page:
        if self._active_page:
            return self._active_page
        if self._context and self._context.pages:
            self._active_page = self._context.pages[0]
            return self._active_page
        raise RuntimeError("No active page")

    async def navigate(self, url: str, wait_until: str = "domcontentloaded") -> str:
        page = self.active_page
        await page.goto(url, wait_until=wait_until)
        return page.url

    async def screenshot(
        self,
        full_page: bool = False,
        selector: str | None = None,
    ) -> tuple[bytes, str]:
        page = self.active_page
        kwargs: dict[str, Any] = {"type": "png"}
        if full_page:
            kwargs["full_page"] = True
        if selector:
            elem = await page.query_selector(selector)
            if elem:
                data = await elem.screenshot(**kwargs)
                return data, "image/png"
        data = await page.screenshot(**kwargs)
        return data, "image/png"

    async def snapshot(self, max_depth: int = 8) -> dict[str, Any]:
        page = self.active_page
        tree = await page.evaluate("""(maxDepth) => {
    function walk(node, depth) {
        if (depth > maxDepth) return null;
        const tag = node.tagName ? node.tagName.toLowerCase() : '';
        const role = node.getAttribute ? (node.getAttribute('role') || '') : '';
        const ariaLabel = node.getAttribute ? (node.getAttribute('aria-label') || '') : '';
        const text = (node.childNodes && node.childNodes.length === 1
            && node.childNodes[0].nodeType === 3)
            ? node.textContent.trim().substring(0, 120) : '';
        const id = node.id || '';
        const cls = node.className ? node.className.toString().substring(0, 80) : '';
        const href = node.href || '';
        const type = node.type || '';
        const placeholder = node.placeholder || '';
        const result = { tag, role: role || tag, id, cls, text, href, type, placeholder, ariaLabel };
        const children = [];
        for (const child of (node.children || [])) {
            const cw = walk(child, depth + 1);
            if (cw) children.push(cw);
        }
        if (children.length) result.children = children;
        return result;
    }
    return walk(document.body, 0);
}""", max_depth)
        return {"url": page.url, "title": await page.title(), "tree": tree}

    async def click(
        self,
        selector: str | None = None,
        x: int | None = None,
        y: int | None = None,
    ) -> dict[str, Any]:
        page = self.active_page
        if selector:
            await page.click(selector)
            return {"ok": True, "message": f"clicked '{selector}'"}
        if x is not None and y is not None:
            await page.mouse.click(x, y)
            return {"ok": True, "message": f"clicked ({x}, {y})"}
        raise ValueError("selector or x/y required")

    async def type_text(
        self,
        text: str,
        selector: str | None = None,
        delay: int = 50,
    ) -> dict[str, Any]:
        page = self.active_page
        if selector:
            await page.fill(selector, text)
        else:
            await page.keyboard.type(text, delay=delay)
        return {"ok": True, "message": f"typed {len(text)} chars"}

    async def fill_form(self, fields: dict[str, str]) -> dict[str, Any]:
        page = self.active_page
        filled = []
        for sel, val in fields.items():
            await page.fill(sel, val)
            filled.append(sel)
        return {"ok": True, "filled": filled, "count": len(filled)}

    async def scroll(
        self,
        direction: str = "down",
        amount: int = 500,
        selector: str | None = None,
    ) -> dict[str, Any]:
        page = self.active_page
        dy = -amount if direction == "up" else amount
        if selector:
            await page.evaluate(
                "(sel, d) => { const el = document.querySelector(sel); if (el) el.scrollBy(0, d); }",
                selector, dy,
            )
        else:
            await page.evaluate(f"window.scrollBy(0, {dy})")
        return {"ok": True, "direction": direction, "amount": amount}

    async def evaluate(self, expression: str) -> Any:
        page = self.active_page
        return await page.evaluate(expression)

    async def wait_for(
        self,
        selector: str | None = None,
        text: str | None = None,
        timeout: int = 10000,
    ) -> dict[str, Any]:
        import json
        page = self.active_page
        if selector:
            await page.wait_for_selector(selector, timeout=timeout)
            return {"ok": True, "message": f"selector '{selector}' appeared"}
        if text:
            await page.wait_for_function(
                f"() => document.body.innerText.includes({json.dumps(text)})",
                timeout=timeout,
            )
            return {"ok": True, "message": f"text '{text}' appeared"}
        raise ValueError("selector or text required")
